"""Legacy child streams/status and configuration boundaries on every native host."""

from __future__ import annotations

import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from ctl.commands import _util
from ctl.configuration import write_configuration
from ctl.host_platform import container_path, container_user
from ctl.main import app
from tests.test_ctl.test_configuration import _render


def mock_children(monkeypatch, fake):
    # Private-file ACL setup uses subprocesses on Windows. Exercise those real
    # protections and replace only the Docker/SSH workload process.
    actual = subprocess.run

    def run(command, **kwargs):
        if command[0] in {"docker", "ssh"}:
            return fake(command, **kwargs)
        return actual(command, **kwargs)

    monkeypatch.setattr(_util.subprocess, "run", run)


@pytest.fixture
def selected_env(tmp_path, monkeypatch):
    local = tmp_path / ".env"
    local.write_text("IMAGE=registry/image\nRP_ENV=dev\nNOTEBOOK_HOST=notebook.example.invalid\n")
    monkeypatch.setattr(_util, "ENV_FILE", local)
    return local


@pytest.mark.parametrize(
    "arguments",
    [
        ["shell", "local", "--tag", "test"],
        ["shell", "notebook"],
        ["logs", "notebook", "--no-follow"],
    ],
)
@pytest.mark.parametrize("status", [0, 42, 130, 255, -2, -15])
def test_child_exit_status_is_preserved(selected_env, monkeypatch, arguments, status):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, status)

    mock_children(monkeypatch, run)
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == (status if status >= 0 else 128 - status), result.exception
    assert len(calls) == 1


@pytest.mark.parametrize("interrupted", [False, True])
def test_generated_config_projection_is_private_and_removed(
    selected_env, tmp_path, monkeypatch, interrupted
):
    generated = tmp_path / "runtime.env"
    rendered = _render(tmp_path)
    write_configuration(rendered, generated)
    selected_env.write_text(f"RP_CONFIG_FILE={generated}\nSSH_USER=private-operator\n")
    paths = []

    def run(command, **kwargs):
        assert command[:5] == ["docker", "run", "--rm", "-it", "--env-file"]
        runtime = Path(command[5])
        paths.append(runtime)
        payload = dict(line.split("=", 1) for line in runtime.read_text().splitlines())
        assert payload == _util.deployment_env(rendered.values)
        assert payload["RP_STORAGE_URI"] == rendered.values["RP_STORAGE_URI"]
        assert not {"RP_CONFIG_FILE", "SSH_USER", "CONTROL_HOST"} & payload.keys()
        if os.name != "nt":
            assert stat.S_IMODE(runtime.stat().st_mode) == 0o600
        if interrupted:
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, 42)

    mock_children(monkeypatch, run)
    result = CliRunner().invoke(app, ["shell", "local", "--tag", "test"])
    assert result.exit_code == (130 if interrupted else 42), result.exception
    assert len(paths) == 1 and not paths[0].exists()
    assert "private-operator" not in result.output


@pytest.mark.parametrize("damage", ["file", "overlay", "manifest", "missing"])
def test_stale_generated_config_never_starts_docker(selected_env, tmp_path, monkeypatch, damage):
    generated = tmp_path / "runtime.env"
    overlay = tmp_path / "team.toml"
    overlay.write_text('schema_version = 1\n[metadata]\nkind = "extension"\n')
    rendered = _render(tmp_path, overlays=[overlay])
    manifest = write_configuration(rendered, generated)
    selected_env.write_text(f"RP_CONFIG_FILE={generated}\n")
    if damage == "file":
        generated.write_text(generated.read_text().replace("RP_ENV=dev", "RP_ENV=stage"))
    elif damage == "overlay":
        overlay.write_text(overlay.read_text() + "# changed\n")
    elif damage == "manifest":
        manifest.unlink()
    else:
        generated.unlink()

    def unexpected(*args, **kwargs):
        pytest.fail("invalid configuration started a subprocess")

    mock_children(monkeypatch, unexpected)
    result = CliRunner().invoke(app, ["shell", "local", "--tag", "test"])
    assert result.exit_code == 1, result.exception
    assert "configuration" in result.output


def test_local_output_uses_approved_native_mount_mapping(selected_env, tmp_path, monkeypatch):
    output = tmp_path / "Private output étude"
    selected_env.write_text(selected_env.read_text() + f"RP_LOCAL_ROOT={output}\n")

    def run(command, **kwargs):
        runtime = Path(command[command.index("--env-file") + 1])
        values = dict(line.split("=", 1) for line in runtime.read_text().splitlines())
        assert values["RP_LOCAL_ROOT"] == container_path(output)
        assert command[command.index("--user") + 1] == container_user()
        assert f"type=bind,source={output},target={container_path(output)}" in command
        return subprocess.CompletedProcess(command, 0)

    mock_children(monkeypatch, run)
    result = CliRunner().invoke(app, ["shell", "local", "--tag", "test"])
    assert result.exit_code == 0, result.exception


@pytest.mark.parametrize(
    "contents",
    [
        "IMAGE=registry/image\nAWS_SECRET_ACCESS_KEY=private-canary\n",
        "IMAGE=registry/image\nRP_RESOURCE_CONFIG=private-canary\n",
        "IMAGE=registry/image\nIMAGE=private-canary\n",
        "IMAGE=registry/image\nprivate-canary\n",
        "RP_ENV=dev\n",
    ],
)
def test_invalid_config_is_actionable_and_redacted(selected_env, monkeypatch, contents):
    selected_env.write_text(contents)

    def unexpected(*args, **kwargs):
        pytest.fail("invalid configuration started a subprocess")

    mock_children(monkeypatch, unexpected)
    result = CliRunner().invoke(app, ["shell", "local", "--tag", "test"])
    assert result.exit_code in {1, 2}, result.exception
    assert "private-canary" not in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("command", ["shell", "logs"])
def test_remote_service_boundary_and_role_validation(selected_env, monkeypatch, command):
    selected_env.write_text(selected_env.read_text() + "CONTROL_HOST=control.example.invalid\n")
    calls = []
    mock_children(
        monkeypatch,
        lambda args, **kwargs: calls.append(args) or subprocess.CompletedProcess(args, 0),
    )
    service = "a b; $(touch should-not-exist)"
    result = CliRunner().invoke(app, [command, "control", "--service", service])
    assert result.exit_code == 0, result.exception
    words = shlex.split(calls[-1][-1])
    assert service in words  # One argument in the remote command; never evaluated by a shell.
    count = len(calls)
    for args in ([command, "control; touch bad"], [command, "control", "--service=--help"]):
        assert CliRunner().invoke(app, args).exit_code == 2
        assert len(calls) == count


@pytest.mark.parametrize("failure", [KeyboardInterrupt, FileNotFoundError, PermissionError])
def test_child_start_and_interrupt_errors(selected_env, monkeypatch, failure):
    def run(*args, **kwargs):
        raise failure("private-canary")

    mock_children(monkeypatch, run)
    result = CliRunner().invoke(app, ["logs", "notebook"])
    assert result.exit_code == (130 if failure is KeyboardInterrupt else 127), result.exception
    assert "private-canary" not in result.output


def test_real_subprocess_status_and_timeout():
    assert _util.sh([sys.executable, "-c", "raise SystemExit(42)"], check=False) == 42
    assert (
        _util.sh([sys.executable, "-c", "import time; time.sleep(10)"], check=False, timeout=1)
        == 124
    )
    with pytest.raises(typer.Exit) as error:
        _util.sh([sys.executable, "-c", "raise SystemExit(7)"])
    assert error.value.exit_code == 7


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish", "powershell", "pwsh"])
def test_opt_in_completion_script(shell):
    result = CliRunner().invoke(app, ["completion", shell])
    assert result.exit_code == 0, result.exception
    assert "_CTL_COMPLETE" in result.output
    assert CliRunner().invoke(app, ["completion", "unsupported"]).exit_code == 2


def test_completion_protocol_still_runs():
    result = CliRunner().invoke(
        app,
        [],
        prog_name="ctl",
        env={"_CTL_COMPLETE": "complete_zsh", "_TYPER_COMPLETE_ARGS": "ctl she"},
    )
    assert result.exit_code == 0, result.exception
    assert "shell" in result.output
