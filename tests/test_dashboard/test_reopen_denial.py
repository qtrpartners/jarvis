"""Unavailable routes cannot substitute for exact native authorization denial."""

import asyncio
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
