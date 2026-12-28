"""Prepare, independently review and operate immutable live dashboard releases."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Annotated

import typer

from ctl.workspace import request
from jobs.common.analysis import AnalysisPolicy
from jobs.common.dashboard.publication import DashboardStore, prepare_release
from jobs.common.workspaces.models import WorkspaceError

app = typer.Typer(no_args_is_help=True, help=__doc__)


def endpoint(identifier):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", identifier):
        raise WorkspaceError("invalid dashboard identifier")
    return "dashboards/" + identifier + "/releases"


def identifier(value):
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise WorkspaceError("a retained 32-character operation/review ID is required")
    return value


@app.command()
def prepare(
    project: Path,
    manifest: Annotated[str, typer.Option()],
    configuration: Annotated[Path, typer.Option()],
    retention: Annotated[str, typer.Option()],
):
    if configuration.is_symlink() or configuration.stat().st_size > 1_000_000:
        raise WorkspaceError("dashboard configuration is unsafe or too large")
    result = prepare_release(manifest, project, json.loads(configuration.read_bytes()), retention)
    typer.echo(json.dumps({"release": result, "state": "prepared"}))


@app.command()
def review(release: str, ttl: int = typer.Option(3600, min=1, max=3600)):
    """Use the independent reviewer's own native SQL identity and policy."""
    with DashboardStore(AnalysisPolicy.from_env(), dict(os.environ)) as store:
        result = store.review(identifier(release), ttl)
    typer.echo(json.dumps({"review": result, "release": release}))


@app.command()
def status(app_id: str):
    typer.echo(json.dumps(request("GET", endpoint(app_id)), sort_keys=True))


def change(action, app_id, review_id, expected_version, request_id):
    body = {
        "action": action,
        "expected_version": expected_version,
        "request": identifier(request_id),
    }
    if review_id is not None:
        body["review"] = identifier(review_id)
    typer.echo(json.dumps(request("POST", endpoint(app_id), body, timeout=150), sort_keys=True))


@app.command()
def publish(
    app_id: str,
    review: str,
    expected_version: int = typer.Option(..., min=0),
    request_id: str = typer.Option(...),
):
    """Keep the request ID; retry it or inspect status after a lost response."""
    change("publish", app_id, review, expected_version, request_id)


@app.command()
def rollback(
    app_id: str,
    review: str,
    expected_version: int = typer.Option(..., min=0),
    request_id: str = typer.Option(...),
):
    """Recheck a retained release under a current exact independent review."""
    change("rollback", app_id, review, expected_version, request_id)


@app.command()
def unpublish(
    app_id: str,
    expected_version: int = typer.Option(..., min=0),
    request_id: str = typer.Option(...),
):
    change("unpublish", app_id, None, expected_version, request_id)


@app.command()
def cancel(app_id: str, request_id: str):
    typer.echo(
        json.dumps(
            request(
                "POST", endpoint(app_id), {"action": "cancel", "request": identifier(request_id)}
            ),
            sort_keys=True,
        )
    )


def audience(app_id, hub, user, group, enabled):
    endpoint(app_id)
    if bool(user) == bool(group):
        raise WorkspaceError("select exactly one user or group")
    with DashboardStore(AnalysisPolicy.from_env(), dict(os.environ)) as store:
        store.grant(hub, app_id, "user" if user else "group", user or group, enabled=enabled)
    typer.echo(json.dumps({"state": "granted" if enabled else "revoked", "app": app_id}))


@app.command()
def grant(app_id: str, hub: str, user: str = "", group: str = ""):
    audience(app_id, hub, user, group, True)


@app.command()
def revoke(app_id: str, hub: str, user: str = "", group: str = ""):
    audience(app_id, hub, user, group, False)


@app.command("open")
def open_dashboard(app_id: str):
    endpoint(app_id)
    # Ask the current per-viewer authority before returning the stable route.
    value = request("GET", "dashboards/" + app_id)
    typer.echo(os.environ["RP_WORKSPACE_URL"].rstrip("/") + value["url"])
