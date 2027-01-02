"""Native source preview is exact inert text and rechecks copied links."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from jupyterhub.scopes import parse_scopes
from tornado import httpclient, httpserver, netutil, web

from jobs.common.projects import hub
from tests.test_projects.test_documents import collaboration as collaboration
from tests.test_projects.test_documents import document_refs
from tests.test_projects.test_documents import project_document as project_document
from tests.test_projects.test_hub import human

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_shared_notebook_search_exact_preview_and_revoked_copied_link(
    project_document, monkeypatch
):
    f = project_document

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

        async def get(path, actor="bob"):
            return await client.fetch(
                origin + path,
                headers={"X-Test-Actor": actor} if actor else {},
                raise_error=False,
                follow_redirects=False,
                request_timeout=10,
            )

        try:
            api, browser = "/hub/api/projects/test_project", "/hub/projects/test_project"
            response = await get(api + "?kind=document&q=study")
            assert response.code == 200
            reference = document_refs(f, "bob")[0]
            assert json.loads(response.body)["objects"][0]["id"] == reference.id
            version = "?version=" + reference.version
            source = "/documents/" + reference.id + "/source" + version
            detail = await get(browser + "/objects/document/" + reference.id + version)
            assert detail.code == 200 and (browser + source).encode() in detail.body
            for root in (api, browser):
                preview = await get(root + source)
                assert preview.code == 200 and preview.body == f["source"]
                assert preview.headers["Content-Type"].startswith("text/plain")
                assert preview.headers["Cache-Control"] == "no-store"
                assert preview.headers["X-Content-Type-Options"] == "nosniff"
                assert preview.headers["Referrer-Policy"] == "no-referrer"
                assert preview.headers["Content-Security-Policy"].startswith("sandbox;")
                assert preview.headers["X-Jarvis-Document-Version"] == reference.version
            assert (await get(api + source, None)).code == 403
            assert (await get(api + source.replace(reference.version, "0" * 64))).code == 404
            f["owner"].execute("DELETE FROM collaboration_grant")
            f["owner"].commit()
            assert json.loads((await get(api + "?kind=document")).body)["objects"] == []
            assert (await get(browser + source)).code == 404
        finally:
            client.close()
            server.stop()
            await server.close_all_connections()

    asyncio.run(journey())
