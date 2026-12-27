"""Edit approved shared notebooks; execute downloaded snapshots in private workspaces."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import typer

from ctl.workspace import request
from jobs.common.collaboration.models import notebook
from jobs.common.workspaces.models import WorkspaceError

app = typer.Typer(no_args_is_help=True, help=__doc__)


def endpoint(document):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", document):
        raise WorkspaceError("invalid collaboration document")
    return "collaboration/" + document


def send(document, body):
    typer.echo(json.dumps(request("POST", endpoint(document), body), sort_keys=True))


@app.command()
def status(document: str):
    typer.echo(json.dumps(request("GET", endpoint(document)), sort_keys=True))


@app.command()
def start(document: str):
    send(document, {"action": "start"})


@app.command()
def stop(document: str):
    send(document, {"action": "stop"})


@app.command()
def initialize(document: str, source: Path):
    if source.stat().st_size > 4_000_000:
        raise WorkspaceError("collaboration source exceeds its byte limit")
    send(document, {"action": "initialize", "notebook": json.loads(notebook(source.read_bytes()))})


@app.command()
def grant(document: str, username: str, mode: str):
    if mode not in {"view", "edit", "revoke"}:
        raise WorkspaceError("permission must be view, edit or revoke")
    send(document, {"action": "grant", "target": username, "mode": mode})


@app.command()
def snapshot(document: str):
    send(document, {"action": "snapshot"})


@app.command()
def download(document: str, snapshot: str, destination: Path):
    if not re.fullmatch(r"[0-9a-f]{32}", snapshot):
        raise WorkspaceError("invalid collaboration snapshot")
    value = request("GET", endpoint(document) + "?snapshot=" + snapshot)
    body = notebook(json.dumps(value["notebook"]).encode())
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(body)
    typer.echo(json.dumps({"state": "downloaded", "snapshot": snapshot}))


@app.command()
def restore(document: str, snapshot: str, epoch: int = typer.Option(..., min=1)):
    send(document, {"action": "restore", "snapshot": snapshot, "epoch": epoch})


@app.command()
def recover(document: str, epoch: int = typer.Option(..., min=1)):
    """Finish a blocked restore from its already selected retained snapshot."""
    send(document, {"action": "recover", "epoch": epoch})
