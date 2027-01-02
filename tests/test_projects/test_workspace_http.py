"""Actual Hub routes: discover owned state/checkpoint, then guarded notebook handoff."""

import asyncio
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("jupyterhub")
from jupyterhub.scopes import parse_scopes
from tornado import httpclient, httpserver, netutil, web

from jobs.common.projects import hub
from tests.test_projects.test_hub import human
from tests.test_projects.test_registry import member
from tests.test_projects.test_workspaces import checkpoint, claim

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_discovery_current_checkpoint_guarded_redirect_and_revocation(project, tmp_path):
    f = project
    session = claim(f)
    latest = checkpoint(f, tmp_path, session)
    f["owner"].execute(
        "UPDATE workspace_session SET status='running' WHERE id=%s", (session["id"],)
    )
    f["owner"].commit()
    member(f)

    class SyntheticAuthentication:
        async def prepare(self):
            name = self.request.headers.get("X-Test-Actor")
            self._jupyterhub_user = human(name) if name else None
            self.expanded_scopes = (
                {self.request.headers.get("X-Test-Scope", "read:users!user=" + name)}
                if name
                else set()
            )
            self.parsed_scopes = parse_scopes(self.expanded_scopes)

        write_error = hub.ProjectAPI.write_error

    async def journey():
        app = web.Application(
            [
                (
                    "/hub" + route,
                    type("Synthetic" + handler.__name__, (SyntheticAuthentication, handler), {}),
                )
                for route, handler in hub.routes()
            ],
            hub=SimpleNamespace(base_url="/hub/"),
            db=SimpleNamespace(dirty=False),
            login_url="/hub/login",
        )
        sockets = netutil.bind_sockets(0, "127.0.0.1")
        server = httpserver.HTTPServer(app)
        server.add_sockets(sockets)
        origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
        client = httpclient.AsyncHTTPClient(force_instance=True)
        previous = hub.PROJECTS
        hub.configure(f["service"])

        async def get(path, actor="alice", scope=None):
            headers = {"X-Test-Actor": actor} if actor else {}
            if scope:
                headers["X-Test-Scope"] = scope
            return await client.fetch(
                origin + path,
                headers=headers,
                follow_redirects=False,
                raise_error=False,
                request_timeout=10,
            )

        api, page = "/hub/api/projects/test_project", "/hub/projects/test_project"
        try:
            found = await get(api + "?q=workspace&actor=bob")
            references = json.loads(found.body)["objects"]
            assert len(references) == 1 and references[0]["id"] == "alice"
            version = "?version=" + references[0]["version"]
            detail = await get(api + "/objects/workspace/alice" + version)
            value = json.loads(detail.body)
            assert detail.code == 200 and value["object"]["state"] == "running"
            assert value["workspace"]["latest_checkpoint"]["id"] == latest
            assert value["workspace"]["session"]["id"] == session["id"]
            html = await get(page + "/objects/workspace/alice" + version)
            assert (
                html.code == 200 and latest.encode() in html.body and b"Open notebook" in html.body
            )
            assert (page + "/workspaces/alice/open" + version).encode() in html.body
            native = await get(api + "/workspaces/alice/open" + version)
            assert native.code == 200 and json.loads(native.body)["url"] == "/hub/user/alice/lab"
            opened = await get(
                page
                + "/workspaces/alice/open"
                + version
                + "&actor=bob&next=https://unrelated.example"
            )
            assert opened.code == 302 and opened.headers["Location"] == "/hub/user/alice/lab"
            assert opened.headers["Cache-Control"] == "no-store"
            assert opened.headers["Referrer-Policy"] == "no-referrer"
            assert (await get(api + "/workspaces/alice/open" + version, None)).code == 403
            assert (
                await get(api + "/workspaces/alice/open" + version, "alice", "read:users!user=bob")
            ).code == 403
            assert (await get(api + "/workspaces/alice/open" + version, "bob")).code == 404
            assert (await get(page + "/workspaces/alice/open" + version, "bob")).code == 404
            assert (await get(api + "/workspaces/alice/open?version=" + "0" * 64)).code == 404
            assert (await get(api + "/workspaces/alice/open?version=bad")).code == 400
            assert (await get(api + "/workspaces/alice/open")).code == 400
            assert f["owner"].execute("SELECT count(*) FROM workspace_session").fetchone()[0] == 1
            assert f["owner"].execute("SELECT count(*) FROM workspace_event").fetchone()[0] == 2
            f["owner"].commit()
            f["owner"].execute(
                "UPDATE workspace_session SET created_at=clock_timestamp()-interval '2 minutes',"
                "deadline=clock_timestamp()-interval '1 minute' WHERE id=%s",
                (session["id"],),
            )
            f["owner"].commit()
            unavailable = await get(api + "/workspaces/alice/open" + version)
            assert unavailable.code == 409 and unavailable.headers["Cache-Control"] == "no-store"
            blocked_page = await get(page + "/objects/workspace/alice" + version)
            assert blocked_page.code == 200 and b"Open notebook" not in blocked_page.body
            f["owner"].execute("UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')")
            f["owner"].commit()
            denied = await get(page + "/workspaces/alice/open" + version)
            assert denied.code == 404 and "Location" not in denied.headers
            assert (
                denied.headers["Cache-Control"] == "no-store"
                and b"latest_checkpoint" not in denied.body
            )
        finally:
            hub.PROJECTS = previous
            client.close()
            server.stop()
            await server.close_all_connections()

    asyncio.run(journey())
