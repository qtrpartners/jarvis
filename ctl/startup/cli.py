"""Installed researcher-facing startup, setup, login and diagnosis."""

from __future__ import annotations

import getpass
import importlib.metadata
import json
import sys
import uuid
from pathlib import Path
from typing import Annotated

import typer

from ctl.startup import notebook
from ctl.startup.context import (
    StartupError,
    Target,
    atomic_write,
    configure,
    home,
    load,
    resolve,
)
from ctl.startup.local import Local
from ctl.startup.remote import Remote
from jobs.common.private_files import assert_private

launcher = typer.Typer(add_completion=False, pretty_exceptions_show_locals=False)


def selected(environment, project, local, remote, profile=None, *, no_input=True):
    if local and remote:
        raise StartupError(
            "conflicting_target",
            "Choose one workspace location.",
            "Pass either --local or --remote.",
            status=2,
        )
    settings = load()
    try:
        target = resolve(
            settings,
            environment,
            project,
            "local" if local else "remote" if remote else None,
            profile,
        )
    except StartupError as error:
        if error.code != "ambiguous_project" or no_input or not sys.stdin.isatty():
            raise
        projects = sorted({target.project for target in settings.targets})
        for index, name in enumerate(projects, 1):
            typer.echo(f"{index}. {name}", err=True)
        choice = typer.prompt("Project number", type=int)
        if not 1 <= choice <= len(projects):
            raise error
        target = resolve(
            settings,
            environment,
            projects[choice - 1],
            "local" if local else "remote" if remote else None,
            profile,
        )
    return settings, target


def context(target: Target) -> dict:
    return {
        "project": target.project,
        "environment": target.environment,
        "target": target.kind,
        "provider": target.provider,
        "profile": target.profile,
        "image": target.image,
    }


def emit(value: dict, *, structured: bool):
    if structured:
        typer.echo(json.dumps(value, sort_keys=True))
    elif value["ok"]:
        selected_context = value.get("context", {})
        if selected_context:
            typer.echo(
                "Jarvis | "
                + " | ".join(
                    str(selected_context[k])
                    for k in ("project", "environment", "target", "profile")
                )
            )
        result = value["result"]
        typer.echo(str(result.get("state", "complete")))
        for key in ("actor", "workspace", "client", "url", "saved_files", "next_step"):
            if result.get(key):
                typer.echo(key.replace("_", " ") + ": " + str(result[key]))
    else:
        error = value["error"]
        typer.echo(f"{error['code']}: {error['message']}\nNext: {error['repair']}", err=True)


def execute(operation, structured, action):
    try:
        value = action()
        emit(
            {"schema_version": 1, "ok": True, "operation": operation, **value},
            structured=structured,
        )
        return value
    except typer.Exit:
        raise
    except (KeyboardInterrupt, typer.Abort):
        error = StartupError(
            "interrupted",
            "Startup was interrupted; saved work is retained.",
            "Retry ctl start to reconcile, or ctl stop to stop the selected workspace.",
            status=130,
        )
    except StartupError as caught:
        error = caught
    except Exception:
        error = StartupError(
            "startup_unavailable",
            "The startup operation could not complete safely.",
            "Run ctl start --doctor; check private settings and the configured target.",
        )
    emit(
        {
            "schema_version": 1,
            "ok": False,
            "operation": operation,
            "error": {"code": error.code, "message": error.message, "repair": error.repair},
            "retention": "Saved files remain; reconcile unresolved workspace operations.",
        },
        structured=structured,
    )
    raise typer.Exit(error.status)


def start(
    environment: str = typer.Argument(
        "dev", help="dev/development, stage/staging/testing, prod/production"
    ),
    project: Annotated[str | None, typer.Option(help="Configured project name.")] = None,
    local: Annotated[
        bool, typer.Option(help="Use the configured local development target.")
    ] = False,
    remote: Annotated[bool, typer.Option(help="Use the configured authorized Hub target.")] = False,
    profile: Annotated[
        str | None, typer.Option(help="Require the target's approved profile.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option(help="Report intended actions without creating resources.")
    ] = False,
    no_input: Annotated[
        bool, typer.Option("--no-input", help="Disable interactive context selection.")
    ] = False,
    no_attach: Annotated[
        bool, typer.Option("--no-attach", help="Start/reconnect without attaching a terminal.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Versioned JSON; implies --no-input --no-attach.")
    ] = False,
    doctor: Annotated[
        bool, typer.Option("--doctor", help="Read-only checks for the selected target.")
    ] = False,
    version: Annotated[
        bool, typer.Option("--version", help="Print installed CLI version.")
    ] = False,
    open_client: Annotated[
        notebook.Client | None,
        typer.Option(
            "--open",
            help="Open a qualified JupyterLab or Marimo client in a managed Hub workspace.",
        ),
    ] = None,
    no_browser: Annotated[
        bool,
        typer.Option(
            "--no-browser",
            help="With --open, print the protected client URL without opening a browser.",
        ),
    ] = False,
) -> None:
    """Start or reconnect an owned workspace; production provides inspection only."""
    if version:
        typer.echo(
            json.dumps(
                {"cli": importlib.metadata.version("research-platform"), "startup_schema": 1}
            )
            if json_output
            else "Jarvis " + importlib.metadata.version("research-platform")
        )
        return

    def action():
        if no_browser and open_client is None:
            raise StartupError(
                "client_required",
                "--no-browser requires a notebook client.",
                "Use --open jupyter or --open marimo with --no-browser.",
                status=2,
            )
        settings, target = selected(
            environment, project, local, remote, profile, no_input=no_input or json_output
        )
        if open_client is not None:
            if target.environment == "prod":
                raise StartupError(
                    "production_read_only",
                    "Production notebook editors are disabled.",
                    "Use jarvis prod for authorized inspection.",
                )
            if target.kind != "remote":
                raise StartupError(
                    "client_target_unsupported",
                    "Notebook opening requires a configured managed Hub target.",
                    "Use --remote for a managed target, or omit --open for a local terminal.",
                )
        attach = not (
            no_attach
            or json_output
            or dry_run
            or doctor
            or open_client
            or target.environment == "prod"
        )
        if attach and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise StartupError(
                "tty_required",
                "An interactive terminal is required for attachment.",
                "Use --no-attach or --json from scripts.",
                status=2,
            )
        backend = Local(settings, target) if target.kind == "local" else Remote(target)
        if not json_output:
            typer.echo(
                "Selected "
                + " | ".join((target.project, target.environment, target.kind, target.profile)),
                err=True,
            )
            typer.echo("Checking the selected context and workspace…", err=True)
        if dry_run:
            if isinstance(backend, Remote):
                value = backend.status()
                result = backend.summary(value) | {"state": "planned", "mutation": False}
            else:
                result = {
                    "state": "planned",
                    "mutation": False,
                    "actions": [
                        "check local runtime/image",
                        "reuse or create owned bounded workspace",
                    ],
                    "runtime_checked": False,
                }
        elif doctor:
            if isinstance(backend, Local):
                backend.prerequisites()
                backend.image(pull=False)
                existing = backend.owned()
                result = {
                    "state": "healthy",
                    "workspace_running": bool(
                        existing and existing.get("State", {}).get("Running")
                    ),
                }
            else:
                result = backend.summary(backend.status()) | {"state": "healthy"}
        else:
            result = backend.ensure()
        if open_client is not None:
            assert isinstance(backend, Remote)
            if dry_run or doctor:
                current = backend.status()
                result.update(
                    client=open_client,
                    url=notebook.handoff(backend, current, open_client),
                    client_readiness_checked=False,
                    browser_opened=False,
                )
                if doctor:
                    result["next_step"] = (
                        "Client startup was not probed; use --open without --doctor to check it."
                    )
            else:
                result = notebook.Notebook(backend, open_client, result).prepare()
                if not (no_browser or json_output):
                    typer.echo(
                        f"Opening {open_client} for {result['actor']} through Hub sign-in…",
                        err=True,
                    )
                    if not notebook.open_browser(result["url"]):
                        emit(
                            {"ok": True, "context": context(target), "result": result},
                            structured=False,
                        )
                        raise StartupError(
                            "browser_unavailable",
                            "The client is ready, but no browser could be opened.",
                            "Open the printed URL, or retry with --no-browser.",
                        )
                    result.update(state="client_opened", browser_opened=True)
        value = {"context": context(target), "result": result}
        if attach:
            # Print context before child streams; JSON paths never attach.
            emit({"ok": True, **value}, structured=False)
            code = backend.attach()
            if code:
                raise typer.Exit(code)
            result["state"] = "disconnected"
        return value

    execute(
        "diagnose" if doctor else "plan" if dry_run else "open" if open_client else "start",
        json_output,
        action,
    )


def setup(
    bundle: Annotated[
        Path | None, typer.Option(help="Operator-provided version-1 target bundle.")
    ] = None,
    project: Annotated[
        str | None, typer.Option(help="Default project; the default environment is always dev.")
    ] = None,
    no_input: Annotated[bool, typer.Option("--no-input")] = False,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Import non-secret approved targets and preserve existing private user settings."""

    def action():
        selected_bundle = bundle
        if selected_bundle is None:
            if no_input or json_output or not sys.stdin.isatty():
                raise StartupError(
                    "bundle_required",
                    "Setup needs a reviewed target bundle.",
                    "Run ctl setup --bundle <operator-provided-targets.json>.",
                    status=2,
                )
            selected_bundle = Path(typer.prompt("Operator-provided target bundle path"))
        settings = configure(selected_bundle, project)
        return {
            "result": {
                "state": "configured",
                "projects": sorted({t.project for t in settings.targets}),
                "default_project": settings.default_project,
                "default_environment": "dev",
                "next_step": "Run jarvis, or ctl login for a managed target.",
            }
        }

    execute("setup", json_output, action)


def login(
    environment: str = typer.Argument("dev"),
    project: str | None = None,
    token_file: Annotated[
        Path | None,
        typer.Option(help="Existing private Hub API token file; never pass a token value."),
    ] = None,
    no_input: Annotated[bool, typer.Option("--no-input")] = False,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Validate and privately store an existing approved Hub token for one target origin."""

    def action():
        _, target = selected(environment, project, False, True, no_input=True)
        if token_file is not None:
            if (
                any(p.is_symlink() for p in (token_file, *token_file.parents))
                or token_file.stat().st_size > 8192
            ):
                raise ValueError
            assert_private(token_file)
            token = token_file.read_text(encoding="utf-8").strip()
        elif no_input or json_output or not sys.stdin.isatty():
            raise StartupError(
                "token_required",
                "A private Hub token is required in headless mode.",
                "Use ctl login --token-file <private-file>.",
                status=2,
            )
        else:
            token = getpass.getpass("Approved Hub API token (hidden): ").strip()
        if not token or "\n" in token or "\r" in token or len(token) > 8192:
            raise StartupError(
                "invalid_token",
                "The supplied Hub token is invalid.",
                "Obtain a current scoped token through your approved Hub sign-in flow.",
            )
        temporary = home() / "credentials" / (".pending-" + uuid.uuid4().hex)
        try:
            atomic_write(temporary, token.encode())
            value = Remote(target, token_file=temporary).status()
            atomic_write(home() / "credentials" / target.credential_key, token.encode())
        finally:
            temporary.unlink(missing_ok=True)
        return {
            "context": context(target),
            "result": {"state": "authenticated", "actor": value["username"]},
        }

    execute("login", json_output, action)


def stop(
    environment: str = typer.Argument("dev"),
    project: str | None = None,
    local: bool = False,
    remote: bool = False,
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Stop only the selected owned workspace and retain its saved files."""

    def action():
        settings, target = selected(environment, project, local, remote)
        backend = Local(settings, target) if target.kind == "local" else Remote(target)
        return {"context": context(target), "result": backend.stop()}

    execute("stop", json_output, action)


launcher.command()(start)


def main() -> None:
    launcher(prog_name="jarvis")
