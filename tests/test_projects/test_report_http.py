"""Actual Hub handlers over HTTP with native publication rights and exact bytes."""

import asyncio
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("jupyterhub")
from jupyterhub.scopes import parse_scopes
from tornado import httpclient, httpserver, netutil, web

from jobs.common.projects import hub
from tests.test_projects.test_hub import human
from tests.test_projects.test_publications import published as published
from tests.test_projects.test_registry import member

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_run_search_to_exact_html_pdf_and_revoked_copied_link(published):
    f = published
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
                raise_error=False,
                follow_redirects=False,
                request_timeout=10,
            )

        base = "/hub/projects/test_project"
        api = "/hub/api/projects/test_project"
        report = "/reports/" + f["report_id"]
        version = "?version=" + f["version"]
        try:
            search = await get(api + "?q=" + f["run_id"] + "&actor=bob")
            assert search.code == 200
            references = json.loads(search.body)["objects"]
            assert {r["kind"] for r in references} == {"run", "report"}
            run = await get(base + "/objects/run/" + f["run_id"] + version)
            exact = base + "/objects/report/" + f["report_id"] + version
            assert run.code == 200 and exact.encode() in run.body
            page = await get(exact)
            assert page.code == 200
            assert (base + report + "/html" + version).encode() in page.body
            assert (base + report + "/pdf" + version).encode() in page.body
            for format, media in (("html", "text/html"), ("pdf", "application/pdf")):
                for root in (base, api):
                    response = await get(root + report + "/" + format + version)
                    assert response.code == 200
                    assert response.body == f["files"]["report." + format]
                    assert response.headers["Content-Type"].startswith(media)
                    assert response.headers["X-Jarvis-Report-Version"] == f["version"]
                    assert response.headers["Cache-Control"] == "no-store"
                    assert response.headers["X-Content-Type-Options"] == "nosniff"
                    assert response.headers["Referrer-Policy"] == "no-referrer"
                    csp = response.headers["Content-Security-Policy"]
                    assert csp.startswith("sandbox;") and "default-src 'none'" in csp
                    assert "allow-scripts" not in csp and "allow-same-origin" not in csp
            assert (await get(api + report + "/html" + version, None)).code == 403
            assert (
                await get(api + report + "/html" + version, "alice", "read:users!user=bob")
            ).code == 403
            assert (await get(api + report + "/html")).code == 400
            assert (await get(api + report + "/html?version=" + "0" * 64)).code == 404
            assert (await get(api + report + "/html" + version + "&actor=alice", "bob")).code == 404
            f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
            f["owner"].commit()
            denied = await get(base + report + "/html" + version)
            assert denied.code == 404 and denied.headers["Cache-Control"] == "no-store"
            assert b"<!doctype html>" not in denied.body.lower()
            assert json.loads((await get(api + "?q=" + f["run_id"])).body)["objects"] == []
        finally:
            hub.PROJECTS = previous
            client.close()
            server.stop()
            await server.close_all_connections()

    asyncio.run(journey())
