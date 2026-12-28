"""Ten actual authenticated viewers; fixed budgets and real UI result boundaries."""

import asyncio
import math
import sys
import time

import httpx
import pytest

from jobs.common.dashboard.store import Registry
from jobs.common.resources import Admission, ResourceError, cost_labels
from tests.test_collaboration.test_linux import token


async def qualify(browser, contexts, first_pages, f, config, evidence):
    async def open_viewer(index):
        actor = "load_" + str(index)
        context = await browser.new_context()
        contexts.append(context)
        page = await context.new_page()
        await page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
        await page.locator('input[name="username"]').fill(f["workspace_users"][actor].username)
        await page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
        await page.locator('input[type="submit"],button[type="submit"]').first.click()
        await page.wait_for_url("**/hub/home", timeout=30000)
        started = time.monotonic()
        await page.goto(config.public_url + "/hub/dashboards/demo")
        await page.get_by_role("button", name="Open dashboard", exact=True).click(timeout=120000)
        await page.wait_for_url(
            lambda url: "/dashboard/" in str(url) or "/oauth2/authorize" in str(url), timeout=120000
        )
        if "/oauth2/authorize" in page.url:
            await page.locator('button[type="submit"],input[type="submit"]').first.click()
        await page.get_by_role("slider").wait_for(timeout=120000)
        await page.get_by_text(
            f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}", exact=True
        ).wait_for(timeout=30000)
        seconds = time.monotonic() - started
        assert seconds <= 120
        return page, seconds

    extra = []
    try:
        tasks = [asyncio.create_task(open_viewer(i)) for i in range(2, 10)]
        try:
            opened = await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        extra = [page for page, _ in opened]
        with Registry(config, f["dashboard_env"]) as registry:
            sessions = registry.sessions()
            assert len(sessions) == 10
            assert len({s["username"] for s in sessions}) == 10
        ledger = Admission(config.admission, f["dashboard_env"])
        try:
            with pytest.raises(ResourceError, match="capacity"):
                ledger.acquire("small", cost_labels("small", {"RP_COST_OWNER": "eleventh_viewer"}))
        finally:
            ledger.close()

        async def widget(page, expected_scale):
            await page.get_by_role("slider").focus()
            started = time.monotonic()
            await page.keyboard.press("ArrowRight")
            await page.get_by_text(
                f"Mean close: {f['release'].manifest.metrics['mean_close'] * expected_scale:.4f}",
                exact=True,
            ).wait_for(timeout=30000)
            return time.monotonic() - started

        # Alice is at three after the preceding isolation check; all others
        # begin at two. Measure action-to-render, with one query per viewer.
        timings = await asyncio.gather(
            *(widget(page, 4 if i == 0 else 3) for i, page in enumerate([*first_pages, *extra]))
        )
        p95 = sorted(timings)[math.ceil(len(timings) * 0.95) - 1]
        evidence["ten_viewer_load"] = {
            "viewer_count": 10,
            "queries_per_viewer": 1,
            "cold_seconds": [round(seconds, 3) for _, seconds in opened],
            "warm_seconds": [round(seconds, 3) for seconds in timings],
            "warm_p95_seconds": p95,
            "eleventh_denied": True,
        }
        assert p95 <= 2
        for index, page in enumerate(first_pages):
            await page.keyboard.press("ArrowLeft")
            expected = 3 if index == 0 else 2
            await page.get_by_text(
                f"Mean close: {f['release'].manifest.metrics['mean_close'] * expected:.4f}",
                exact=True,
            ).wait_for(timeout=30000)
    finally:
        primary = sys.exc_info()[0]

        async def stop(index):
            key = token(
                "sqlite:///" + str(config.root / "hub.sqlite"),
                f["workspace_users"]["load_" + str(index)].username,
            )
            async with httpx.AsyncClient(trust_env=False, timeout=45) as client:
                reply = await client.post(
                    config.public_url + "/hub/api/dashboards/demo",
                    headers={"Authorization": "token " + key},
                    json={"action": "stop"},
                )
                assert reply.status_code == 200

        cleanup = await asyncio.gather(*(stop(i) for i in range(2, 10)), return_exceptions=True)
        evidence["load_cleanup_errors"] = sum(isinstance(value, BaseException) for value in cleanup)
        if primary is None:
            assert evidence["load_cleanup_errors"] == 0
            with Registry(config, f["dashboard_env"]) as registry:
                assert len(registry.sessions()) == 2
