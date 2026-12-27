"""Open a shell in a running container, or in a fresh one locally."""

from __future__ import annotations

import shlex

import typer

from ctl.commands._util import (
    ENV_FILE,
    detect_cloud,
    load_env,
    resolve_tag,
    sh,
    ssh_target,
)
from ctl.commands.deploy import _portable_compose
from ctl.compose_selection import marimo_enabled


def shell(
    role: str = typer.Argument("local", help="control | feed | notebook | local"),
    service: str | None = typer.Option(None, help="Compose service. Defaults per role."),
    tag: str | None = typer.Option(None, help="For 'local', the tag to run."),
) -> None:
    """Interactive shell in the platform image."""
    env = load_env()

    if role == "local":
        resolved = resolve_tag(tag, allow_dirty=True)
        sh(
            [
                "docker",
                "run",
                "--rm",
                "-it",
                "--env-file",
                str(ENV_FILE),
                f"{env['IMAGE']}:{resolved}",
                "bash",
            ],
            check=False,
        )
        return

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

    sh(
        [
            "ssh",
            "-t",
            host,
            f"cd {remote_dir} && {sudo}{compose_cmd} {flags} "
            + shlex.join(["exec", target, "bash"]),
        ],
        check=False,
    )
