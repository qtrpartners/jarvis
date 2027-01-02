import asyncio
import os
import re

import pytest

from tests.test_studies.http_fixture import server

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_STUDY_BROWSER") != "1",
        reason="explicit local Chromium replay required",
    ),
]


def test_actual_browser_create_revise_exact_history_and_conflict_preserves_draft(
    studies, monkeypatch
):
    from playwright.async_api import async_playwright

    async def journey():
        async with server(studies, monkeypatch) as origin, async_playwright() as runtime:
            browser = await runtime.chromium.launch(args=["--no-proxy-server"])
            try:
                context = await browser.new_context(extra_http_headers={"X-Test-Actor": "alice"})
                page = await context.new_page()
                await page.goto(origin + "/hub/projects/test_project/records/new")
                await page.locator('input[name="title"]').fill("Synthetic browser study")
                await page.locator('textarea[name="question"]').fill("Synthetic optional question")
                await page.get_by_role("button", name="Save immutable revision").click()
                await page.wait_for_url(re.compile(r"/records/[0-9a-f]{32}/revisions/1\?version="))
                first = page.url
                await page.get_by_role("link", name="Create a new revision").click()
                edit = page.url
                peer = await context.new_page()
                await peer.goto(edit)
                await page.locator('textarea[name="findings"]').fill("Accepted synthetic findings")
                await page.get_by_role("button", name="Save immutable revision").click()
                await page.wait_for_url(re.compile(r"/revisions/2\?version="))
                assert "Accepted synthetic findings" in await page.locator("body").inner_text()
                await peer.locator('textarea[name="findings"]').fill("Unsubmitted peer draft")
                async with peer.expect_response(lambda r: r.request.method == "POST") as response:
                    await peer.get_by_role("button", name="Save immutable revision").click()
                assert (await response.value).status == 409
                await peer.get_by_role("heading", name="Research record changed").wait_for()
                assert (
                    "Unsubmitted peer draft"
                    in await peer.get_by_role(
                        "textbox", name="Your unsaved research content"
                    ).input_value()
                )
                await page.get_by_role("link", name="Revision history").click()
                await page.get_by_role("link", name="Revision 1", exact=True).click()
                await page.wait_for_url(first)
                assert "Accepted synthetic findings" not in await page.locator("body").inner_text()
                assert await page.locator("script").count() == 0
                assert (
                    studies["owner"].execute("SELECT count(*) FROM study_revision").fetchone()[0]
                    == 2
                )
            finally:
                await browser.close()

    asyncio.run(journey())
