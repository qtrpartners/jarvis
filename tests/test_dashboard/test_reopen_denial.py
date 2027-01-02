"""Unavailable routes cannot substitute for exact native authorization denial."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from tests.test_dashboard.test_linux import previous_viewer_denied


@pytest.mark.parametrize("native", [200, 403, 503])
@pytest.mark.parametrize("route", [200, 302, 403, 503])
def test_removed_route_requires_independent_native_forbidden(native, route):
    calls = []

    async def get(url, **kwargs):
        assert kwargs["max_redirects"] == 0 and kwargs["timeout"] == 5000
        calls.append(url)
        if url == "https://hub/api/authorize":
            assert kwargs["params"] == {"session": "old"}
            return SimpleNamespace(status=native)
        assert url == "https://viewer/dashboard/" and native == 403
        return SimpleNamespace(status=route)

    page = SimpleNamespace(request=SimpleNamespace(get=get))
    invocation = previous_viewer_denied(page, "https://hub/api", "https://viewer/dashboard/", "old")
    if native == 403 and route in {403, 503}:
        assert asyncio.run(invocation) == route
        assert len(calls) == 2
    else:
        with pytest.raises(AssertionError):
            asyncio.run(invocation)


def test_hard_deadline_records_cancelled_stage_without_relaxing_denial_or_exporting_secrets():
    observations = []

    async def get(url, **kwargs):
        assert kwargs["max_redirects"] == 0 and kwargs["timeout"] == 5000
        if url.endswith("/authorize"):
            return SimpleNamespace(status=403)
        await asyncio.Event().wait()

    page = SimpleNamespace(request=SimpleNamespace(get=get))

    async def attempt():
        async with asyncio.timeout(0.01):
            await previous_viewer_denied(
                page,
                "https://hub/api",
                "https://viewer/dashboard/?token=DO-NOT-EXPORT",
                "PRIVATE-SESSION",
                observations=observations,
                viewer=1,
            )

    with pytest.raises(TimeoutError):
        asyncio.run(attempt())
    assert observations[0]["stage"] == "native-authority" and observations[0]["status"] == 403
    assert observations[1]["stage"] == "retired-route"
    assert observations[1]["error_type"] == "CancelledError"
    assert observations[1]["elapsed_seconds"] > 0
    assert "DO-NOT-EXPORT" not in json.dumps(observations)
    assert "PRIVATE-SESSION" not in json.dumps(observations)


def test_successful_observation_retains_independent_denial_statuses():
    observations = []

    async def get(url, **kwargs):
        return SimpleNamespace(status=403 if url.endswith("/authorize") else 503)

    page = SimpleNamespace(request=SimpleNamespace(get=get))
    assert (
        asyncio.run(
            previous_viewer_denied(
                page,
                "https://hub/api",
                "https://viewer/dashboard/",
                "private",
                observations=observations,
            )
        )
        == 503
    )
    assert [(r["stage"], r["status"]) for r in observations] == [
        ("native-authority", 403),
        ("retired-route", 503),
    ]
