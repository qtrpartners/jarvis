"""Run a bounded interactive session on an explicitly selected Docker host."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Annotated, Literal

import typer

from ctl.commands._util import private_environment_file
from ctl.host_platform import container_user, local_environment
from jobs.common.analysis import AnalysisPolicy
from jobs.common.profiles import read
from jobs.common.resources import AdmissionConfig, cost_labels, resource_class


def session(
    workspace: Path,
    image: Annotated[str, typer.Option()],
    profile_identity: Annotated[Path, typer.Option()],
    role: Literal["jupyter", "marimo"] = "jupyter",
    resource: str = "small",
    ttl: int = 1800,
    idle: int = 600,
    port: int = 8888,
) -> None:
    """Start an admitted, idle/TTL-bounded editor; Ctrl+C removes its container.

    Run on the Linux runtime host that owns the workspace and private database
    paths. Remote clients connect with the existing private SSH/IAP transport.
    Infrastructure provisioning remains Terraform's responsibility.
    """
    from ctl.research.cli import config

    if sys.platform != "linux" or os.getuid() == 0:
        raise typer.BadParameter(
            "run managed sessions as the non-root owner on the Linux runtime host"
        )
    user = container_user()
    uid, gid = user.split(":")
    values = config()
    identity = read(profile_identity)
    identity.allows(resource)
    shape = resource_class(resource)
    if workspace.is_symlink():
        raise typer.BadParameter("workspace must not be a symlink")
    workspace = workspace.resolve(strict=True)
    if not workspace.is_dir() or not 0 < idle <= ttl <= shape["timeout_seconds"]:
        raise typer.BadParameter("workspace and lifetime must satisfy the resource policy")
    import re

    if not 1024 <= port <= 65535 or not re.fullmatch(
        r"(?:[a-zA-Z0-9./:_-]+@)?sha256:[0-9a-f]{64}", image
    ):
        raise typer.BadParameter("use an immutable image and an unprivileged loopback port")
    admission = AdmissionConfig.from_env(values)
    policy = AnalysisPolicy.from_env(values)
    if not admission.managed or values.get("RP_CLOUD") != identity.cloud:
        raise typer.BadParameter("session needs managed admission for its declared cloud")
    values |= {"RP_COST_OWNER": policy.principal.lower(), "RP_COST_PROJECT": policy.project.lower()}
    # Compare actual daemon bytes before launching; tags cannot select a profile.
    checked = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "cat",
            image,
            "/app/runtime-profile.json",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if json.loads(checked.stdout) != identity.model_dump(mode="json"):
        raise typer.BadParameter("image differs from the reviewed runtime profile")
    values, mounts = local_environment(values)
    name = "jarvis-session-" + uuid.uuid4().hex
    args = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--user",
        user,
        "--env",
        "HOME=/home/app",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "256",
        "--cpus",
        str(shape["cpu"]),
        "--memory",
        f"{shape['memory_gib']}g",
        "--memory-swap",
        f"{shape['memory_gib']}g",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=512m",
        "--tmpfs",
        f"/home/app:rw,uid={uid},gid={gid},size=128m",
        "--publish",
        f"127.0.0.1:{port}:{8888 if role == 'jupyter' else 2718}",
        "--mount",
        f"type=bind,src={workspace},dst=/data/notebooks",
    ]
    if identity.profile == "gpu":
        args += ["--gpus", "device=0"]
    args += mounts
    for key, value in cost_labels(resource, values).items():
        args += ["--label", f"{key}={value}"]
    try:
        with private_environment_file(values) as runtime:
            process = subprocess.run(
                [
                    *args,
                    "--env-file",
                    str(runtime),
                    "--entrypoint",
                    "python",
                    image,
                    "-m",
                    "jobs.common.managed_compute",
                    "--workspace",
                    "/data/notebooks",
                    "--resource",
                    resource,
                    "--ttl",
                    str(ttl),
                    "--idle",
                    str(idle),
                    "--",
                    "/usr/local/bin/entrypoint.sh",
                    role,
                ],
                check=False,
            )
            if process.returncode:
                raise typer.Exit(process.returncode)
    finally:
        subprocess.run(["docker", "rm", "--force", name], capture_output=True, timeout=60)
