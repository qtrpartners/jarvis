"""Actual Hub discovery and exact dashboard handoff over native SQL authority."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from jupyterhub.scopes import parse_scopes
from tornado import httpclient, httpserver, netutil, web

from jobs.common.dashboard import hub as native_hub
from jobs.common.dashboard.pins import ReleasePin
from jobs.common.dashboard.store import Registry
from jobs.common.projects import hub
from jobs.common.workspaces.models import WorkspaceError
from tests.test_projects.test_dashboards import dashboard as dashboard
from tests.test_projects.test_dashboards import project_dashboard as project_dashboard
from tests.test_projects.test_dashboards import refs
from tests.test_projects.test_hub import human

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_search_detail_exact_viewer_and_copied_link_revoke(project_dashboard, monkeypatch):
    f = project_dashboard

    class Authentication:
        async def prepare(self):
            name = self.request.headers.get("X-Test-Actor")
            self._jupyterhub_user = human(name) if name else None
            self.expanded_scopes = {"read:users!user=" + name} if name else set()
            self.parsed_scopes = parse_scopes(self.expanded_scopes)

        write_error = hub.ProjectAPI.write_error

    async def journey():
        application = web.Application(
            [
                ("/hub" + route, type("Test" + handler.__name__, (Authentication, handler), {}))
                for route, handler in hub.routes()
            ],
            hub=SimpleNamespace(base_url="/hub/"),
            db=SimpleNamespace(dirty=False),
            login_url="/hub/login",
        )
        sockets = netutil.bind_sockets(0, "127.0.0.1")
        server = httpserver.HTTPServer(application)
        server.add_sockets(sockets)
        origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
        client = httpclient.AsyncHTTPClient(force_instance=True)
        monkeypatch.setattr(hub, "PROJECTS", f["service"])

        async def get(path, actor="alice"):
            return await client.fetch(
                origin + path,
                headers={"X-Test-Actor": actor} if actor else {},
                raise_error=False,
                follow_redirects=False,
                request_timeout=10,
            )

        try:
            api, browser = "/hub/api/projects/test_project", "/hub/projects/test_project"
            search = await get(api + "?kind=dashboard&q=demo")
            reference = json.loads(search.body)["objects"][0]
            identifier, version = reference["id"], reference["version"]
            suffix = "/dashboards/" + identifier + "/open?version=" + version
            detail = await get(browser + "/objects/dashboard/" + identifier + "?version=" + version)
            assert detail.code == 200 and (browser + suffix).encode() in detail.body
            opened = await get(api + suffix)
            handoff = json.loads(opened.body)
            pin = ReleasePin(
                release=identifier, generation=1, sha256=handoff["dashboard"]["release_sha256"]
            )
            assert opened.code == 200
            assert handoff["url"] == "/hub/dashboards/demo?" + pin.query()
            redirect = await get(browser + suffix)
            assert redirect.code == 302 and redirect.headers["Location"] == handoff["url"]
            assert redirect.headers["Cache-Control"] == "no-store"
            assert (await get(api + suffix, None)).code == 403
            assert (await get(api + suffix, f["workspace_users"]["third"].username)).code == 404
            assert (await get(api + suffix.replace(version, "0" * 64))).code == 404
            assert (await get(api + "?kind=invalid")).code == 400
            f["owner"].execute("DELETE FROM dashboard_grant")
            f["owner"].commit()
            assert (await get(browser + suffix)).code == 404
            assert json.loads((await get(api + "?kind=dashboard")).body)["objects"] == []
        finally:
            client.close()
            server.stop()
            await server.close_all_connections()

    asyncio.run(journey())


def test_native_viewer_pin_rechecks_generation_and_current_group(project_dashboard, monkeypatch):
    f = project_dashboard
    reference = refs(f, "bob")[0]
    snapshot = (
        f["service"]
        .object("bob", "test_project", "dashboard", reference.id, reference.version)
        .dashboard
    )
    service = SimpleNamespace(
        individual_allowed=lambda actor: actor in {"alice", "bob"},
        registry=lambda: Registry(f["config"], f["dashboard_env"]),
    )
    monkeypatch.setattr(native_hub, "DASHBOARDS", service)
    pin = ReleasePin(
        release=snapshot.release, generation=snapshot.generation, sha256=snapshot.release_sha256
    )
    native_hub.native_pin("demo", "bob", pin)
    f["owner"].execute("UPDATE dashboard_app SET version=version+1")
    f["owner"].commit()
    with pytest.raises(WorkspaceError):
        native_hub.native_pin("demo", "bob", pin)
    current = pin.model_copy(update={"generation": 2})
    native_hub.native_pin("demo", "bob", current)
    f["owner"].execute("DELETE FROM dashboard_group_member WHERE username='bob'")
    f["owner"].commit()
    with pytest.raises(WorkspaceError):
        native_hub.native_pin("demo", "bob", current)
