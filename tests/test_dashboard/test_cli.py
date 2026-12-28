"""Exercise the real owner CLI and strict durable operation contract."""

import json

import pytest
from typer.testing import CliRunner

from ctl import dashboard
from ctl.main import app


@pytest.mark.parametrize("action", ["publish", "rollback", "unpublish"])
def test_management_cli_preserves_explicit_retry_key_and_expected_version(monkeypatch, action):
    calls = []

    def request(*args, **kwargs):
        calls.append((args, kwargs))
        return {"state": "accepted"}

    monkeypatch.setattr(dashboard, "request", request)
    key, review = "a" * 32, "b" * 32
    args = ["dashboard", action, "demo"]
    if action != "unpublish":
        args.append(review)
    result = CliRunner().invoke(app, args + ["--expected-version", "3", "--request-id", key])
    assert result.exit_code == 0, result.output
    expected = {"action": action, "expected_version": 3, "request": key}
    if action != "unpublish":
        expected["review"] = review
    assert calls == [(("POST", "dashboards/demo/releases", expected), {"timeout": 150})]


@pytest.mark.parametrize("bad", ["../other", "demo?token=x", "demo/other", "UPPER"])
def test_bad_app_paths_never_send_request(monkeypatch, bad):
    monkeypatch.setattr(dashboard, "request", lambda *_: pytest.fail("unsafe request"))
    result = CliRunner().invoke(app, ["dashboard", "status", bad])
    assert result.exit_code != 0


def test_status_and_cancellation_are_inspectable_without_resubmission(monkeypatch):
    calls = []
    monkeypatch.setattr(
        dashboard, "request", lambda *args: calls.append(args) or {"state": "checking"}
    )
    key = "a" * 32
    result = CliRunner().invoke(app, ["dashboard", "status", "demo"])
    assert result.exit_code == 0 and json.loads(result.stdout)["state"] == "checking"
    assert CliRunner().invoke(app, ["dashboard", "cancel", "demo", key]).exit_code == 0
    assert calls == [
        ("GET", "dashboards/demo/releases"),
        ("POST", "dashboards/demo/releases", {"action": "cancel", "request": key}),
    ]


def test_release_schema_is_current():
    from pathlib import Path

    from jobs.common.dashboard.models import Release

    assert (
        json.loads(Path("schemas/dashboard-release.v1.json").read_text())
        == Release.model_json_schema()
    )


def test_prepare_uses_the_documented_explicit_provenance_options(monkeypatch, tmp_path):
    configuration = tmp_path / "app.json"
    configuration.write_text('{"app":"demo"}')
    calls = []
    monkeypatch.setattr(dashboard, "prepare_release", lambda *args: calls.append(args) or "a" * 32)
    result = CliRunner().invoke(
        app,
        [
            "dashboard",
            "prepare",
            str(tmp_path),
            "--manifest",
            "file:///owned/manifest.json",
            "--configuration",
            str(configuration),
            "--retention",
            "published_v1",
        ],
    )
    assert result.exit_code == 0, result.output
    assert calls == [("file:///owned/manifest.json", tmp_path, {"app": "demo"}, "published_v1")]
