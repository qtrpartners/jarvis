"""Exact-execution lifecycle for explicitly enabled Container Apps Jobs."""

from __future__ import annotations

import typer

from ctl.azure_jobs import connected, service
from ctl.commands._util import load_env

app = typer.Typer(
    no_args_is_help=True, help="Operate reviewed Azure Container Apps Job executions."
)


def target(class_name: str, kind: str):
    config = load_env()
    if service(config) != "container-apps-jobs":
        raise typer.BadParameter("Container Apps Jobs is not enabled in selected configuration")
    if kind not in {"batch", "research", "probe"}:
        raise typer.BadParameter("kind must be batch, research or probe")
    return connected(config, class_name, kind=kind)


@app.command()
def status(
    execution: str,
    resource: str = typer.Option(..., "--resource-class"),
    kind: str = typer.Option("batch"),
) -> None:
    with target(resource, kind) as jobs:
        typer.echo(jobs.status(execution))


@app.command()
def logs(
    execution: str,
    resource: str = typer.Option(..., "--resource-class"),
    kind: str = typer.Option("batch"),
) -> None:
    with target(resource, kind) as jobs:
        typer.echo(jobs.logs(execution))


@app.command()
def cancel(
    execution: str,
    resource: str = typer.Option(..., "--resource-class"),
    kind: str = typer.Option("batch"),
) -> None:
    with target(resource, kind) as jobs:
        typer.echo(jobs.cancel(execution))
