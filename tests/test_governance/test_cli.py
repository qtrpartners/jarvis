"""Actual user-facing research view and export use the same individual authority."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from typer.testing import CliRunner

from ctl.main import app
from ctl.research import cli
from tests.test_governance.conftest import actor_environment

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_actual_cli_observes_and_exports_with_private_grants(governed_native, monkeypatch):
    f = governed_native
    values = actor_environment(f)
    values["RP_RESEARCH_OBSERVABILITY_CONFIG"] = json.dumps({"environment": "dev"})
    monkeypatch.setattr(cli, "config", lambda: values)
    today = datetime.now(UTC).date()
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "research",
            "observe",
            "--start",
            (today - timedelta(days=10)).isoformat(),
            "--end",
            (today + timedelta(days=1)).isoformat(),
        ],
    )
    assert result.exit_code == 0, result.exception
    view = json.loads(result.stdout)
    assert view["principal"] == "alice" and view["admission"]["state"] == "unknown"
    root = f["tmp_path"] / "exports"
    root.mkdir(mode=0o700)
    result = runner.invoke(
        app,
        [
            "research",
            "export",
            "ohlcv_hourly",
            str(root / "cli.parquet"),
            "--destination-environment",
            "dev",
            "--max-rows",
            "10",
        ],
    )
    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout)["rows"] == 3
    assert (root / "cli.parquet").exists()
