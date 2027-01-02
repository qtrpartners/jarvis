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
from jobs.common.projects.models import Digest, Kind, ObjectID, ReportFormat, Search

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
def search(project: str, query: str, limit: int = 50):
    selected = Search(q=query, limit=limit)
    endpoint = path(project) + "?" + urlencode(selected.model_dump())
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


@app.command("schema")
def schema():
    from jobs.common.projects.schema import contract

    typer.echo(json.dumps(contract(), sort_keys=True))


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
