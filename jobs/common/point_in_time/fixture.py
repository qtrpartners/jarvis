"""Owned synthetic temporal publications; never a live exchange/source approval."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobs.common.analysis import AnalysisPolicy, QueryAudit
from jobs.common.data_access.contracts import publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping
from jobs.common.point_in_time.clock import localize

DAY = date(2026, 11, 30)


def seed(directory: Path, project: str, actor: str) -> dict[str, str]:
    if os.environ.get("RP_ENV") == "prod":
        raise ValueError("temporal fixture is never a production source")
    directory = directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "market.sqlite"
    path.touch(mode=0o600, exist_ok=False)
    mappings, catalog = {}, {}
    kinds = {
        "string": "TEXT",
        "float64": "REAL",
        "int64": "INTEGER",
        "bool": "INTEGER",
        "date": "TEXT",
        "timestamp": "TEXT",
    }
    common = {
        "partition": {"dtype": "date"},
        "source_ts": {"dtype": "timestamp"},
        "ingested_at": {"dtype": "timestamp"},
        "snapshot_id": {"dtype": "string"},
    }
    schemas: dict[str, dict[str, dict]] = {
        "prices": common
        | {
            "instrument_id": {"dtype": "string"},
            "symbol": {"dtype": "string"},
            "observed_at": {"dtype": "timestamp"},
            "close": {"dtype": "float64", "unit": "USD"},
        },
        "universe": common
        | {
            "instrument_id": {"dtype": "string"},
            "symbol": {"dtype": "string"},
            "valid_from": {"dtype": "timestamp"},
            "valid_until": {"dtype": "timestamp", "nullable": True},
        },
        "sessions": common
        | {
            "session_date": {"dtype": "date"},
            "is_open": {"dtype": "bool"},
            "opens_at": {"dtype": "timestamp", "nullable": True},
            "closes_at": {"dtype": "timestamp", "nullable": True},
            "calendar_version": {"dtype": "string"},
        },
        "actions": {k: v for k, v in common.items() if k != "source_ts"}
        | {
            "action_id": {"dtype": "string"},
            "action_version": {"dtype": "int64"},
            "instrument_id": {"dtype": "string"},
            "kind": {"dtype": "string"},
            "announced_at": {"dtype": "timestamp"},
            "effective_at": {"dtype": "timestamp"},
            "split_ratio": {
                "dtype": "float64",
                "nullable": True,
                "unit": "new_shares_per_old_share",
            },
            "cash_amount": {
                "dtype": "float64",
                "nullable": True,
                "unit": "USD_per_share_at_effective_time",
            },
            "currency": {"dtype": "string", "nullable": True},
            "new_symbol": {"dtype": "string", "nullable": True},
        },
    }
    contracts = {}
    rows: list[dict]
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE publications ("
            + ",".join(f'"{name}" {kinds[kind]}' for name, kind in MANIFEST_TYPES.items())
            + ")"
        )
        for name, columns in schemas.items():
            order = (
                ["session_date"]
                if name == "sessions"
                else (
                    ["action_id"]
                    if name == "actions"
                    else ["instrument_id", "valid_from"]
                    if name == "universe"
                    else ["instrument_id"]
                )
            )
            contract = DataContract.model_validate(
                {
                    "contract_id": name,
                    "version": 1,
                    "kind": "raw",
                    "owner": "synthetic_owner",
                    "columns": columns,
                    "order_by": order,
                    "unique_keys": [order],
                    "partition_column": "partition",
                    "snapshot_column": "snapshot_id",
                    "source_timestamp": "announced_at" if name == "actions" else "source_ts",
                    "ingestion_timestamp": "ingested_at",
                    "manifest_dataset": "publications",
                    "max_rows": 1000,
                }
            )
            contracts[name] = contract
            db.execute(
                f'CREATE TABLE "{name}" ('
                + ",".join(f'"{key}" {kinds[value["dtype"]]}' for key, value in columns.items())
                + ")"
            )
            mapping = dataset_mapping(contract, "market", name)
            mapping["calendar"] = "XTEST"
            mappings[name] = mapping
            catalog[name] = {
                "description": "Owned synthetic temporal fixture",
                "owner": "synthetic_owner",
                "license": "synthetic_fixture_only",
                "quality": "validated",
                "calendar": "XTEST",
                "adjustments": "unadjusted" if name == "prices" else "not_applicable",
            }

        def insert(table, row):
            values = [x.isoformat() if isinstance(x, (date, datetime)) else x for x in row.values()]
            db.execute(
                f'INSERT INTO "{table}" ('
                + ",".join(f'"{k}"' for k in row)
                + ") VALUES ("
                + ",".join("?" for _ in row)
                + ")",
                values,
            )

        def publish(name, partition, snapshot, revision, published, raw, *, current=True):
            contract = contracts[name]
            rows = [{**r, "partition": partition, "snapshot_id": snapshot} for r in raw]
            rows.sort(key=lambda r: tuple(r[k] for k in contract.order_by))
            for row in rows:
                insert(name, {key: row[key] for key in contract.columns})
            insert(
                "publications",
                publication_for_rows(
                    contract,
                    name,
                    partition,
                    snapshot,
                    revision,
                    rows,
                    published,
                    is_current=current,
                ),
            )

        cal_source = datetime(2026, 11, 20, 10, tzinfo=UTC)
        calendar = []
        # Every date is explicitly classified. These are synthetic source declarations.
        for offset in range(7):
            day = date(2026, 11, 25) + timedelta(days=offset)
            opened = day in {date(2026, 11, 25), date(2026, 11, 27), DAY, date(2026, 12, 1)}
            close_hour = 13 if day == date(2026, 11, 27) else 16
            calendar.append(
                {
                    "session_date": day,
                    "is_open": opened,
                    "opens_at": localize(
                        datetime.combine(day, datetime.min.time()).replace(hour=9, minute=30),
                        "America/New_York",
                    )
                    if opened
                    else None,
                    "closes_at": localize(
                        datetime.combine(day, datetime.min.time()).replace(hour=close_hour),
                        "America/New_York",
                    )
                    if opened
                    else None,
                    "calendar_version": "fixture_v1",
                    "source_ts": cal_source,
                    "ingested_at": cal_source + timedelta(minutes=1),
                }
            )
        publish(
            "sessions",
            date(2026, 11, 1),
            "calendar_v1",
            "calendar_revision_1",
            cal_source + timedelta(hours=1),
            calendar,
        )

        for partition, snapshot, published, current in [
            (date(2026, 11, 25), "members_wed", datetime(2026, 11, 25, 21, 30, tzinfo=UTC), True),
            (
                date(2026, 11, 27),
                "members_original",
                datetime(2026, 11, 27, 18, 30, tzinfo=UTC),
                False,
            ),
            (date(2026, 11, 27), "members_current", datetime(2026, 12, 1, 15, tzinfo=UTC), True),
        ]:
            rows = [
                {
                    "instrument_id": key,
                    "symbol": symbol,
                    "valid_from": datetime(2026, 1, 1, tzinfo=UTC)
                    if key != "PERM_C"
                    else datetime(2026, 12, 1, 14, 30, tzinfo=UTC),
                    "valid_until": datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
                    if key == "PERM_B"
                    else None,
                    "source_ts": published - timedelta(minutes=2),
                    "ingested_at": published - timedelta(minutes=1),
                }
                for key, symbol in [("PERM_A", "ALPHA"), ("PERM_B", "DELIST"), ("PERM_C", "IPO")]
                if current is False or snapshot == "members_wed" or key != "PERM_B"
            ]
            publish("universe", partition, snapshot, snapshot, published, rows, current=current)

        for partition, snapshot, revision, published, prices, current in [
            (
                date(2026, 11, 27),
                "history_v1",
                "history_original",
                datetime(2026, 11, 27, 17, 10, tzinfo=UTC),
                [200.0, 40.0],
                True,
            ),
            (
                DAY,
                "prices_v1",
                "prices_original",
                datetime(2026, 11, 30, 20, 50, tzinfo=UTC),
                [100.0, 40.0],
                False,
            ),
            (
                DAY,
                "prices_v2",
                "prices_correction",
                datetime(2026, 12, 1, 12, tzinfo=UTC),
                [102.0, 42.0],
                True,
            ),
        ]:
            observed = datetime.combine(partition, datetime.min.time(), UTC).replace(
                hour=17 if partition.day == 27 else 20, minute=0 if partition.day == 27 else 45
            )
            rows = [
                {
                    "instrument_id": key,
                    "symbol": "RENAMED" if key == "PERM_A" and partition == DAY else symbol,
                    "observed_at": observed,
                    "close": price,
                    "source_ts": observed,
                    "ingested_at": published - timedelta(minutes=1),
                }
                for (key, symbol), price in zip(
                    [("PERM_A", "ALPHA"), ("PERM_B", "DELIST")], prices, strict=True
                )
            ]
            publish("prices", partition, snapshot, revision, published, rows, current=current)

        announced = datetime(2026, 11, 27, 17, tzinfo=UTC)
        raw_actions = []
        for key, identity, kind, effective, ratio, cash, currency, symbol in [
            (
                "a_split",
                "PERM_A",
                "split",
                datetime(2026, 11, 30, 14, 30, tzinfo=UTC),
                2.0,
                None,
                None,
                None,
            ),
            (
                "a_symbol",
                "PERM_A",
                "symbol_change",
                datetime(2026, 11, 30, 15, tzinfo=UTC),
                None,
                None,
                None,
                "RENAMED",
            ),
            (
                "b_dividend",
                "PERM_B",
                "cash_dividend",
                datetime(2026, 11, 30, 16, tzinfo=UTC),
                None,
                2.0,
                "USD",
                None,
            ),
            (
                "b_delisting",
                "PERM_B",
                "cash_delisting",
                datetime(2026, 12, 1, 14, 30, tzinfo=UTC),
                None,
                30.0,
                "USD",
                None,
            ),
        ]:
            raw_actions.append(
                {
                    "action_id": key,
                    "action_version": 1,
                    "instrument_id": identity,
                    "kind": kind,
                    "announced_at": announced,
                    "ingested_at": announced + timedelta(minutes=1),
                    "effective_at": effective,
                    "split_ratio": ratio,
                    "cash_amount": cash,
                    "currency": currency,
                    "new_symbol": symbol,
                }
            )
        publish(
            "actions",
            DAY,
            "actions_v1",
            "actions_original",
            announced + timedelta(minutes=30),
            raw_actions,
        )

    mappings["publications"] = manifest_mapping("market", "publications")
    policy = AnalysisPolicy.model_validate(
        {
            "policy_id": "temporal_fixture_v1",
            "environment": "dev",
            "principal": actor,
            "project": project,
            "data": {
                "sources": {"market": {"plugin": "sqlite", "path": str(path)}},
                "datasets": mappings,
            },
            "grants": {name: {"max_rows": 1000, "timeout_seconds": 10} for name in schemas},
            "catalog": catalog,
            "audit": {"plugin": "sqlite", "path": str(directory / "audit.sqlite")},
            "temporal_policy": {
                "decision_calendar": "XTEST",
                "calendars": {
                    "XTEST": {
                        "owner": "synthetic_owner",
                        "version": "fixture_v1",
                        "timezone": "America/New_York",
                        "dataset": "sessions",
                        "partition": "2026-11-01",
                        "role": "session_calendar",
                    }
                },
                "datasets": {
                    "prices": {
                        "owner": "synthetic_owner",
                        "kind": "observation",
                        "calendar": "XTEST",
                        "instrument_identity": "permanent_id",
                        "observation_column": "observed_at",
                        "price_columns": ["close"],
                    },
                    "universe": {
                        "owner": "synthetic_owner",
                        "kind": "universe",
                        "calendar": "XTEST",
                        "instrument_identity": "permanent_id",
                        "valid_from_column": "valid_from",
                        "valid_until_column": "valid_until",
                    },
                    "actions": {
                        "owner": "synthetic_owner",
                        "kind": "corporate_actions",
                        "calendar": "XTEST",
                        "instrument_identity": "permanent_id",
                        "action_id_column": "action_id",
                        "action_version_column": "action_version",
                        "action_kind_column": "kind",
                        "announced_column": "announced_at",
                        "effective_column": "effective_at",
                        "split_ratio_column": "split_ratio",
                        "cash_amount_column": "cash_amount",
                        "currency_column": "currency",
                        "new_symbol_column": "new_symbol",
                        "cash_currency": "USD",
                        "cash_terms": "per_share_at_effective_time",
                        "split_terms": "new_shares_per_old_share",
                    },
                },
            },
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
                "state": {"plugin": "sqlite", "path": str(directory / "admission.sqlite")},
                "initialize": True,
            }
        ),
    }


def configure_project(project: Path) -> None:
    """Commit a source-only fixture study using the normal approved project template."""
    import subprocess

    text = (
        (project / "research.toml")
        .read_text()
        .replace(
            'universe_role = "universe"',
            'universe_role = "universe"\ncorporate_actions_role = "actions"',
            1,
        )
    )
    text = text.replace("day_offset = -1", "session_offset = -1").replace(
        "day_offset = 0", "session_offset = 0"
    )
    # Insert additional inputs before the parameters table so TOML ownership is unambiguous.
    additions = """[[inputs]]
role = "history_universe"
dataset = "universe"
session_offset = -2
[[inputs]]
role = "history"
dataset = "prices"
session_offset = -1
universe_role = "history_universe"
[[inputs]]
role = "actions"
dataset = "actions"
session_offset = 0
"""
    text = text.replace("[parameters.defaults]", additions + "[parameters.defaults]")
    (project / "research.toml").write_text(text)
    name = text.split('name = "', 1)[1].split('"', 1)[0]
    path = project / "src" / ("rp_" + name) / "study.py"
    path.write_text("""def run(context):
    raw = context.table("prices").column("close").to_pylist()
    adjusted = context.split_adjusted("history", "close").column("close_split_adjusted").to_pylist()
    return {"mean_close": sum(raw) / len(raw),
            "historical_members": float(context.table("universe").num_rows),
            "split_adjusted_history_a": adjusted[0]}
""")
    import jupytext
    import nbformat

    notebook_path = project / "notebooks/jupyter/study.ipynb"
    notebook = nbformat.read(notebook_path, as_version=4)
    for cell in notebook.cells:
        cell.source = cell.source.replace("date(2026,12,20)", "date(2026,11,30)")
    nbformat.write(notebook, notebook_path)
    jupytext.write(notebook, notebook_path.with_suffix(".py"), fmt="py:percent")
    marimo = project / "notebooks/marimo/study.py"
    marimo.write_text(
        marimo.read_text()
        .replace("date(2026, 12, 20)", "date(2026, 11, 30)")
        .replace('metrics["mean_close"] == 11.5', 'metrics["mean_close"] == 70.0')
        .replace('metrics["instrument_count"]', 'metrics["historical_members"]')
    )
    test = project / "tests/test_study.py"
    test.write_text(
        test.read_text()
        .replace("jobs.common.research.fixture", "jobs.common.point_in_time.fixture")
        .replace("date(2026,12,20)", "date(2026,11,30)")
        .replace('result["mean_close"] == 11.5', 'result["mean_close"] == 70.0')
        .replace('result["instrument_count"]', 'result["historical_members"]')
    )
    subprocess.run(["git", "-C", str(project), "add", "."], check=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(project),
            "-c",
            "user.name=Jarvis Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-m",
            "Configure owned temporal fixture study",
        ],
        check=True,
        capture_output=True,
    )
