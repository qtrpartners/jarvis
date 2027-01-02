"""Discover the current Hub's projects and exact native references."""

from __future__ import annotations

import json
import os
import webbrowser
from urllib.parse import quote, urlencode

import typer
from pydantic import TypeAdapter

from ctl.workspace import request
from jobs.common.data_access.models import Name
from jobs.common.projects.dashboards import viewer_path
from jobs.common.projects.models import (
    DashboardHandoff,
    Digest,
    Kind,
    ObjectID,
    ObjectPage,
    ProjectError,
    ReportFormat,
    Search,
    Username,
    WorkspaceHandoff,
)
from jobs.common.projects.workspaces import notebook_path

app = typer.Typer(no_args_is_help=True, help=__doc__)


def path(project: str) -> str:
    TypeAdapter(Name).validate_python(project)
    return "projects/" + quote(project, safe="")


@app.command("list")
def list_projects():
    typer.echo(json.dumps(request("GET", "projects"), sort_keys=True))


@app.command("show")
def show(project: str):
    typer.echo(json.dumps(request("GET", path(project)), sort_keys=True))


@app.command("search")
def search(project: str, query: str, limit: int = 50, kind: Kind | None = None):
    selected = Search(q=query, limit=limit, kind=kind)
    endpoint = path(project) + "?" + urlencode(selected.model_dump(exclude_none=True))
    typer.echo(json.dumps(request("GET", endpoint), sort_keys=True))


@app.command("inspect")
def inspect_reference(project: str, kind: Kind, identifier: str, version: str):
    TypeAdapter(ObjectID).validate_python(identifier)
    TypeAdapter(Digest).validate_python(version)
    endpoint = path(project) + "/objects/" + kind + "/" + quote(identifier, safe="")
    endpoint += "?" + urlencode({"version": version})
    typer.echo(json.dumps(request("GET", endpoint), sort_keys=True))


@app.command("open")
def open_project(project: str, no_browser: bool = False):
    # Authorize with the same guarded origin/token transport before displaying
    # an internal credential-free URL. Opening a page never starts a workspace.
    request("GET", path(project))
    url = os.environ["RP_WORKSPACE_URL"].rstrip("/") + "/hub/" + path(project)
    if not no_browser:
        webbrowser.open(url)
    typer.echo(json.dumps({"url": url}, sort_keys=True))


@app.command("open-workspace")
def open_workspace(project: str, username: str, version: str, no_browser: bool = False):
    TypeAdapter(Username).validate_python(username)
    TypeAdapter(Digest).validate_python(version)
    endpoint = path(project) + "/workspaces/" + quote(username, safe="") + "/open?"
    value = WorkspaceHandoff.model_validate(
        request("GET", endpoint + urlencode({"version": version}))
    )
    if (
        value.project.id != project
        or value.object.kind != "workspace"
        or value.object.id != username
        or value.object.version != version
        or value.workspace.username != username
        or not value.workspace.can_open
        or value.project.environment == "prod"
        or value.url != notebook_path(username)
    ):
        raise ProjectError("Workspace handoff unavailable")
    # The browser rechecks the project/workspace binding independently before
    # handing off to the maintained notebook entrypoint.
    url = (
        os.environ["RP_WORKSPACE_URL"].rstrip("/")
        + "/hub/"
        + path(project)
        + "/workspaces/"
        + quote(username, safe="")
        + "/open?"
        + urlencode({"version": version})
    )
    if not no_browser:
        webbrowser.open(url)
    typer.echo(json.dumps({"url": url}, sort_keys=True))


@app.command("schema")
def schema():
    from jobs.common.projects.schema import contract

    typer.echo(json.dumps(contract(), sort_keys=True))


@app.command("open-dashboard")
def open_dashboard(project: str, release: str, version: str, no_browser: bool = False):
    TypeAdapter(ObjectID).validate_python(release)
    TypeAdapter(Digest).validate_python(version)
    endpoint = path(project) + "/dashboards/" + quote(release, safe="") + "/open?"
    result = DashboardHandoff.model_validate(
        request("GET", endpoint + urlencode({"version": version}))
    )
    if (
        result.project.id != project
        or result.object.kind != "dashboard"
        or result.object.id != release
        or result.object.version != version
        or result.dashboard.release != release
        or result.url != viewer_path(result.dashboard)
    ):
        raise ProjectError("Dashboard handoff unavailable")
    url = (
        os.environ["RP_WORKSPACE_URL"].rstrip("/")
        + "/hub/"
        + endpoint
        + urlencode({"version": version})
    )
    if not no_browser:
        webbrowser.open(url)
    typer.echo(json.dumps({"url": url}, sort_keys=True))


@app.command("open-report")
def open_report(
    project: str,
    identifier: str,
    version: str,
    format: ReportFormat = "html",
    no_browser: bool = False,
):
    TypeAdapter(ObjectID).validate_python(identifier)
    TypeAdapter(Digest).validate_python(version)
    endpoint = path(project) + "/objects/report/" + quote(identifier, safe="")
    request("GET", endpoint + "?" + urlencode({"version": version}))
    url = (
        os.environ["RP_WORKSPACE_URL"].rstrip("/")
        + "/hub/"
        + path(project)
        + "/reports/"
        + quote(identifier, safe="")
        + "/"
        + format
        + "?"
        + urlencode({"version": version})
    )
    if not no_browser:
        webbrowser.open(url)
    typer.echo(json.dumps({"url": url}, sort_keys=True))


@app.command("open-document")
def open_document(project: str, snapshot: str, version: str, no_browser: bool = False):
    TypeAdapter(ObjectID).validate_python(snapshot)
    TypeAdapter(Digest).validate_python(version)
    endpoint = path(project) + "/objects/document/" + quote(snapshot, safe="")
    value = ObjectPage.model_validate(
        request("GET", endpoint + "?" + urlencode({"version": version}))
    )
    if (
        value.project.id != project
        or value.object.kind != "document"
        or value.object.id != snapshot
        or value.object.version != version
        or value.document is None
        or value.document.snapshot != snapshot
    ):
        raise ProjectError("Document snapshot unavailable")
    url = (
        os.environ["RP_WORKSPACE_URL"].rstrip("/")
        + "/hub/"
        + path(project)
        + "/documents/"
        + quote(snapshot, safe="")
        + "/source?"
        + urlencode({"version": version})
    )
    if not no_browser:
        webbrowser.open(url)
    typer.echo(json.dumps({"url": url}, sort_keys=True))
