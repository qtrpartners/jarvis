"""Marimo deployment selection, real Compose rendering and rollback semantics."""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

import pytest

from ctl import compose_selection
from ctl.commands import deploy
from ctl.marimo_runtime import ensure_token, private_token
from ctl.release import Release, parse_release_env

ROOT = Path(__file__).resolve().parents[2]


def policy(enabled=True, **overrides):
    return {
        "RP_NOTEBOOK_MARIMO_ENABLED": "true" if enabled else "false",
        "RP_MARIMO_TOKEN_SECRET_ID": "projects/fixture/secrets/notebook-token/versions/1",
        "RP_ENV": "dev",
        "RP_CLOUD": "gcp",
        **overrides,
    }


def test_toggle_and_missing_storage_are_explicit():
    def names(values):
        return [
            path.name
            for path in compose_selection.compose_files("notebook", values, Path("compose"))
        ]

    assert names({}) == ["notebook.yml"]
    assert names(policy()) == ["notebook.yml", "notebook.marimo.yml"]
    for invalid in ("yes", "1", "TRUE", ""):
        with pytest.raises(ValueError, match="true or false"):
            names(policy(RP_NOTEBOOK_MARIMO_ENABLED=invalid))
    with pytest.raises(ValueError, match="durable"):
        names(policy(RP_ENV="stage"))
    with pytest.raises(ValueError, match="mount path"):
        names(policy(RP_NOTEBOOK_STORAGE_MODE="gcp-pd"))
    with pytest.raises(ValueError, match="SECRET_ID"):
        names(policy(RP_MARIMO_TOKEN_SECRET_ID=""))


@pytest.mark.parametrize("cloud,systemd", [("gcp", True), ("aws", False), ("azure", False)])
@pytest.mark.parametrize("enabled", [False, True])
def test_real_compose_keeps_editors_pinned_private_and_on_the_same_mount(
    tmp_path, cloud, systemd, enabled
):
    env = policy(
        enabled,
        RP_CLOUD=cloud,
        NOTEBOOKS_HOST_PATH=str(tmp_path),
        RP_NOTEBOOK_STORAGE_MODE="gcp-pd",
    )
    values = env | {
        "IMAGE": "example.invalid/runtime",
        "IMAGE_TAG": "fixture",
        "IMAGE_DIGEST_SUFFIX": "@sha256:" + "a" * 64,
        "RP_STORAGE_URI": "s3://fixture-data",
        "RP_SCRATCH_URI": "s3://fixture-scratch",
        "RP_REGION": "us-east-1",
        "RP_AWS_PLATFORM_LOG_GROUP": "/jarvis/stage/platform",
    }
    runtime = tmp_path / "runtime.env"
    runtime.write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    args = ["docker", "compose", "--env-file", str(runtime)]
    for path in compose_selection.compose_files("notebook", env, ROOT / "compose", systemd=systemd):
        args += ["-f", str(path)]
    result = subprocess.run(
        args + ["config", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    services = json.loads(result.stdout)["services"]
    assert set(services) == ({"jupyter", "marimo"} if enabled else {"jupyter"})
    for service in services.values():
        assert service["image"] == "example.invalid/runtime:fixture@sha256:" + "a" * 64
        (mount,) = [entry for entry in service["volumes"] if entry["target"] == "/data/notebooks"]
        assert mount["type"] == "bind" and mount["source"] == str(tmp_path)
        assert all(port["host_ip"] == "127.0.0.1" for port in service["ports"])
    if enabled:
        marimo = services["marimo"]
        assert marimo["user"] == "50000:50000"
        assert marimo["read_only"] and int(marimo["mem_limit"]) == 4 * 1024**3
        assert marimo["healthcheck"]["test"][-1] == "probe"
        assert marimo["logging"]["driver"] == ("awslogs" if cloud == "aws" else "json-file")
        assert marimo["restart"] == ("no" if systemd else "unless-stopped")


def test_missing_mount_stops_before_any_container_operation(monkeypatch):
    calls = []

    def unavailable(command, **kwargs):
        calls.append(command)
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(subprocess, "run", unavailable)
    with pytest.raises(subprocess.CalledProcessError):
        compose_selection.verify_storage(
            policy(NOTEBOOKS_HOST_PATH="/mnt/missing", RP_NOTEBOOK_STORAGE_MODE="gcp-pd")
        )
    assert calls == [["mountpoint", "-q", "--", "/mnt/missing"]]


def test_running_marimo_without_application_health_is_not_ready(monkeypatch):
    status = "none"

    def run(command, **kwargs):
        if command[-2:] == ["config", "--services"]:
            output = "jupyter\nmarimo\n"
        elif "inspect" in command:
            health = "healthy" if command[-1] == "jupyter" else status
            output = json.dumps([{"State": {"Status": "running", "Health": {"Status": health}}}])
        else:
            output = command[-1]
        return subprocess.CompletedProcess(command, 0, stdout=output)

    monkeypatch.setattr(subprocess, "run", run)
    assert not compose_selection.health(["compose"], {}, {})["healthy"]
    status = "unhealthy"
    assert not compose_selection.health(["compose"], {}, {})["healthy"]
    status = "healthy"
    assert compose_selection.health(["compose"], {}, {})["healthy"]


def test_secret_reference_materializes_only_a_private_file(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    path = tmp_path / "token"
    monkeypatch.setenv("RP_MARIMO_TOKEN_SECRET_ID", "reference-only")
    monkeypatch.setenv("RP_CLOUD", "gcp")
    monkeypatch.setattr("jobs.common.cloud.fetch_secret", lambda *args: "a" * 43)
    ensure_token(path, workspace)
    assert path.stat().st_mode & 0o777 == 0o600
    assert private_token(path, workspace) == b"a" * 43
    assert not list(tmp_path.glob("*.pending-*"))


def test_failed_enablement_restores_image_configuration_and_service_set(tmp_path, monkeypatch):
    root = tmp_path / "research"
    role = root / "notebook"
    role.mkdir(parents=True)
    for folder in ("compose", "compose.candidate"):
        (role / folder).mkdir()
        (role / folder / "notebook.yml").write_text("fixture")
    old = Release("old", "sha256:" + "a" * 64)
    new = Release("new", "sha256:" + "b" * 64)
    (role / ".env.tag").write_text(old.env_text())
    (role / ".env.candidate-tag").write_text(new.env_text())
    (role / "runtime.env").write_text("RP_NOTEBOOK_MARIMO_ENABLED=false\n")
    (role / "runtime.candidate.env").write_text(
        "".join(f"{key}={value}\n" for key, value in policy().items())
    )

    def shell(command, **kwargs):
        return subprocess.run(
            ["bash", "-c", command[-1].replace("/opt/research", shlex.quote(str(root)))], check=True
        ).returncode

    def read_release(host, path):
        path = Path(path.replace("/opt/research", str(root)))
        return parse_release_env(path.read_text()) if path.exists() else None

    monkeypatch.setattr(deploy, "sh", shell)
    monkeypatch.setattr(deploy, "_read_release_file", read_release)
    deploy._promote_candidate("fixture", "notebook")
    assert compose_selection.marimo_enabled(
        compose_selection.read_environment(role / "runtime.env")
    )
    seen = []

    def activate(*args):
        active = compose_selection.read_environment(role / "runtime.env")
        seen.append(compose_selection.marimo_enabled(active))
        assert read_release("fixture", str(role / ".env.tag")) == old

    monkeypatch.setattr(deploy, "_preflight_candidate", lambda *args: None)
    monkeypatch.setattr(deploy, "_activate_role", activate)
    monkeypatch.setattr(deploy, "_verify_remote_logs", lambda *args: None)
    deploy._rollback_role("fixture", "notebook", "aws", policy())
    assert seen == [False]
    assert not compose_selection.marimo_enabled(
        compose_selection.read_environment(role / "runtime.env")
    )
    assert read_release("fixture", str(role / ".env.tag")) == old
    assert read_release("fixture", str(role / ".env.previous-tag")) == new


def test_shell_and_logs_select_enabled_editor_and_preserve_jupyter_default(monkeypatch):
    from typer.testing import CliRunner

    from ctl.commands import logs, shell
    from ctl.main import app

    calls = []
    env = policy() | {"SSH_USER": "operator", "NOTEBOOK_HOST": "notebook.internal"}
    for module in (logs, shell):
        monkeypatch.setattr(module, "load_env", lambda: env)
        monkeypatch.setattr(module, "ssh_target", lambda *args: "operator@notebook.internal")
        monkeypatch.setattr(module, "sh", lambda args, **kwargs: calls.append(args))
    for arguments, expected in (
        (["shell", "notebook"], "exec jupyter bash"),
        (["shell", "notebook", "--service", "marimo"], "exec marimo bash"),
        (["logs", "notebook", "--service", "marimo", "--no-follow"], "logs --tail 200 marimo"),
    ):
        result = CliRunner().invoke(app, arguments)
        assert result.exit_code == 0, result.exception
        assert expected in calls[-1][-1]
        assert "compose_selection.py" in calls[-1][-1]
        assert "--systemd --project-name jarvis-notebook --" in calls[-1][-1]
    env["RP_NOTEBOOK_MARIMO_ENABLED"] = "false"
    count = len(calls)
    assert CliRunner().invoke(app, ["shell", "notebook", "--service", "marimo"]).exit_code != 0
    assert len(calls) == count


def test_secret_failure_has_no_provider_message_or_value(tmp_path, monkeypatch):
    def denied(*args):
        raise RuntimeError("private-provider-response-secret-value")

    monkeypatch.setenv("RP_MARIMO_TOKEN_SECRET_ID", "reference-only")
    monkeypatch.setattr("jobs.common.cloud.fetch_secret", denied)
    with pytest.raises(ValueError, match="^Marimo secret is unavailable or invalid$"):
        ensure_token(tmp_path / "token", tmp_path / "workspace")
    assert not (tmp_path / "token").exists()
