from __future__ import annotations

import json

from typer.testing import CliRunner

from ctl.commands import run
from ctl.main import app


def environment(tmp_path, cloud):
    return {
        "IMAGE": "registry/image",
        "RP_ENV": "dev",
        "RP_CLOUD": cloud,
        "RP_REGION": "region",
        "RP_PROJECT_ID": "project",
        "RP_BATCH_JOB_QUEUE": "queue",
        "RP_RESOURCE_CONFIG": json.dumps(
            {
                "state": {
                    "plugin": "postgresql",
                    "host": "db",
                    "database": "admission",
                    "user": "writer",
                    "sslmode": "verify-full",
                    "sslrootcert": "/cert.pem",
                    "credential_env": "TEST_AUTH",
                }
            }
        )
        if cloud != "local"
        else json.dumps(
            {
                "state": {
                    "plugin": "sqlite",
                    "path": str(tmp_path / "private" / "admission.sqlite"),
                }
            }
        ),
    }


def test_manual_remote_class_selection_and_limits(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run, "sh", lambda command: calls.append(command))
    for cloud in ("gcp", "aws"):
        monkeypatch.setattr(run, "load_env", lambda cloud=cloud: environment(tmp_path, cloud))
        result = CliRunner().invoke(app, ["run", "run_var", "--date", "2026-12-20", "--remote"])
        assert result.exit_code == 0, result.exception
        command = calls[-1]
        if cloud == "gcp":
            assert "research-job-large-memory" in command
            assert "7230s" in command
        else:
            assert (
                json.loads(command[command.index("--timeout") + 1])["attemptDurationSeconds"]
                == 7230
            )
            overrides = json.loads(command[command.index("--container-overrides") + 1])
            assert overrides["resourceRequirements"][1]["value"] == "32768"
    result = CliRunner().invoke(
        app,
        [
            "run",
            "build_pnl",
            "--date",
            "2026-12-20",
            "--remote",
            "--resource-class",
            "gpu",
        ],
    )
    assert result.exit_code != 0
    assert len(calls) == 2


def test_manual_local_container_has_limits_labels_and_shared_state(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run, "sh", lambda command: calls.append(command))
    monkeypatch.setattr(run, "load_env", lambda: environment(tmp_path, "local"))
    result = CliRunner().invoke(
        app,
        [
            "run",
            "pull_ohlcv",
            "--date",
            "2026-12-20",
            "--tag",
            "local-test",
        ],
    )
    assert result.exit_code == 0, result.exception
    command = calls[0]
    assert command[command.index("--cpus") + 1] == "1"
    assert command[command.index("--memory") + 1] == "2g"
    assert "RP_RESOURCE_CLASS=small" in command
    assert "resource_class=small" in command
    assert "--mount" in command
