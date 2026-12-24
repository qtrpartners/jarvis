"""Fixed single-user editor launch policy for the Linux notebook runtime."""

from __future__ import annotations

import os
import re
import stat
import sys
from pathlib import Path


def private_token(path: Path, workspace: Path) -> bytes:
    """Read a bounded private secret without exposing its value in diagnostics."""
    if not path.is_absolute() or path.resolve().is_relative_to(workspace.resolve()):
        raise ValueError("Marimo token must be an absolute private file outside the workspace")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
                raise ValueError("Marimo token file must be regular and owner-only")
            value = stream.read(513).rstrip(b"\r\n")
    except OSError:
        raise ValueError("Marimo token file is missing or unreadable") from None
    if not re.fullmatch(rb"[A-Za-z0-9_-]{32,256}", value):
        raise ValueError("Marimo token must contain 32–256 URL-safe characters")
    return value


def editor_command(workspace: Path, *, host: str = "0.0.0.0", port: int = 2718) -> list[str]:
    if not workspace.is_absolute() or not workspace.is_dir():
        raise ValueError("Marimo requires an existing absolute workspace directory")
    return [
        sys.executable,
        "-m",
        "marimo",
        "--quiet",
        "--log-level",
        "warn",
        "edit",
        str(workspace),
        "--host",
        host,
        "--port",
        str(port),
        "--headless",
        "--token",
        "--token-password-file",
        "-",
        "--skip-update-check",
        "--no-sandbox",
        "--watch",
        "--session-ttl",
        "300",
        "--config",
        "runtime.auto_instantiate=false",
        "--config",
        "runtime.on_cell_change=lazy",
        "--config",
        "runtime.watcher_on_save=lazy",
        "--config",
        "runtime.dotenv=[]",
    ]


def serve(workspace: Path, token_file: Path, *, host: str = "0.0.0.0", port: int = 2718) -> None:
    command = editor_command(workspace, host=host, port=port)
    token = private_token(token_file, workspace)
    # The pinned CLI accepts stdin. This avoids a path-reopen race and keeps the
    # secret out of argv, inherited environment and the printed startup URL.
    reader, writer = os.pipe()
    try:
        os.write(writer, token)
    finally:
        os.close(writer)
    os.dup2(reader, 0)
    os.close(reader)
    os.execv(sys.executable, command)


def main() -> None:
    try:
        if len(sys.argv) != 1:
            raise ValueError("Marimo role does not accept launch overrides")
        serve(
            Path("/data/notebooks"),
            Path(os.environ.get("RP_MARIMO_TOKEN_FILE", "/run/secrets/marimo-token")),
        )
    except ValueError as error:
        print(f"[entrypoint] marimo_configuration_invalid: {error}", file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
