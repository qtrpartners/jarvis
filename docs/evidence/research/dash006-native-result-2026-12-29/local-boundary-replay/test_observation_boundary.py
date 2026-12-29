"""Simulated boundary controls; not evidence of actual server cleanup time."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import browser_probe as probe
import pytest


@pytest.mark.parametrize("clean_response_seconds", [4.8, 5.05])
def test_unmodified_gate_requires_clean_response_inside_original_deadline(
    monkeypatch, clean_response_seconds
):
    async def run():
        now = [100.0]
        monkeypatch.setattr(probe.time, "monotonic", lambda: now[0])
        observations = iter([
            (2.480379209, 2, 1, 1),
            (3.814728334, 2, 1, 1),
            (clean_response_seconds, 1, 1, 0),
        ])

        async def control(args, config, action):
            if action == "group-revoke":
                now[0] = 101.091662834
                return {"committed": True}
            assert action == "summary"
            elapsed, total, alice, bob = next(observations)
            now[0] = 100.0 + elapsed
            return {"live_sessions": total, "alice_sessions": alice, "bob_sessions": bob}

        async def deny(page, url, deadline, record):
            assert deadline == 105.0
            now[0] = 101.321339999
            record["passed"] = True

        monkeypatch.setattr(probe, "control", control)
        monkeypatch.setattr(probe, "deny", deny)
        monkeypatch.setattr(probe.asyncio, "sleep", AsyncMock())
        report = {}
        arguments = (None, None, SimpleNamespace(url="https://fixture.invalid"), "group-revoke", "bob", report)
        if clean_response_seconds > 5:
            with pytest.raises(AssertionError, match="RevokedSessionStillLive"):
                await probe.revoke_and_wait(*arguments)
            assert report["group_revocation"]["passed"] is False
        else:
            await probe.revoke_and_wait(*arguments)
            assert report["group_revocation"]["passed"] is True
        assert len(report["group_revocation"]["samples"]) == 3
        assert report["group_revocation"]["seconds"] == pytest.approx(clean_response_seconds)

    asyncio.run(run())
