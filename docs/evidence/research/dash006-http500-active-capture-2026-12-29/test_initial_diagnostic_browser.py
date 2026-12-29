"""Cancellation, privacy and bounded initial-only control flow."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import browser_probe as probe
from diagnostic_browser import CapturedInitialHTTP500, InitialViewersComplete, diagnose

CONFIG = {
    "base_url": "https://dash005.jarvis.internal",
    "origins": {
        "alice": "https://alice.dash005.jarvis.internal",
        "bob": "https://bob.dash005.jarvis.internal",
    },
}


class Page:
    def on(self, event, callback):
        self.callback = callback

    def emit(
        self, status, method="POST", route="/hub/dashboards/demo?secret=NEVEREXPORT"
    ):
        self.callback(
            SimpleNamespace(
                status=status,
                url=CONFIG["base_url"] + route,
                request=SimpleNamespace(
                    method=method, is_navigation_request=lambda: True
                ),
            )
        )


def test_first_500_stops_original_work_restores_functions_and_excludes_private_url(
    monkeypatch,
):
    page = Page()
    report = {}
    closed = []
    login = AsyncMock(return_value=page)
    viewer = AsyncMock(return_value=1.0)
    monkeypatch.setattr(probe, "login", login)
    monkeypatch.setattr(probe, "viewer", viewer)

    async def original(args, config, result):
        try:
            result["stage"] = "initial_viewers"
            p = await probe.login(None, config, "bob", [])
            p.emit(500)
            await asyncio.sleep(30)
            pytest.fail("original journey continued after500")
        finally:
            closed.append(True)
            result["browser_closed"] = True

    with pytest.raises(CapturedInitialHTTP500):
        asyncio.run(diagnose(None, CONFIG, report, original=original))
    assert closed == [True] and probe.login is login and probe.viewer is viewer
    assert (
        report["diagnostic_completed"] is True
        and report["qualified_client_slice"] is False
    )
    assert (
        report["first_HTTP500"]["actor"] == "bob"
        and report["first_HTTP500"]["route"] == "managed"
    )
    assert (
        report["first_HTTP500"]["method"] == "POST"
        and report["first_HTTP500"]["navigation"] is True
    )
    assert "NEVEREXPORT" not in json.dumps(report) and "secret" not in json.dumps(
        report
    )


def test_successful_pair_stops_before_widgets_without_qualifying(monkeypatch):
    page = Page()
    report = {}
    closed = []
    monkeypatch.setattr(probe, "login", AsyncMock(return_value=page))
    monkeypatch.setattr(probe, "viewer", AsyncMock(return_value=1.0))

    async def original(args, config, result):
        try:
            await probe.viewer(page, config["origins"]["alice"], 1.0)
            await probe.viewer(page, config["origins"]["bob"], 1.0)
            pytest.fail("diagnostic entered widgets/reopening/revocation")
        finally:
            closed.append(True)

    with pytest.raises(InitialViewersComplete):
        asyncio.run(diagnose(None, CONFIG, report, original=original))
    assert (
        closed == [True]
        and report["diagnostic_terminal"] == "initial_viewers_complete_no_500"
    )
    assert [x["actor"] for x in report["initial_viewer_seconds"]] == ["alice", "bob"]
    assert report["qualified_client_slice"] is False


def test_original_failure_is_preserved_and_does_not_become_diagnostic_success(
    monkeypatch,
):
    report = {}
    error = ValueError("NEVEREXPORT")

    async def original(*args):
        raise error

    with pytest.raises(ValueError) as caught:
        asyncio.run(diagnose(None, CONFIG, report, original=original))
    assert caught.value is error and report["diagnostic_completed"] is False
    assert "NEVEREXPORT" not in json.dumps(report)
