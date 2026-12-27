"""Bounded collection of explicitly deleted, unheld runs after thirty days."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

if __package__:
    from .runtime import database_uri, secrets, settings
else:
    from runtime import database_uri, secrets, settings

RETENTION_DAYS = 30
MAX_RUNS = 100


def eligible(connection, cutoff: int) -> list[str]:
    from sqlalchemy import text

    rows = (
        connection.execute(
            text("""
        SELECT runs.run_uuid FROM runs
        WHERE runs.lifecycle_stage = 'deleted' AND runs.deleted_time <= :cutoff
        AND NOT EXISTS (SELECT 1 FROM tags WHERE tags.run_uuid = runs.run_uuid
                        AND tags.key = 'jarvis.retention_hold' AND tags.value = 'true')
        AND NOT EXISTS (SELECT 1 FROM model_versions WHERE model_versions.run_id = runs.run_uuid)
        ORDER BY runs.run_uuid LIMIT 101
    """),
            {"cutoff": cutoff},
        )
        .scalars()
        .all()
    )
    if len(rows) > MAX_RUNS:
        raise ValueError("retention candidate bound exceeded; reconcile explicitly")
    return list(rows)


def collect(config: dict, *, apply: bool = False) -> dict:
    if config["mode"] != "primary":
        raise ValueError("retention never runs against a recovery copy")
    from sqlalchemy import create_engine

    values = secrets(config)
    uri = database_uri(config, values, "mlflow")
    engine = create_engine(uri, connect_args={"connect_timeout": 10})
    try:
        with engine.connect() as connection:
            runs = eligible(connection, int((time.time() - RETENTION_DAYS * 86400) * 1000))
        if apply and runs:
            import click
            from mlflow.cli import gc

            os.environ.update(
                {
                    "MLFLOW_TRACKING_URI": "http://127.0.0.1:5000",
                    "MLFLOW_TRACKING_USERNAME": "jarvis-stage-admin",
                    "MLFLOW_TRACKING_PASSWORD": values["admin_password"],
                    "MLFLOW_DISABLE_TELEMETRY": "true",
                    "MLFLOW_DISABLE_AGENT_HINT": "true",
                }
            )
            with click.Context(gc) as context:
                context.invoke(
                    gc,
                    older_than="30d",
                    backend_store_uri=uri,
                    artifacts_destination="gs://" + config["artifact_bucket"] + "/artifacts",
                    run_ids=",".join(runs),
                )
        return {
            "eligible_runs": len(runs),
            "applied": apply,
            "retention_days": RETENTION_DAYS,
            "active_runs_eligible": False,
            "held_or_model_referenced_runs_eligible": False,
        }
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    config = settings(
        Path(os.environ.get("RP_TRACKING_CONFIG", "/etc/jarvis-tracking/config.json"))
    )
    print(json.dumps(collect(config, apply=args.apply), sort_keys=True))


if __name__ == "__main__":
    main()
