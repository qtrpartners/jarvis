"""Isolated synthetic database fixture for generated project CI, never production."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobs.common.analysis import AnalysisPolicy, QueryAudit
from jobs.common.data_access.contracts import publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping


def seed(directory: Path, project: str, actor: str) -> dict[str, str]:
    import os

    if os.environ.get("RP_ENV") == "prod":
        raise ValueError("synthetic fixture is development-only")
    directory = directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "market" / "source.sqlite"
    path.parent.mkdir(mode=0o700)
    path.touch(mode=0o600, exist_ok=False)
    day = date(2026, 12, 20)
    datasets, documentation = {}, {}
    base = {
        "symbol": {"dtype": "string"},
        "dt": {"dtype": "date"},
        "source_ts": {"dtype": "timestamp"},
        "ingested_at": {"dtype": "timestamp"},
        "snapshot_id": {"dtype": "string"},
    }
    types = {"string": "TEXT", "date": "TEXT", "timestamp": "TEXT", "float64": "REAL"}
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE publications ("
            + ",".join(
                f'"{name}" {"INTEGER" if kind in {"int64", "bool"} else "TEXT"}'
                for name, kind in MANIFEST_TYPES.items()
            )
            + ")"
        )

        def insert(table, row):
            values = [
                value.isoformat() if isinstance(value, (date, datetime)) else value
                for value in row.values()
            ]
            connection.execute(
                f'INSERT INTO "{table}" ('
                + ",".join(f'"{name}"' for name in row)
                + ") VALUES ("
                + ",".join("?" for _ in row)
                + ")",
                values,
            )

        for name in ("prices", "universe"):
            columns = dict(base)
            if name == "prices":
                columns["close"] = {"dtype": "float64", "unit": "USD"}
            contract = DataContract.model_validate(
                {
                    "contract_id": name,
                    "version": 1,
                    "kind": "raw",
                    "owner": "synthetic_owner",
                    "columns": columns,
                    "order_by": ["dt", "symbol"],
                    "unique_keys": [["dt", "symbol"]],
                    "partition_column": "dt",
                    "snapshot_column": "snapshot_id",
                    "source_timestamp": "source_ts",
                    "ingestion_timestamp": "ingested_at",
                    "manifest_dataset": "publications",
                    "max_rows": 10000,
                }
            )
            connection.execute(
                f'CREATE TABLE "{name}" ('
                + ",".join(
                    f'"{key}" {types[field.dtype]}' for key, field in contract.columns.items()
                )
                + ")"
            )
            partition = day if name == "prices" else day - timedelta(days=1)

            def clock(minute, partition=partition):
                return datetime(
                    partition.year, partition.month, partition.day, 23, minute, tzinfo=UTC
                )

            rows = [
                {
                    "symbol": symbol,
                    "dt": partition,
                    "source_ts": clock(0),
                    "ingested_at": clock(5),
                    "snapshot_id": "synthetic_v1",
                    **({"close": 11.0 + index} if name == "prices" else {}),
                }
                for index, symbol in enumerate(("AAA", "BBB"))
            ]
            for row in rows:
                insert(name, row)
            insert(
                "publications",
                publication_for_rows(
                    contract, name, partition, "synthetic_v1", "synthetic_v1", rows, clock(30)
                ),
            )
            mapping = dataset_mapping(contract, "market", name)
            mapping["calendar"] = "UTC_calendar"
            datasets[name] = mapping
            documentation[name] = {
                "description": "Synthetic CI fixture",
                "owner": contract.owner,
                "license": "synthetic_fixture_only",
                "quality": "validated",
                "calendar": "UTC_calendar",
                "adjustments": "unadjusted" if name == "prices" else "not_applicable",
            }
    datasets["publications"] = manifest_mapping("market", "publications")
    policy = AnalysisPolicy.model_validate(
        {
            "policy_id": "research_fixture_v1",
            "environment": "dev",
            "principal": actor,
            "project": project,
            "data": {
                "sources": {"market": {"plugin": "sqlite", "path": str(path)}},
                "datasets": datasets,
            },
            "grants": {
                name: {"max_rows": 10000, "timeout_seconds": 10} for name in ("prices", "universe")
            },
            "catalog": documentation,
            "audit": {"plugin": "sqlite", "path": str(directory / "audit" / "events.sqlite")},
        }
    )
    audit = QueryAudit(policy.audit, {"RP_ENV": "dev"})
    audit.initialize()
    audit.close()
    return {
        "RP_ENV": "dev",
        "RP_CLOUD": "local",
        "RP_ANALYSIS_CONFIG": policy.model_dump_json(),
        "RP_LOCAL_ROOT": str(directory / "outputs"),
        "RP_RESOURCE_CONFIG": json.dumps(
            {
                "state": {
                    "plugin": "sqlite",
                    "path": str(directory / "admission" / "state.sqlite"),
                },
                "initialize": True,
            }
        ),
    }
