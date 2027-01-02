"""Discover the current Hub's projects and exact native references."""

from __future__ import annotations

import json
import webbrowser
from contextvars import ContextVar
from urllib.parse import quote, urlencode

import typer
from pydantic import TypeAdapter

from ctl.agents import app as agent_commands
from ctl.project_context import Selection, search_hubs
from ctl.records import app as record_commands
from ctl.startup.context import StartupError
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

app.add_typer(record_commands, name="records")
app.add_typer(agent_commands, name="agents")
CONTEXT: ContextVar[Selection | None] = ContextVar("jarvis_project_context", default=None)


@app.callback()
def configure(
    ctx: typer.Context,
    installed: bool = False,
    environment: str | None = typer.Option(None, "--environment", "--env"),
    project: str | None = typer.Option(None, "--project"),
):
    """Use an installed remote target, or the existing explicit legacy origin."""
    token = CONTEXT.set(Selection(installed=installed, environment=environment, project=project))
    ctx.call_on_close(lambda: CONTEXT.reset(token))


def selection():
    return CONTEXT.get() or Selection()


def context_error(error):
    typer.echo(
        json.dumps(
            {
                "schema_version": 1,
                "error": {"code": error.code, "message": error.message, "repair": error.repair},
            }
        ),
        err=True,
    )
    raise typer.Exit(error.status)


def request(method, endpoint):
    try:
        return selection().request(method, endpoint)
    except StartupError as error:
        context_error(error)


def origin():
    return selection().origin()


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
    url = origin() + "/hub/" + path(project)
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
        origin()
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
    url = origin() + "/hub/" + endpoint + urlencode({"version": version})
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
        origin()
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
        origin()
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


@app.command("search-hubs")
def discover_hubs(project: str, query: str, limit: int = 50, kind: Kind | None = None):
    path(project)
    selected = selection()
    try:
        if selected.project and selected.project != project:
            raise StartupError(
                "context_mismatch",
                "The command project differs from the selected context.",
                "Use the same project in the command and --project selection.",
            )
        result = search_hubs(project, Search(q=query, limit=limit, kind=kind), selected.environment)
    except StartupError as error:
        context_error(error)
    typer.echo(json.dumps(result, sort_keys=True))
    if not result["complete"]:
        raise typer.Exit(1)
