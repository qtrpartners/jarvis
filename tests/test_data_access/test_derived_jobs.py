"""Point-in-time database selection, restatement, archives and exact replay."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from jobs import build_pnl, run_var
from jobs.common import storage
from jobs.common.data_access.contracts import ContractError, publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping
from jobs.common.derived import DerivedPolicy
from jobs.common.harness import main

DAY = date(2026, 12, 20)
GOLDEN = json.loads(Path("tests/fixtures/derived/golden.json").read_text())


@pytest.fixture(params=["sqlite", "postgresql"])
def derived_database(request, tmp_path, monkeypatch):
    postgres = request.param == "postgresql"
    if postgres:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("real PostgreSQL requires JARVIS_TEST_POSTGRES_PORT")
        import psycopg

        connection = psycopg.connect(
            host="127.0.0.1",
            port=int(port),
            dbname="jarvis_test",
            user="postgres",
            password="jarvis-test-only",
        )
        profile = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": int(port),
            "database": "jarvis_test",
            "user": "postgres",
            "sslmode": "disable",
            "credential_env": "JARVIS_TEST_DB_AUTH",
        }
    else:
        profile = {"plugin": "sqlite", "path": str(tmp_path / "derived.sqlite")}
        connection = sqlite3.connect(profile["path"])
        connection.execute("PRAGMA journal_mode=WAL")

    def execute(sql, values=()):
        return connection.execute(sql.replace("?", "%s") if postgres else sql, values)

    types = {
        "string": "TEXT",
        "int64": "BIGINT",
        "float64": "DOUBLE PRECISION",
        "bool": "BOOLEAN" if postgres else "INTEGER",
        "date": "DATE" if postgres else "TEXT",
        "timestamp": "TIMESTAMPTZ" if postgres else "TEXT",
    }
    contracts = {}
    tables = {
        "ohlcv_hourly": "derived_bars",
        "positions": "derived_positions",
        "daily_pnl": "derived_history",
    }
    for name, table in tables.items():
        version = 1 if name == "ohlcv_hourly" else 2
        contract = DataContract.model_validate_json(
            Path(f"config/data-contracts/{name}.v{version}.json").read_text()
        )
        contracts[name] = contract
        execute(f'DROP TABLE IF EXISTS "{table}"')
        execute(
            f'CREATE TABLE "{table}" ('
            + ",".join(f'"{col}" {types[field.dtype]}' for col, field in contract.columns.items())
            + ")"
        )
    execute("DROP TABLE IF EXISTS derived_publications")
    execute(
        "CREATE TABLE derived_publications ("
        + ",".join(f'"{name}" {types[kind]}' for name, kind in MANIFEST_TYPES.items())
        + ")"
    )

    def insert(table, row):
        values = tuple(
            value.isoformat() if isinstance(value, (date, datetime)) else value
            for value in row.values()
        )
        execute(
            f'INSERT INTO "{table}" ('
            + ",".join(f'"{key}"' for key in row)
            + ") VALUES ("
            + ",".join("?" for _ in row)
            + ")",
            values,
        )

    def publish(name, day, snapshot, rows, published):
        from jobs.common.data_access.models import Dataset
        from jobs.common.data_access.values import normalize

        mapping = Dataset.model_validate(dataset_mapping(contracts[name], "source", tables[name]))
        rows = [
            {key: normalize(value, mapping.columns[key]) for key, value in row.items()}
            for row in rows
        ]
        execute(
            "UPDATE derived_publications SET is_current=? WHERE dataset=? AND partition=?",
            (False, name, day.isoformat()),
        )
        for row in rows:
            insert(tables[name], row)
        manifest = publication_for_rows(
            contracts[name],
            name,
            day,
            snapshot,
            "fixture_" + snapshot,
            sorted(rows, key=lambda row: tuple(row[key] for key in contracts[name].order_by)),
            published,
        )
        insert("derived_publications", manifest)
        connection.commit()

    positions = [
        row
        | {
            "dt": DAY - timedelta(days=1),
            "source_ts": datetime(2026, 12, 19, 12, tzinfo=UTC),
            "ingested_at": datetime(2026, 12, 19, 22, tzinfo=UTC),
            "snapshot_id": "positions1",
        }
        for row in GOLDEN["pnl"]["positions"]
    ]
    publish(
        "positions",
        DAY - timedelta(days=1),
        "positions1",
        positions,
        datetime(2026, 12, 19, 23, tzinfo=UTC),
    )

    def bars(snapshot, corrected=False):
        rows = []
        for symbol, price in GOLDEN["pnl"]["marks"].items():
            if corrected and symbol == "LONG":
                price += 1
            rows.append(
                {
                    "symbol": symbol,
                    "ts": datetime(2026, 12, 20, 23, tzinfo=UTC),
                    "open": float(price),
                    "high": float(price + 1),
                    "low": float(price - 1),
                    "close": float(price),
                    "volume": 100,
                    "ingested_at": datetime(2026, 12, 21, 0, tzinfo=UTC)
                    if corrected
                    else datetime(2026, 12, 20, 23, 5, tzinfo=UTC),
                    "snapshot_id": snapshot,
                }
            )
        return rows

    publish("ohlcv_hourly", DAY, "bars1", bars("bars1"), datetime(2026, 12, 20, 23, 10, tzinfo=UTC))
    for index, loss in enumerate([0, 10, 20, 100]):
        day = DAY - timedelta(days=3 - index)
        row = {
            "symbol": "BOOK",
            "dt": day,
            "pnl": float(-loss),
            "source_ts": datetime.combine(day, datetime.min.time(), tzinfo=UTC)
            + timedelta(hours=23),
            "ingested_at": datetime.combine(day, datetime.min.time(), tzinfo=UTC)
            + timedelta(hours=23, minutes=5),
            "snapshot_id": "pnl" + str(index),
        }
        publish(
            "daily_pnl",
            day,
            "pnl" + str(index),
            [row],
            datetime.combine(day, datetime.min.time(), tzinfo=UTC)
            + timedelta(hours=23, minutes=30),
        )
    datasets = {
        name: dataset_mapping(contract, "source", tables[name])
        for name, contract in contracts.items()
    }
    datasets["publications"] = manifest_mapping("source", "derived_publications")
    monkeypatch.setenv(
        "RP_DATA_ACCESS_CONFIG", json.dumps({"sources": {"source": profile}, "datasets": datasets})
    )
    monkeypatch.setenv("JARVIS_TEST_DB_AUTH", '{"password":"jarvis-test-only"}')
    monkeypatch.setenv(
        "RP_DATA_QUARANTINE_CONFIG",
        json.dumps(
            {
                "state": {"plugin": "sqlite", "path": str(tmp_path / "quarantine.sqlite")},
                "initialize": True,
            }
        ),
    )
    monkeypatch.setenv(
        "RP_DERIVED_POLICY",
        DerivedPolicy(min_observations=2, confidence_levels=("0.5", "0.625")).model_dump_json(),
    )
    monkeypatch.setenv("RP_VAR_LOOKBACK_DAYS", "4")
    for key in (
        "RP_DERIVED_MODE",
        "RP_DERIVED_INPUT_PLAN",
        "RP_DERIVED_INPUT_PLAN_URI",
        "RP_DERIVED_KNOWN_AT",
    ):
        monkeypatch.delenv(key, raising=False)
    yield publish, bars, execute, connection
    connection.close()


def test_pnl_as_known_restatement_and_old_snapshot_replay(derived_database, monkeypatch):
    publish, bars, _, _ = derived_database
    prefix = storage.derived_prefix("daily_pnl", DAY)
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat()]) == 0
    original = storage.read_json(prefix + "/_SUCCESS")
    assert original["total_pnl"] == 111
    old_archive = original["archive_prefix"]
    original_bytes = storage.artifact_manifest(old_archive)
    publish(
        "ohlcv_hourly", DAY, "bars2", bars("bars2", True), datetime(2026, 12, 21, 0, 1, tzinfo=UTC)
    )
    # A fresh as-known rerun still selects bars1, even though bars2 is current.
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat(), "--force"]) == 0
    assert storage.read_json(prefix + "/_SUCCESS")["total_pnl"] == 111
    monkeypatch.setenv("RP_DERIVED_MODE", "restatement")
    monkeypatch.setenv("RP_DERIVED_KNOWN_AT", "2026-12-21T00:30:00+00:00")
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat(), "--force"]) == 0
    restated = storage.read_json(prefix + "/_SUCCESS")
    assert restated["total_pnl"] == 113 and restated["archive_prefix"] != old_archive
    assert (
        storage.is_complete(old_archive)
        and storage.artifact_manifest(old_archive) == original_bytes
    )
    monkeypatch.delenv("RP_DERIVED_MODE")
    monkeypatch.delenv("RP_DERIVED_KNOWN_AT")
    monkeypatch.setenv("RP_DERIVED_INPUT_PLAN_URI", old_archive + "/input-plan.json")
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat(), "--force"]) == 0
    assert storage.artifact_manifest(prefix) == original_bytes
    assert (
        storage.read_json(prefix + "/_SUCCESS")["input_plan_digest"]
        == original["input_plan_digest"]
    )


def test_risk_golden_and_replay(derived_database, monkeypatch):
    prefix = storage.derived_prefix("var", DAY)
    assert main("run_var", run_var.run, ["--date", DAY.isoformat()]) == 0
    marker = storage.read_json(prefix + "/_SUCCESS")
    table = storage.read_parquet(prefix + "/part-000.parquet")
    assert table["var"].tolist() == [10.0, 20.0]
    assert table["expected_shortfall"].tolist() == pytest.approx([60.0, 220 / 3])
    old = storage.artifact_manifest(prefix)
    monkeypatch.setenv("RP_DERIVED_INPUT_PLAN_URI", marker["archive_prefix"] + "/input-plan.json")
    assert main("run_var", run_var.run, ["--date", DAY.isoformat(), "--force"]) == 0
    assert storage.artifact_manifest(prefix) == old


def test_positions_unavailable_before_open_cannot_publish(derived_database):
    _, _, execute, connection = derived_database
    execute(
        "UPDATE derived_publications SET published_at=? WHERE dataset='positions'",
        ("2026-12-20T01:00:00+00:00",),
    )
    connection.commit()
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat()]) == 1
    assert not storage.is_complete(storage.derived_prefix("daily_pnl", DAY))


def test_currency_mismatch_and_tampered_plan_fail_closed(derived_database, monkeypatch):
    prefix = storage.derived_prefix("daily_pnl", DAY)
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat()]) == 0
    original = storage.read_json(prefix + "/_SUCCESS")
    plan = storage.read_json(original["archive_prefix"] + "/input-plan.json")
    plan["inputs"][0]["checksum"] = "0" * 64
    monkeypatch.setenv("RP_DERIVED_INPUT_PLAN", json.dumps(plan))
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat(), "--force"]) == 1
    assert not storage.is_complete(prefix) and storage.is_complete(original["archive_prefix"])
    monkeypatch.delenv("RP_DERIVED_INPUT_PLAN")
    monkeypatch.setenv("RP_DERIVED_POLICY", DerivedPolicy(currency="EUR").model_dump_json())
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat()]) == 1


def test_incomplete_replay_provenance_and_ambiguous_cutoff_fail(derived_database):
    from jobs.common.data_access import ConfigurationError, DataClient
    from jobs.common.derived import read_replay_plan

    publish, bars, _, _ = derived_database
    prefix = storage.derived_prefix("daily_pnl", DAY)
    assert main("build_pnl", build_pnl.run, ["--date", DAY.isoformat()]) == 0
    plan = storage.read_json(prefix + "/input-plan.json")
    for field in ("schema_version", "algorithm_version", "lookback_days"):
        incomplete = {key: value for key, value in plan.items() if key != field}
        with pytest.raises(ConfigurationError):
            read_replay_plan({"RP_DERIVED_INPUT_PLAN": json.dumps(incomplete)})
    plan["unexpected_credentials"] = "must-not-be-transported"
    with pytest.raises(ConfigurationError):
        read_replay_plan({"RP_DERIVED_INPUT_PLAN": json.dumps(plan)})
    # Two retained versions at the same knowledge time cannot be ordered safely.
    publish(
        "ohlcv_hourly",
        DAY,
        "bars2",
        bars("bars2"),
        datetime(2026, 12, 20, 23, 10, tzinfo=UTC),
    )
    with pytest.raises(ContractError, match="ambiguous_publication_time"):
        DataClient.from_env().read_partition(
            "ohlcv_hourly", DAY, as_of=datetime(2026, 12, 20, 23, 59, tzinfo=UTC)
        )
