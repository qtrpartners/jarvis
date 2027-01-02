"""Independent corruption and publication tests against real database boundaries."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import suppress
from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from jobs.common.data_access import AccessConfig, DataClient, Filter, Query, QueryError
from jobs.common.data_access.contracts import (
    ContractError,
    publication_for_rows,
    validation_session,
)
from jobs.common.data_access.models import MANIFEST_NULLABLE, MANIFEST_TYPES, DataContract

DAY = date(2026, 12, 20)
SOURCE = datetime(2026, 12, 20, 10, tzinfo=UTC)
INGESTION = datetime(2026, 12, 20, 11, tzinfo=UTC)
PUBLISHED = datetime(2026, 12, 20, 12, tzinfo=UTC)


def contract_document(kind="raw"):
    fields = {
        name: {"dtype": dtype}
        for name, dtype in {
            "id": "int64",
            "entity": "string",
            "ts": "timestamp",
            "low": "float64",
            "price": "float64",
            "high": "float64",
            "ingested_at": "timestamp",
            "snapshot_id": "string",
        }.items()
    }
    fields["price"].update({"minimum": 0, "maximum": 1000, "unit": "USD"})
    return {
        "schema_version": 1,
        "contract_id": "prices",
        "version": 1,
        "kind": kind,
        "owner": "source_data",
        "columns": fields,
        "order_by": ["id"],
        "unique_keys": [["entity"]],
        "partition_column": "ts",
        "snapshot_column": "snapshot_id",
        "source_timestamp": "ts",
        "ingestion_timestamp": "ingested_at",
        "manifest_dataset": "publications",
        "max_rows": 100,
        "comparisons": [
            {"left": "low", "op": "le", "right": "price"},
            {"left": "price", "op": "le", "right": "high"},
        ],
    }


def rows_for(snapshot="snap1"):
    return [
        {
            "id": index,
            "entity": name,
            "ts": SOURCE,
            "low": 1.0,
            "price": float(index * 10),
            "high": 30.0,
            "ingested_at": INGESTION,
            "snapshot_id": snapshot,
        }
        for index, name in ((1, "AAA"), (2, "BBB"))
    ]


@pytest.fixture(params=["sqlite", "postgresql"])
def contracted(request, tmp_path):
    postgres = request.param == "postgresql"
    if postgres:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("set JARVIS_TEST_POSTGRES_PORT for real PostgreSQL contracts")
        import psycopg

        profile = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": int(port),
            "database": "jarvis_test",
            "user": "postgres",
            "sslmode": "disable",
            "credential_env": "JARVIS_TEST_DB_AUTH",
        }
        database = psycopg.connect(
            host="127.0.0.1",
            port=int(port),
            dbname="jarvis_test",
            user="postgres",
            password="jarvis-test-only",
        )
    else:
        profile = {"plugin": "sqlite", "path": str(tmp_path / "source.sqlite")}
        database = sqlite3.connect(profile["path"])
        database.execute("PRAGMA journal_mode=WAL")

    def execute(sql, values=()):
        return database.execute(sql.replace("?", "%s") if postgres else sql, values)

    contract = DataContract.model_validate(contract_document())
    columns = {
        name: {
            "physical": name,
            "dtype": value.dtype,
            "unit": value.unit,
            "nullable": value.nullable,
        }
        for name, value in contract.columns.items()
    }
    manifests = {
        name: {"physical": name, "dtype": kind, "nullable": name in MANIFEST_NULLABLE}
        for name, kind in MANIFEST_TYPES.items()
    }

    def sql_type(dtype):
        return {
            "string": "TEXT",
            "int64": "BIGINT",
            "float64": "DOUBLE PRECISION",
            "bool": "BOOLEAN" if postgres else "INTEGER",
            "date": "DATE" if postgres else "TEXT",
            "timestamp": "TIMESTAMPTZ" if postgres else "TEXT",
        }[dtype]

    for table, types in (("contract_prices", columns), ("contract_publications", manifests)):
        execute(f'DROP TABLE IF EXISTS "{table}"')
        execute(
            f'CREATE TABLE "{table}" ('
            + ",".join(f'"{name}" {sql_type(field["dtype"])}' for name, field in types.items())
            + ")"
        )

    def insert(table, row):
        values = tuple(
            value.isoformat() if isinstance(value, (date, datetime)) else value
            for value in row.values()
        )
        execute(
            f'INSERT INTO "{table}" ('
            + ",".join(f'"{name}"' for name in row)
            + ") VALUES ("
            + ",".join("?" for _ in row)
            + ")",
            values,
        )

    rows = rows_for()
    for row in rows:
        insert("contract_prices", row)
    publication = publication_for_rows(
        contract, "prices", DAY, "snap1", "source_v1", rows, PUBLISHED
    )
    insert("contract_publications", publication)
    database.commit()
    config = AccessConfig.model_validate(
        {
            "sources": {"market": profile},
            "datasets": {
                "prices": {
                    "source": "market",
                    "table": "contract_prices",
                    "revision": "v1",
                    "kind": "raw",
                    "contract": contract.model_dump(),
                    "columns": columns,
                    "order_by": ["id"],
                },
                "publications": {
                    "source": "market",
                    "table": "contract_publications",
                    "revision": "v1",
                    "kind": "operational",
                    "columns": manifests,
                    "order_by": ["partition", "snapshot_id"],
                },
            },
        }
    )
    env = {
        "RP_ENV": "dev",
        "JARVIS_TEST_DB_AUTH": '{"password":"jarvis-test-only"}',
        "RP_DATA_QUARANTINE_CONFIG": json.dumps(
            {
                "state": {"plugin": "sqlite", "path": str(tmp_path / "quarantine.sqlite")},
                "initialize": True,
            }
        ),
    }
    client = DataClient(config, env=env)
    yield client, execute, database, insert, publication, tmp_path
    database.close()


def test_complete_partition_projection_checksum_and_lineage(contracted):
    client, _, _, _, publication, tmp_path = contracted
    with validation_session() as reads:
        table, evidence = client.read_partition("prices", DAY, columns=("entity", "price"))
    assert table.to_pylist() == [{"entity": "AAA", "price": 10.0}, {"entity": "BBB", "price": 20.0}]
    assert evidence["contract_validation"]["verified"] is True
    assert evidence["contract_validation"]["checksum"] == publication["checksum"]
    assert evidence["contract_validation"]["publication"]["source_revision"] == "source_v1"
    assert evidence["snapshot_id"] == "snap1" and evidence["replayable_snapshot"] is True
    assert reads[0]["contract_validation"]["verified"] is True
    assert not (tmp_path / "quarantine.sqlite").exists()
    assert {"snapshot", "partition_validation"} <= client.capabilities("prices")


def test_window_reports_total_and_actual_partition_query_timings(contracted):
    client, *_ = contracted
    table, evidence = client.read_window("prices", DAY, date(2026, 12, 21))
    assert table.num_rows == 2 and evidence["completed"]
    assert 0 < evidence["query_elapsed_seconds"] <= evidence["total_elapsed_seconds"]
    assert evidence["phase_elapsed_seconds"]["query"] > 0
    assert evidence["phase_elapsed_seconds"]["fetch"] > 0
    assert 0 < evidence["cleanup_elapsed_seconds"] < evidence["cleanup_reserve_seconds"]


@pytest.mark.parametrize(
    ("sql", "code"),
    [
        ("UPDATE contract_prices SET price=NULL WHERE id=1", "schema_mismatch"),
        ("UPDATE contract_prices SET price=-1 WHERE id=1", "value_range"),
        ("UPDATE contract_prices SET high=5 WHERE id=1", "column_comparison"),
        ("UPDATE contract_prices SET entity='AAA' WHERE id=2", "duplicate_key"),
        ("DELETE FROM contract_prices WHERE id=1", "partition_incomplete"),
        ("UPDATE contract_prices SET price=11 WHERE id=1", "checksum_mismatch"),
        (
            "UPDATE contract_prices SET ingested_at='2026-12-19T10:00:00+00:00' WHERE id=1",
            "source_ingestion_timestamp_order",
        ),
        ("UPDATE contract_publications SET status='pending'", "invalid_publication_manifest"),
        ("DELETE FROM contract_publications", "missing_or_ambiguous_publication"),
    ],
)
def test_invalid_input_quarantines_entire_scope_before_return(contracted, sql, code):
    client, execute, database, _, _, tmp_path = contracted
    execute(sql)
    database.commit()
    with pytest.raises(ContractError) as error:
        client.read_partition("prices", DAY)
    assert error.value.code == code and error.value.quarantined
    with sqlite3.connect(tmp_path / "quarantine.sqlite") as quarantine:
        reason, body = quarantine.execute("SELECT reason,payload FROM feed_quarantine").fetchone()
    assert reason == code
    assert json.loads(body)["status"] == "rejected"
    assert "jarvis-test-only" not in body


def test_filtered_scan_is_not_completeness_evidence(contracted):
    client = contracted[0]
    table, evidence = client.read(Query(dataset="prices", filters=(Filter(column="id", value=1),)))
    assert table.num_rows == 1
    assert evidence["contract_validation"]["verified"] is False
    with pytest.raises(QueryError, match="cannot filter"):
        client.read(Query(dataset="prices", partition=DAY, filters=(Filter(column="id", value=1),)))


def test_retained_snapshot_is_readable_after_current_publication_changes(contracted):
    client, execute, database, insert, publication, _ = contracted
    execute("UPDATE contract_publications SET is_current=?", (False,))
    rows = rows_for("snap2")
    rows[0]["price"] = 12.0
    for row in rows:
        insert("contract_prices", row)
    contract = client.describe("prices").contract
    insert(
        "contract_publications",
        publication_for_rows(contract, "prices", DAY, "snap2", "source_v2", rows, PUBLISHED),
    )
    database.commit()
    current, _ = client.read_partition("prices", DAY)
    original, evidence = client.read_partition("prices", DAY, snapshot="snap1")
    assert current["price"].to_pylist() == [12.0, 20.0]
    assert original["price"].to_pylist() == [10.0, 20.0]
    assert evidence["contract_validation"]["checksum"] == publication["checksum"]


def test_quarantine_outage_is_fail_closed(contracted):
    client, execute, database, _, _, _ = contracted
    client._env.pop("RP_DATA_QUARANTINE_CONFIG")
    execute("DELETE FROM contract_prices")
    database.commit()
    with pytest.raises(ContractError, match="quarantine_unavailable"):
        client.read_partition("prices", DAY)


def test_contract_mapping_mismatch_is_rejected(contracted):
    config = contracted[0].config.model_dump()
    config["datasets"]["prices"]["contract"]["columns"]["price"]["unit"] = "EUR"
    with pytest.raises(ValidationError):
        AccessConfig.model_validate(config)


def test_window_requires_an_explicit_publication_for_every_partition(contracted):
    client = contracted[0]
    with pytest.raises(ContractError, match="missing_or_ambiguous"):
        client.read_window("prices", date(2026, 12, 19), date(2026, 12, 21))


def test_manifest_and_contents_share_the_same_read_snapshot(contracted, monkeypatch):
    client, execute, database, _, _, _ = contracted
    original = client._publication

    def concurrent_publication(*args):
        manifest = original(*args)
        execute("UPDATE contract_prices SET price=11 WHERE id=1")
        database.commit()
        return manifest

    monkeypatch.setattr(client, "_publication", concurrent_publication)
    table, evidence = client.read_partition("prices", DAY)
    assert table["price"].to_pylist() == [10.0, 20.0]
    assert evidence["contract_validation"]["verified"] is True


def test_job_publication_requires_verified_inputs_and_hashes_artifacts(contracted):
    from jobs.common import storage
    from jobs.common.harness import JobResult, main, skip_if_complete

    client = contracted[0]
    prefix = storage.derived_prefix("contract_artifact", DAY)

    def run(ctx):
        if skip_if_complete(ctx, prefix):
            return JobResult(prefix, 0, {"skipped": True})
        table, _ = client.read_partition("prices", DAY)
        storage.write_parquet(table.to_pandas(), prefix)
        return JobResult(prefix, table.num_rows)

    assert main("contract_artifact", run, ["--date", DAY.isoformat()]) == 0
    marker = storage.read_json(prefix + "/_SUCCESS")
    assert marker["inputs"][0]["contract_validation"]["verified"] is True
    assert marker["artifacts"] == storage.artifact_manifest(prefix)
    assert main("contract_artifact", run, ["--date", DAY.isoformat()]) == 0
    storage.write_json(prefix + "/unexpected.json", {"tampered": True})
    assert main("contract_artifact", run, ["--date", DAY.isoformat()]) == 1
    assert not storage.is_complete(prefix)


@pytest.mark.parametrize("read_mode", ["filtered", "early_exit", "caught_invalid"])
def test_job_cannot_publish_provisional_or_caught_invalid_data(contracted, read_mode):
    from jobs.common import storage
    from jobs.common.harness import JobResult, main, skip_if_complete

    client, execute, database, _, _, _ = contracted
    prefix = storage.derived_prefix("blocked", DAY)
    if read_mode == "caught_invalid":
        execute("UPDATE contract_prices SET price=NULL WHERE id=1")
        database.commit()

    def run(ctx):
        skip_if_complete(ctx, prefix)
        if read_mode == "filtered":
            client.read(Query(dataset="prices", filters=(Filter(column="id", value=1),)))
        elif read_mode == "early_exit":
            with client.scan(Query(dataset="prices", partition=DAY, batch_size=1)) as stream:
                next(iter(stream))
        else:
            with suppress(ContractError):
                client.read_partition("prices", DAY)
        storage.write_json(prefix + "/output.json", {"payload": "x" * 100})
        return JobResult(prefix, 1, {"inputs": [{"verified": True}]})

    assert main("blocked", run, ["--date", DAY.isoformat()]) == 1
    assert not storage.is_complete(prefix)


def test_derived_contracts_and_declared_empty_partitions(contracted):
    client, execute, database, _, _, _ = contracted
    document = client.config.model_dump()
    dataset = document["datasets"]["prices"]
    dataset["kind"] = dataset["contract"]["kind"] = "derived"
    execute("DELETE FROM contract_prices")
    execute("DELETE FROM contract_publications")
    database.commit()
    derived = DataClient(AccessConfig.model_validate(document), env=client._env)
    contract = derived.describe("prices").contract
    publication = publication_for_rows(
        contract, "prices", DAY, "empty1", "source_v1", [], PUBLISHED
    )
    columns = list(publication)
    values = tuple(
        value.isoformat() if isinstance(value, (date, datetime)) else value
        for value in publication.values()
    )
    execute(
        "INSERT INTO contract_publications ("
        + ",".join(columns)
        + ") VALUES ("
        + ",".join("?" for _ in values)
        + ")",
        values,
    )
    database.commit()
    table, evidence = derived.read_partition("prices", DAY)
    assert table.num_rows == 0 and evidence["contract_validation"]["verified"] is True


@pytest.mark.parametrize(
    ("sql", "code"),
    [
        (
            "UPDATE contract_publications SET contract_hash='" + "0" * 64 + "'",
            "publication_identity_or_time_mismatch",
        ),
        (
            "UPDATE contract_publications SET source_min='2026-12-19T10:00:00+00:00'",
            "timestamp_bounds_mismatch",
        ),
        (
            "UPDATE contract_prices SET ingested_at='2100-01-01T00:00:00+00:00' WHERE id=1",
            "source_ingestion_timestamp_order",
        ),
    ],
)
def test_contract_identity_and_timestamp_bounds_are_verified(contracted, sql, code):
    client, execute, database, _, _, _ = contracted
    execute(sql)
    database.commit()
    with pytest.raises(ContractError) as error:
        client.read_partition("prices", DAY)
    assert error.value.code == code


def test_duplicate_current_publications_fail_before_return(contracted):
    client, _, database, insert, publication, _ = contracted
    insert("contract_publications", publication)
    database.commit()
    with pytest.raises(ContractError, match="missing_or_ambiguous"):
        client.read_partition("prices", DAY)


def test_caught_connection_failure_cannot_publish_a_partial_window(contracted, monkeypatch):
    from jobs.common import storage
    from jobs.common.data_access import ConnectionError
    from jobs.common.harness import JobResult, main, skip_if_complete

    client = contracted[0]
    connect = client._connect
    attempts = 0

    def flaky(*args):
        nonlocal attempts
        attempts += 1
        if attempts > 1:
            raise ConnectionError("unavailable")
        return connect(*args)

    monkeypatch.setattr(client, "_connect", flaky)
    prefix = storage.derived_prefix("partial_window", DAY)

    def run(ctx):
        skip_if_complete(ctx, prefix)
        with suppress(ConnectionError):
            client.read_window("prices", DAY, date(2026, 12, 22))
        storage.write_json(prefix + "/output.json", {"payload": "x" * 100})
        return JobResult(prefix, 1)

    assert main("partial_window", run, ["--date", DAY.isoformat()]) == 1
    assert not storage.is_complete(prefix)


def test_numeric_bounds_preserve_int64_precision():
    from jobs.common.data_access.contracts import ContractValidator

    contract = contract_document()
    contract["columns"]["id"]["minimum"] = 2**53 + 1
    model = DataContract.model_validate(contract)
    assert model.columns["id"].minimum == 2**53 + 1
    validator = ContractValidator(model, Query(dataset="prices"), PUBLISHED)
    row = rows_for()[0]
    row["id"] = 2**53
    with pytest.raises(ContractError, match="value_range"):
        validator.observe(row)


def test_demo_database_has_a_verified_publication(tmp_path):
    from pathlib import Path

    from jobs.common.data_access.demo import create

    contract = DataContract.model_validate_json(
        Path("config/data-contracts/ohlcv_hourly.v1.json").read_text()
    )
    database = tmp_path / "demo.sqlite"
    document = create(database, contract, DAY, connection_path=str(database))
    client = DataClient(AccessConfig.model_validate(document), env={"RP_ENV": "dev"})
    table, metadata = client.read_partition("ohlcv_hourly", DAY)
    assert table.num_rows == 1
    assert metadata["contract_validation"]["verified"] is True
    selected, partial = client.read(
        Query(
            dataset="ohlcv_hourly",
            symbols=("AAA",),
            start=datetime(2026, 12, 20, tzinfo=UTC),
            end=datetime(2026, 12, 21, tzinfo=UTC),
        )
    )
    assert selected.num_rows == 1 and partial["contract_validation"]["verified"] is False
    with pytest.raises(FileExistsError):
        create(database, contract, DAY, connection_path=str(database))


def test_missing_physical_schema_is_quarantined(contracted):
    client, execute, database, _, _, _ = contracted
    execute("DROP TABLE contract_prices")
    database.commit()
    with pytest.raises(ContractError) as error:
        client.read_partition("prices", DAY)
    assert error.value.code == "schema_mismatch" and error.value.quarantined


def test_source_checksum_encoding_is_fixed():
    from jobs.common.data_access.contracts import ContentDigest

    model = DataContract.model_validate(contract_document())
    digest = ContentDigest(model)
    for row in rows_for():
        digest.update(row)
    # A fixed golden value pins field order, UTC encoding and the schema header.
    assert digest.hexdigest() == "214e4758ab4c30231e6b819a53c397d4e6b5571acccc950fce5f62ed13b2df7b"
