"""Operate only the authenticated user's managed notebook workspace."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import httpx
import typer

from jobs.common.private_files import assert_private
from jobs.common.workspaces.models import WorkspaceError

app = typer.Typer(no_args_is_help=True, help=__doc__)


class WorkspaceRequestError(WorkspaceError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def private_trace(event: str, info: dict) -> None:
    """Keep HTTP header/cookie values out of transport debug event formatting."""
    # httpcore uses start-event kwargs to perform the request; never change them.
    # Completion/failure dictionaries are diagnostic-only and may contain cookies.
    if event.endswith((".complete", ".failed")):
        info.clear()


def credentials(origin: str | None = None, filename: str | None = None) -> tuple[str, str]:
    """Read one explicit origin-bound private credential without changing process context."""
    url = (origin if origin is not None else os.environ.get("RP_WORKSPACE_URL", "")).rstrip("/")
    parsed = urlparse(url)
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path
    ):
        raise WorkspaceError("workspace URL must be a credential-free Hub origin")
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    ):
        raise WorkspaceError("workspace URL requires HTTPS, or an explicit local loopback fixture")
    filename = filename if filename is not None else os.environ.get("RP_WORKSPACE_TOKEN_FILE", "")
    if not filename:
        raise WorkspaceRequestError("login_required", "private RP_WORKSPACE_TOKEN_FILE is required")
    token_path = Path(filename)
    if (
        any(p.is_symlink() for p in (token_path, *token_path.parents))
        or not token_path.is_file()
        or token_path.stat().st_size > 8192
    ):
        raise WorkspaceRequestError("login_required", "unsafe token file")
    try:
        assert_private(token_path)
    except ValueError:
        raise WorkspaceError("unsafe private token permissions") from None
    token = token_path.read_text().strip()
    if not token or "\n" in token or "\r" in token:
        raise WorkspaceError("invalid private user token")
    return url, token


def request(
    method: str,
    path: str,
    body: dict | None = None,
    *,
    timeout: float = 45,
    origin: str | None = None,
    token_file: str | None = None,
):
    if not 0 < timeout <= 150:
        raise WorkspaceError("workspace request timeout exceeds its bound")
    url, token = credentials(origin, token_file)
    try:
        response = httpx.request(
            method,
            url + "/hub/api/" + path,
            headers={"Authorization": "token " + token},
            json=body,
            timeout=timeout,
            follow_redirects=False,
            # New explicit startup targets do not inherit ambient proxy context;
            # preserve the legacy environment-configured client's proxy behavior.
            trust_env=origin is None,
        )
        if response.status_code not in {200, 201, 202, 204}:
            code = {
                401: "login_expired",
                403: "permission_denied",
                409: "workspace_busy",
                429: "capacity_unavailable",
            }.get(response.status_code, "request_denied")
            raise WorkspaceRequestError(code, "workspace request denied or unresolved")
        return response.json() if response.content else {"state": "accepted"}
    except (httpx.HTTPError, ValueError):
        raise WorkspaceRequestError(
            "endpoint_unavailable", "workspace endpoint unavailable"
        ) from None


@app.command("status")
def status():
    typer.echo(json.dumps(request("GET", "workspaces"), sort_keys=True))


@app.command("doctor")
def doctor():
    value = request("GET", "workspaces")
    typer.echo(json.dumps({"state": "authorized", "workspace": value}, sort_keys=True))


@app.command("start")
def start():
    from urllib.parse import quote

    user = request("GET", "workspaces")["username"]
    typer.echo(json.dumps(request("POST", "users/" + quote(user, safe="") + "/server", {})))


@app.command("open")
def open_workspace():
    from urllib.parse import quote

    user = request("GET", "workspaces")["username"]
    # Ask the Hub to select its authorized per-user subdomain, never print bearer material.
    typer.echo(
        os.environ["RP_WORKSPACE_URL"].rstrip("/") + "/hub/user/" + quote(user, safe="") + "/lab"
    )


@app.command("stop")
def stop():
    typer.echo(json.dumps(request("POST", "workspaces", {"action": "stop"})))


@app.command("checkpoint")
def checkpoint():
    typer.echo(json.dumps(request("POST", "workspaces", {"action": "checkpoint"})))


@app.command("recover")
def recover():
    typer.echo(json.dumps(request("POST", "workspaces", {"action": "recover"})))


@app.command("revoke")
def revoke(username: str):
    typer.echo(json.dumps(request("POST", "workspaces", {"action": "revoke", "target": username})))


@app.command("share-read")
def share_read(share: str, destination: Path):
    from urllib.parse import quote

    from jobs.common.private_files import secure_file

    if destination.exists():
        raise WorkspaceError("share download requires a new private file")
    assert_private(destination.parent)
    result = request("GET", "workspaces/shares/" + quote(share, safe=""))
    with destination.open("x") as target:
        secure_file(destination)
        json.dump(result, target, sort_keys=True)
    typer.echo(json.dumps({"state": "downloaded"}))


@app.command("share-write")
def share_write(
    share: str, checkpoint: str, expected_version: int, file: Annotated[list[str], typer.Option()]
):
    from urllib.parse import quote

    typer.echo(
        json.dumps(
            request(
                "POST",
                "workspaces/shares/" + quote(share, safe=""),
                {"checkpoint": checkpoint, "expected_version": expected_version, "files": file},
            )
        )
    )
