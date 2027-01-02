"""Native completed-run search and exact related report through Hub handlers."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from jupyterhub.scopes import parse_scopes
from tornado import httpclient, httpserver, netutil, web

from jobs.common.projects import hub
from tests.test_projects.test_hub import human
from tests.test_projects.test_publications import publish
from tests.test_projects.test_run_history import completed_run as completed_run

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_standalone_manifest_search_opens_exact_report_and_rechecks_revoke(
    completed_run, monkeypatch
):
    f = completed_run
    report_id, report_version, _ = publish(f, f["uri"])

    class Authentication:
        async def prepare(self):
            self._jupyterhub_user = human("alice")
            self.expanded_scopes = {"read:users!user=alice"}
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
        )
        sockets = netutil.bind_sockets(0, "127.0.0.1")
        server = httpserver.HTTPServer(application)
        server.add_sockets(sockets)
        origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
        client = httpclient.AsyncHTTPClient(force_instance=True)
        monkeypatch.setattr(hub, "PROJECTS", f["service"])

        async def get(path):
            return await client.fetch(
                origin + path,
                raise_error=False,
                follow_redirects=False,
                request_timeout=15,
            )

        try:
            base, api = "/hub/projects/test_project", "/hub/api/projects/test_project"
            response = await get(api + "?kind=run&q=" + f["run_id"])
            references = json.loads(response.body)["objects"]
            assert {r["version"] for r in references} == {f["version"], report_version}
            path = "/objects/run/" + f["run_id"] + "?version=" + f["version"]
            exact = await get(api + path)
            value = json.loads(exact.body)
            assert value["run"]["origin"] == "retained_manifest"
            assert value["related"][0]["id"] == report_id
            assert value["related"][0]["version"] == report_version
            rendered = await get(base + path)
            related = base + "/objects/report/" + report_id + "?version=" + report_version
            assert rendered.code == 200 and related.encode() in rendered.body
            assert exact.headers["Cache-Control"] == "no-store"
            assert all(word not in exact.body for word in (b'"metrics"', b'"parameters"', b'"uri"'))
            f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
            f["owner"].commit()
            assert (await get(api + path)).code == 404
            assert json.loads((await get(api + "?kind=run&q=" + f["run_id"])).body)["objects"] == []
        finally:
            client.close()
            server.stop()
            await server.close_all_connections()

    asyncio.run(journey())
