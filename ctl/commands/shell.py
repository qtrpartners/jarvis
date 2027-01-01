"""Open a shell in a running container, or in a fresh one locally."""

from __future__ import annotations

import shlex
from typing import Literal

import typer

from ctl.commands._util import (
    detect_cloud,
    load_env,
    resolve_tag,
    sh,
    ssh_target,
)
from ctl.commands.deploy import _portable_compose
from ctl.compose_selection import marimo_enabled
from ctl.configuration import ConfigurationError, require_current_configuration
from ctl.host_platform import container_user, local_runtime
from jobs.common.data_access import DataAccessError


def shell(
    role: Literal["control", "feed", "notebook", "local"] = typer.Argument("local"),
    service: str | None = typer.Option(None, help="Compose service. Defaults per role."),
    tag: str | None = typer.Option(None, help="For 'local', the tag to run."),
) -> None:
    """Interactive shell in the platform image."""
    if service is not None and (not service or service.startswith("-")):
        raise typer.BadParameter("service must be a Compose service name")
    env = load_env()

    if role == "local":
        if not env.get("IMAGE"):
            typer.secho(
                "IMAGE is missing; select a runtime with ctl config render",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(1)
        try:
            require_current_configuration(env, refresh_terraform=False)
        except (ConfigurationError, OSError, ValueError):
            typer.secho(
                "local shell configuration is invalid or stale; run ctl config status "
                "and render the configuration again",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(1) from None
        resolved = resolve_tag(tag, allow_dirty=True)
        try:
            with local_runtime(env) as (runtime, mounts):
                status = sh(
                    [
                        "docker",
                        "run",
                        "--rm",
                        "-it",
                        "--env-file",
                        str(runtime),
                        "--user",
                        container_user(),
                        *mounts,
                        f"{env['IMAGE']}:{resolved}",
                        "bash",
                    ],
                    check=False,
                )
        except (ValueError, OSError, DataAccessError):
            typer.secho(
                "invalid local runtime configuration; run ctl config status and check "
                "the runtime mappings",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(1) from None
        raise typer.Exit(status)

    default_service = {"control": "scheduler", "feed": "feed", "notebook": "jupyter"}
    target = service or default_service.get(role, role)
    if role == "notebook" and target not in {"jupyter", "marimo"}:
        raise typer.BadParameter("notebook service must be jupyter or marimo")
    if role == "notebook" and target == "marimo" and not marimo_enabled(env):
        raise typer.BadParameter("Marimo service is disabled in selected configuration")
    host = ssh_target(env, role)
    remote_dir = f"/opt/research/{role}"
    gcp = detect_cloud(env) == "gcp"
    sudo = "sudo " if gcp else ""
    compose_cmd, flags = _portable_compose(remote_dir, role, ".env.tag")
    if gcp:
        compose_cmd = (
            compose_cmd.removesuffix(" --") + f" --systemd --project-name jarvis-{role} --"
        )

    status = sh(
        [
            "ssh",
            "-t",
            host,
            f"cd {remote_dir} && {sudo}{compose_cmd} {flags} "
            + shlex.join(["exec", target, "bash"]),
        ],
        check=False,
    )
    raise typer.Exit(status)
