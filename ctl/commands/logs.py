"""Tail logs from a node."""

from __future__ import annotations

import shlex
from typing import Literal

import typer

from ctl.commands._util import detect_cloud, load_env, sh, ssh_target
from ctl.commands.deploy import _portable_compose
from ctl.compose_selection import marimo_enabled


def logs(
    role: Literal["control", "feed", "notebook"] = typer.Argument(...),
    service: str | None = typer.Option(None, help="Restrict to one compose service."),
    lines: int = typer.Option(200, "--lines", "-n", min=1, max=10000, help="Lines of history."),
    follow: bool = typer.Option(True, help="Keep streaming."),
) -> None:
    """Stream container logs over SSH."""
    if service is not None and (not service or service.startswith("-")):
        raise typer.BadParameter("service must be a Compose service name")
    env = load_env()
    host = ssh_target(env, role)
    remote_dir = f"/opt/research/{role}"
    if role == "notebook" and service is not None and service not in {"jupyter", "marimo"}:
        raise typer.BadParameter("notebook service must be jupyter or marimo")
    if role == "notebook" and service == "marimo" and not marimo_enabled(env):
        raise typer.BadParameter("Marimo service is disabled in selected configuration")
    gcp = detect_cloud(env) == "gcp"
    sudo = "sudo " if gcp else ""
    compose_cmd, flags = _portable_compose(remote_dir, role, ".env.tag")
    if gcp:
        compose_cmd = (
            compose_cmd.removesuffix(" --") + f" --systemd --project-name jarvis-{role} --"
        )
    command = f"cd {remote_dir} && {sudo}{compose_cmd} {flags} logs --tail {lines}"
    if follow:
        command += " -f"
    if service:
        command += " " + shlex.quote(service)

    raise typer.Exit(sh(["ssh", "-t", host, command], check=False))
