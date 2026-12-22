"""Real database inputs reach example jobs and non-secret deployment settings."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
import typer

from ctl.commands._util import deployment_env
from jobs.common import storage
from jobs.common.config import get_settings
from jobs.common.data_access import ConfigurationError, DataClient
from jobs.common.harness import JobContext
from jobs.common.runtime_secrets import resolved_environment


def test_examples_use_database_inputs_without_vendor_or_file_fallback(tmp_path, monkeypatch):
    path = tmp_path / "market.sqlite"
    database = sqlite3.connect(path)
    database.executescript("""
        CREATE TABLE bars (symbol TEXT, ts TEXT, open REAL, high REAL, low REAL,
                           close REAL, volume INTEGER);
        INSERT INTO bars VALUES ('AAA','2026-12-20T23:00:00Z',10,12,9,11,100);
        CREATE TABLE positions (symbol TEXT, dt TEXT, quantity REAL, prev_mark REAL,
                                multiplier REAL);
        INSERT INTO positions VALUES ('AAA','2026-12-19',2,10,1);
        CREATE TABLE pnl (symbol TEXT, dt TEXT, pnl REAL);
    """)
    start = date(2026, 12, 20) - timedelta(days=65)
    database.executemany(
        "INSERT INTO pnl VALUES (?,?,?)",
        [("AAA", (start + timedelta(days=i)).isoformat(), float(i - 30)) for i in range(66)],
    )
    from datetime import UTC, datetime

    from jobs.common.data_access.contracts import publication_for_rows
    from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
    from jobs.common.data_access.templates import dataset_mapping, manifest_mapping

    for table in ("bars", "positions", "pnl"):
        for column in ("source_ts", "ingested_at", "snapshot_id"):
            database.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
        database.execute(
            f"UPDATE {table} SET ingested_at=?, snapshot_id=?",
            ("2026-12-20T23:05:00+00:00", "fixture_snap"),
        )
    database.execute(
        "UPDATE positions SET source_ts='2026-12-19T12:00:00+00:00', "
        "ingested_at='2026-12-19T22:00:00+00:00'"
    )
    database.execute("UPDATE pnl SET source_ts=dt || 'T12:00:00+00:00'")
    types = {"int64": "INTEGER", "bool": "INTEGER"}
    database.execute(
        "CREATE TABLE dataset_publications ("
        + ",".join(f'"{name}" {types.get(kind, "TEXT")}' for name, kind in MANIFEST_TYPES.items())
        + ")"
    )
    datasets = {"publications": manifest_mapping("local")}
    for name, table in (("ohlcv_hourly", "bars"), ("positions", "positions"), ("daily_pnl", "pnl")):
        contract = DataContract.model_validate_json(
            Path(
                f"config/data-contracts/{name}.v{1 if name == 'ohlcv_hourly' else 2}.json"
            ).read_text()
        )
        datasets[name] = dataset_mapping(contract, "local", table)
        from jobs.common.data_access.models import Dataset
        from jobs.common.data_access.values import normalize

        mapping = Dataset.model_validate(datasets[name])
        raw_rows = database.execute(
            "SELECT " + ",".join(f'"{col}"' for col in contract.columns) + f" FROM {table}"
        ).fetchall()
        grouped = {}
        for raw in raw_rows:
            row = {
                column: normalize(value, mapping.columns[column])
                for column, value in zip(contract.columns, raw, strict=True)
            }
            part = row[contract.partition_column]
            part = part.date() if isinstance(part, datetime) else part
            grouped.setdefault(part, []).append(row)
        # Closed/empty calendar days are explicitly published, never inferred.
        days = (
            [date(2026, 12, 20) - timedelta(days=i) for i in range(500)]
            if name == "daily_pnl"
            else list(grouped)
        )
        for day in days:
            rows = sorted(
                grouped.get(day, []), key=lambda row: tuple(row[key] for key in contract.order_by)
            )
            publication = publication_for_rows(
                contract,
                name,
                day,
                "fixture_snap",
                "fixture_v1",
                rows,
                datetime(2026, 12, 19, 23, tzinfo=UTC)
                if name == "positions"
                else datetime(2026, 12, 20, 23, 30, tzinfo=UTC),
            )
            values = tuple(
                value.isoformat() if isinstance(value, (date, datetime)) else value
                for value in publication.values()
            )
            database.execute(
                "INSERT INTO dataset_publications VALUES (" + ",".join("?" for _ in values) + ")",
                values,
            )
    database.commit()
    database.close()
    document = {"sources": {"local": {"plugin": "sqlite", "path": str(path)}}, "datasets": datasets}
    monkeypatch.setenv("RP_DATA_ACCESS_CONFIG", json.dumps(document))

    def forbidden(*args, **kwargs):
        pytest.fail("market-data input bypassed the configured database")

    monkeypatch.setattr("httpx.Client.request", forbidden)
    monkeypatch.setattr(storage, "read_parquet", forbidden)
    from jobs import build_pnl, pull_ohlcv, run_var

    ctx = JobContext("example", date(2026, 12, 20), "test", False, get_settings())
    bars = pull_ohlcv.run(ctx)
    pnl = build_pnl.run(ctx)
    var = run_var.run(ctx)
    assert bars.rows == pnl.rows == 1
    assert pnl.metadata["total_pnl"] == 2
    assert var.rows == 2
    assert storage.size_bytes(var.output_prefix) > 64
    assert "data_access" in bars.metadata


def test_deployment_and_renderer_reject_inline_credentials(tmp_path):
    document = {
        "sources": {"local": {"plugin": "sqlite", "path": str(tmp_path / "x")}},
        "datasets": {},
    }
    raw = json.dumps(document)
    assert deployment_env({"RP_DATA_ACCESS_CONFIG": raw})["RP_DATA_ACCESS_CONFIG"] == raw
    document["sources"]["local"]["password"] = "must-not-ship"
    with pytest.raises(typer.Exit):
        deployment_env({"RP_DATA_ACCESS_CONFIG": json.dumps(document)})
    from ctl.configuration import ConfigurationError as RendererError
    from ctl.configuration import _string_value

    with pytest.raises(RendererError, match="non-secret"):
        _string_value("RP_DATA_ACCESS_CONFIG", json.dumps(document), Path("test.toml"))


def test_database_jobs_skip_legacy_vendor_secret_resolution(monkeypatch):
    document = {"sources": {}, "datasets": {}}
    env = {"RP_ENV": "prod", "RP_DATA_ACCESS_CONFIG": json.dumps(document)}

    def forbidden(*args):
        pytest.fail("database-only job fetched an unrelated vendor credential")

    assert resolved_environment("job", env, fetcher=forbidden) == env
    with pytest.raises(ConfigurationError):
        DataClient.from_env({"RP_DATA_ACCESS_CONFIG": '{"password":"do-not-print"}'})
