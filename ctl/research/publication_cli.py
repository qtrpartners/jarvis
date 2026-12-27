"""Immutable reviewed reports and owner-governed retention operations."""

from __future__ import annotations

import json
import os
from pathlib import Path

import typer

from jobs.common.analysis import AnalysisPolicy
from jobs.common.research.publication_models import ReportSpec
from jobs.common.research.publication_store import PublicationStore

reports = typer.Typer(
    no_args_is_help=True, help="Review, publish, download and reproduce immutable reports."
)
retention = typer.Typer(
    no_args_is_help=True, help="Inspect retention, legal holds and verified-recovery expiry."
)


def environment():
    from ctl.research.cli import config

    return dict(os.environ) | config()


@reports.command("prepare")
def prepare(manifest: str, project: Path, spec: Path, policy: str = typer.Option(...)) -> None:
    from jobs.common.research.reports import prepare_report

    raw = spec.read_bytes()
    if len(raw) > 500_000:
        raise ValueError("report configuration exceeds its byte ceiling")
    identifier = prepare_report(
        manifest, project, ReportSpec.model_validate_json(raw), policy, environment()
    )
    typer.echo(json.dumps({"draft_id": identifier}))


@reports.command("review")
def review(draft: str, policy: str = typer.Option(...), ttl_seconds: int = 3600) -> None:
    from jobs.common.research.reports import review_report

    typer.echo(json.dumps(review_report(draft, policy, ttl_seconds=ttl_seconds, env=environment())))


@reports.command("publish")
def publish(review: str) -> None:
    from jobs.common.research.reports import publish_report

    typer.echo(json.dumps({"report_id": publish_report(review, environment())}))


@reports.command("revoke-review")
def revoke_review(review: str) -> None:
    values = environment()
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        authority.revoke_review(review)
    typer.echo("report review revoked")


@reports.command("download")
def download(report: str, destination: Path) -> None:
    from jobs.common.research.reports import download_report

    typer.echo(json.dumps(download_report(report, destination, environment()), sort_keys=True))


@reports.command("reproduce")
def reproduce(
    report: str, destination: Path, recompute: bool = True, recomputed_manifest: str | None = None
) -> None:
    from jobs.common.research.reports import reproduce_report

    typer.echo(
        json.dumps(
            reproduce_report(
                report,
                destination,
                recompute=recompute,
                recomputed_manifest=recomputed_manifest,
                env=environment(),
            )
        )
    )


@retention.command("inspect")
def inspect(record: str) -> None:
    values = environment()
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        item = authority.get(record)
        safe = {
            key: value
            for key, value in item.items()
            if key not in {"payload", "value", "metadata", "inputs"}
        }
        typer.echo(json.dumps(safe, default=str, sort_keys=True))


@retention.command("hold")
def hold(record: str, ticket: str, release: bool = False) -> None:
    values = environment()
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        authority.hold(record, ticket, release=release)
    typer.echo("hold released" if release else "hold placed")


@retention.command("expire")
def expire(record: str, apply: bool = False) -> None:
    values = environment()
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        typer.echo(
            json.dumps({"record_id": record, "state": authority.purge(record, dry_run=not apply)})
        )


@retention.command("sweep")
def sweep(limit: int = typer.Option(100, min=1, max=1000), apply: bool = False) -> None:
    values = environment()
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        rows = authority.connection.execute(
            "SELECT id FROM public.publication_record WHERE payload IS NOT NULL "
            "AND expires_at<=clock_timestamp() ORDER BY expires_at,id LIMIT %s",
            (limit,),
        ).fetchall()
        authority.connection.commit()
        results = [
            {"record_id": row[0], "state": authority.purge(row[0], dry_run=not apply)}
            for row in rows
        ]
    typer.echo(json.dumps({"dry_run": not apply, "records": results}))
