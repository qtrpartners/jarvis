"""Opt-in cached Chromium replay of static rendering and active-content isolation."""

import asyncio
import base64
import hashlib
import json
import os
from types import SimpleNamespace

import pytest

pytest.importorskip("playwright.async_api")
from jupyterhub.scopes import parse_scopes
from playwright.async_api import async_playwright
from tornado import httpserver, netutil, web

from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects import hub
from tests.test_projects.test_hub import human
from tests.test_projects.test_publications import published as published

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_PROJECT_REPORT_BROWSER") != "1",
        reason="explicit local Chromium replay; deployed browser qualification remains separate",
    ),
]


def test_report_renders_and_sandbox_blocks_scripts_network_and_cookie_access(published):
    f = published

    class SyntheticPage(hub.ReportPage):
        async def prepare(self):
            self._jupyterhub_user = human("alice")
            self.parsed_scopes = parse_scopes(["read:users!user=alice"])

        write_error = hub.ProjectAPI.write_error

    async def replay():
        received = []

        class NetworkProbe(web.RequestHandler):
            def get(self):
                received.append(self.request.path)
                self.set_status(204)
                self.finish()

        app = web.Application(
            [
                (r"/hub/projects/(test_project)/reports/([0-9a-f]{32})/(html|pdf)", SyntheticPage),
                (r"/blocked-.*", NetworkProbe),
            ],
            hub=SimpleNamespace(base_url="/hub/"),
            db=SimpleNamespace(dirty=False),
        )
        sockets = netutil.bind_sockets(0, "127.0.0.1")
        server = httpserver.HTTPServer(app)
        server.add_sockets(sockets)
        origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
        previous = hub.PROJECTS
        hub.configure(f["service"])
        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                try:
                    context = await browser.new_context()
                    await context.add_cookies(
                        [
                            {
                                "name": "synthetic-hub-cookie",
                                "value": "test-only",
                                "url": origin,
                            }
                        ]
                    )
                    page = await context.new_page()
                    base = (
                        origin
                        + "/hub/projects/test_project/reports/"
                        + f["report_id"]
                        + "/html?version="
                    )
                    response = await page.goto(base + f["version"])
                    assert response.status == 200
                    assert await page.locator("h1").is_visible()
                    assert await page.get_by_role(
                        "heading", name="Required provenance"
                    ).is_visible()
                    payload = (
                        f["owner"]
                        .execute(
                            "SELECT payload FROM publication_record WHERE id=%s",
                            (f["report_id"],),
                        )
                        .fetchone()[0]
                    )
                    bundle = json.loads(bytes(payload))
                    active = (
                        b"<html><head><style>h1{color:rgb(1,2,3)}</style></head><body>"
                        b"<h1>Sandbox probe</h1><script>window.reportExecuted=true;"
                        b"fetch('/blocked-script-network')</script>"
                        b"<img src='/blocked-image-network'></body></html>"
                    )
                    bundle["html"] = base64.b64encode(active).decode()
                    bundle["artifacts"]["report.html"] = {
                        "sha256": hashlib.sha256(active).hexdigest(),
                        "bytes": len(active),
                    }
                    raw = canonical_json(bundle)
                    version = hashlib.sha256(raw).hexdigest()
                    f["owner"].execute(
                        "UPDATE publication_record SET payload=%s,sha256=%s WHERE id=%s",
                        (raw, version, f["report_id"]),
                    )
                    f["owner"].commit()
                    response = await page.goto(base + version)
                    assert response.status == 200
                    assert await page.locator("h1").inner_text() == "Sandbox probe"
                    assert (
                        await page.locator("h1").evaluate("(e)=>getComputedStyle(e).color")
                        == "rgb(1, 2, 3)"
                    )
                    assert await page.evaluate("window.reportExecuted") is None
                    assert (
                        await page.evaluate(
                            "()=>{try{return document.cookie}catch(e){return e.name}}"
                        )
                        == "SecurityError"
                    )
                    # Browser request events include CSP-blocked attempts.
                    # The receiving HTTP server measures actual delivery.
                    assert received == []
                finally:
                    await browser.close()
        finally:
            hub.PROJECTS = previous
            server.stop()
            await server.close_all_connections()

    asyncio.run(replay())
