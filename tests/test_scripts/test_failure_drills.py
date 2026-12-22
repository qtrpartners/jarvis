"""Destructive fixture runner must reject unsafe contexts before container creation."""

from unittest.mock import Mock

import pytest

from scripts import exercise_failure_drills as drill


@pytest.mark.parametrize("context", ["prod", "governed", "remote", "existing", "symlink"])
def test_refuses_unsafe_context_before_creating_container(tmp_path, monkeypatch, context):
    runner = Mock(return_value="unix:///var/run/docker.sock")
    monkeypatch.setattr(drill, "command", runner)
    directory = tmp_path / "evidence"
    if context == "prod":
        monkeypatch.setenv("RP_ENV", "prod")
    elif context == "governed":
        monkeypatch.setenv("RP_ANALYSIS_MODE", "governed")
    elif context == "remote":
        monkeypatch.setenv("DOCKER_HOST", "tcp://remote.invalid:2375")
    elif context == "existing":
        directory.mkdir()
    else:
        directory.symlink_to(tmp_path / "uncreated")
    with pytest.raises(ValueError):
        drill.exercise(directory, "local-image:fixture")
    runner.assert_not_called()
    assert not (directory / "report.json").exists()


def test_remote_docker_context_cannot_create_resources(tmp_path, monkeypatch):
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    runner = Mock(return_value="ssh://remote.invalid")
    monkeypatch.setattr(drill, "command", runner)
    with pytest.raises(ValueError, match="local Unix"):
        drill.exercise(tmp_path / "evidence", "local-image:fixture")
    assert runner.call_count == 1
    assert not (tmp_path / "evidence").exists()


def test_timeout_never_claims_command_success(tmp_path):
    import subprocess
    import sys

    with pytest.raises(subprocess.TimeoutExpired):
        drill.command([sys.executable, "-c", "import time; time.sleep(10)"], {}, timeout=0.1)
