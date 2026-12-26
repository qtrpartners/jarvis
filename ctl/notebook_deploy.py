"""Submit and inspect a durable notebook transaction over bounded SSH calls."""

from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import typer

from ctl import notebook_transaction
from ctl.commands._util import REPO_ROOT, deployment_env_file, detect_cloud, load_env, ssh_target
from ctl.release import Release

SSH_OPTIONS = [
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=15",
    "-o",
    "ServerAliveInterval=10",
    "-o",
    "ServerAliveCountMax=2",
]


class OperationUncertain(RuntimeError):
    """The host may still be changing state; the client must not compensate."""


def remote(host: str, args: list[str], *, timeout: int = 45) -> str:
    result = subprocess.run(
        ["ssh", *SSH_OPTIONS, host, shlex.join(args)],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    return result.stdout.strip()


def status(host: str, operation: str) -> dict:
    directory = notebook_transaction.operation_directory(notebook_transaction.ROOT, operation)
    return json.loads(
        remote(host, ["sudo", "python3", str(directory / "runner.py"), "status", operation])
    )


def submit(
    host: str, env: dict[str, str], release: Release, release_id: str, *, rollback: bool = False
) -> str:
    operation = uuid.uuid4().hex
    directory = notebook_transaction.operation_directory(notebook_transaction.ROOT, operation)
    typer.echo(
        f"notebook operation {operation}; inspect with: ctl deploy-status notebook {operation}"
    )
    with tempfile.TemporaryDirectory(prefix="jarvis-notebook-deploy-") as temporary:
        local = Path(temporary)
        source = REPO_ROOT / "ctl/notebook_transaction.py"
        shutil.copy2(source, local / "runner.py")
        remote(host, ["mkdir", "-m", "700", "-p", str(directory)])
        # The installed supervisor and its existing capability gate stay intact.
        remote(host, ["sudo", "/usr/local/sbin/jarvis-compose", "capabilities", "notebook"])
        subprocess.run(
            [
                "rsync",
                "-az",
                "--timeout=30",
                "-e",
                shlex.join(["ssh", *SSH_OPTIONS]),
                str(local / "runner.py"),
                f"{host}:{directory}/runner.py",
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        observed = json.loads(
            remote(host, ["sudo", "python3", str(directory / "runner.py"), "inspect"])
        )
        files = {}
        if not rollback:
            payload = local / "payload"
            payload.mkdir(mode=0o700)
            shutil.copytree(REPO_ROOT / "compose", payload / "compose")
            with deployment_env_file(env) as runtime:
                shutil.copy2(runtime, payload / "runtime.env")
            (payload / ".env.tag").write_text(release.env_text())
            evidence = release.env_text() + f"RELEASE_ID={release_id}\n"
            if fingerprint := env.get("RP_CONFIG_FINGERPRINT"):
                evidence += f"RP_CONFIG_FINGERPRINT={fingerprint}\n"
            (payload / ".release-evidence").write_text(evidence)
            files = notebook_transaction.file_hashes(payload)
        request = {
            "schema_version": 1,
            "operation": operation,
            "expected_state": observed["state"],
            "mode": "rollback" if rollback else "deploy",
            "files": files,
            "runner_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        }
        notebook_transaction.write_json(local / "request.json", request)
        for path in local.rglob("*"):
            path.chmod(0o700 if path.is_dir() else 0o600)
        subprocess.run(
            [
                "rsync",
                "-az",
                "--timeout=30",
                "-e",
                shlex.join(["ssh", *SSH_OPTIONS]),
                str(local) + "/",
                f"{host}:{directory}/",
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        # Once started, the service owns the full operation. Never resubmit an
        # ambiguous start under a new ID or roll it back from the client.
        try:
            remote(
                host,
                [
                    "sudo",
                    "systemd-run",
                    "--quiet",
                    "--no-block",
                    "--unit=jarvis-notebook-deploy-" + operation,
                    "--property=Type=exec",
                    "--property=UMask=0077",
                    "--property=RuntimeMaxSec=2100",
                    "--property=TimeoutStopSec=450",
                    "python3",
                    str(directory / "runner.py"),
                    "execute",
                    operation,
                ],
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise OperationUncertain(
                f"submission outcome unknown; inspect notebook operation {operation}; "
                "do not resubmit"
            ) from exc
    return operation


def deploy_notebook(
    host: str, env: dict[str, str], release: Release, release_id: str, *, rollback: bool = False
) -> None:
    operation = submit(host, env, release, release_id, rollback=rollback)
    deadline = time.monotonic() + 2150
    while time.monotonic() < deadline:
        try:
            observed = status(host, operation)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            raise OperationUncertain(
                f"connection lost; host owns notebook operation {operation}; "
                "inspect before another change"
            ) from exc
        phase = observed["phase"]
        if phase == "committed":
            typer.echo(f"notebook operation {operation} committed")
            return
        if phase in {"rolled_back", "rejected", "recovery_required"}:
            raise RuntimeError(f"notebook operation {operation}: {phase}")
        time.sleep(3)
    raise OperationUncertain(
        f"notebook operation {operation} observation timed out; inspect before changing it"
    )


def deployment_status(
    role: str = typer.Argument(...), operation: str = typer.Argument(...)
) -> None:
    """Read a retained notebook transaction after disconnect; never resubmit it."""
    env = load_env()
    if role != "notebook" or detect_cloud(env) != "gcp":
        raise typer.BadParameter("durable deployment status currently requires a GCP notebook")
    typer.echo(json.dumps(status(ssh_target(env, role), operation), indent=2, sort_keys=True))
