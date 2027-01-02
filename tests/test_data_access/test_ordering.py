"""Real-engine ordering, source-schema disagreement and indexed-plan regressions."""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime

import pytest

from jobs.common.data_access import AccessConfig, DataClient, Filter, Query, ResultError
from jobs.common.data_access.adapters import CAPABILITIES, PostgreSQLAdapter, SQLiteAdapter
from jobs.common.data_access.client import compile_query
from jobs.common.data_access.values import normalize
from tests.test_data_access.test_contracts import DAY
from tests.test_data_access.test_contracts import contracted as contracted


@pytest.fixture(params=["sqlite", "postgresql"])
def ordering(request, tmp_path):
    postgres = request.param == "postgresql"
    if postgres:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("set JARVIS_TEST_POSTGRES_PORT for real PostgreSQL ordering")
        import psycopg

        database = psycopg.connect(
            host="127.0.0.1",
            port=int(port),
            dbname="jarvis_test",
            user="postgres",
            password="jarvis-test-only",
        )
        source = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": int(port),
            "database": "jarvis_test",
            "user": "postgres",
            "sslmode": "disable",
            "credential_env": "JARVIS_TEST_DB_AUTH",
        }
        adapter = PostgreSQLAdapter()
    else:
        source = {"plugin": "sqlite", "path": str(tmp_path / "ordering.sqlite")}
        database = sqlite3.connect(source["path"])
        adapter = SQLiteAdapter()

    def execute(sql, parameters=()):
        return database.execute(sql.replace("?", "%s") if postgres else sql, parameters)

    execute("DROP TABLE IF EXISTS es01_ordering")
    execute(
        "CREATE TABLE es01_ordering (id BIGINT NOT NULL, score DOUBLE PRECISION, "
        "label TEXT, ts "
        + ("TIMESTAMPTZ" if postgres else "TEXT")
        + ", day "
        + ("DATE" if postgres else "TEXT")
        + ")"
    )
    rows = [
        (8, None, None, None, None),
        (2, 3.0, "a", "2026-12-20T01:00:00+01:00", "2026-12-20"),
        (6, -1.0, "é", "2026-12-19T23:00:00-01:00", "2026-12-19"),
        (1, 3.0, "A", "2026-12-20T00:00:00+00:00", "2026-12-20"),
        (7, None, "a", None, "2026-12-21"),
        (5, -1.0, "中", "2026-12-21T00:00:00+00:00", None),
        (3, 0.0, "a ", "2026-12-19T00:00:00+00:00", "2026-12-19"),
        (4, 0.0, "", "2026-12-21T00:00:00+00:00", "2026-12-21"),
    ]
    for row in rows:
        execute("INSERT INTO es01_ordering VALUES (?,?,?,?,?)", row)
    database.commit()
    kinds = {"id": "int64", "score": "float64", "label": "string", "ts": "timestamp", "day": "date"}
    config = AccessConfig.model_validate(
        {
            "sources": {"local": source},
            "datasets": {
                "ordered": {
                    "source": "local",
                    "table": "es01_ordering",
                    "revision": "v1",
                    "order_by": ["id"],
                    "time_column": "ts",
                    "symbol_column": "label",
                    "columns": {
                        key: {"physical": key, "dtype": kind, "nullable": key != "id"}
                        for key, kind in kinds.items()
                    },
                }
            },
        }
    )
    env = {"RP_ENV": "dev", "JARVIS_TEST_DB_AUTH": '{"password":"jarvis-test-only"}'}
    native = DataClient(config, env=env)
    legacy_adapter = type(
        "LegacyAdapter", (type(adapter),), {"capabilities": CAPABILITIES | {"end_to_end_deadline"}}
    )
    legacy = DataClient(config, env=env, plugins={source["plugin"]: legacy_adapter})
    try:
        yield native, legacy, execute, database, rows
    finally:
        database.close()


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("column", ["id", "score", "label", "ts", "day"])
@pytest.mark.parametrize("batch_size", [1, 3])
def test_native_order_matches_portable_and_independent_nulls_last(
    ordering, column, descending, batch_size
):
    native, legacy, _, _, rows = ordering
    dataset = native.describe("ordered")
    normalized = [
        {
            key: normalize(value, dataset.columns[key])
            for key, value in zip(dataset.columns, row, strict=True)
        }
        for row in rows
    ]
    order = tuple(dict.fromkeys((column, "id")))
    for key in reversed(order):
        present = [row for row in normalized if row[key] is not None]
        absent = [row for row in normalized if row[key] is None]
        normalized = sorted(present, key=lambda row: row[key], reverse=descending) + absent
    query = Query(
        dataset="ordered", order_by=(column,), descending=descending, batch_size=batch_size
    )
    actual, metadata = native.read(query)
    baseline, _ = legacy.read(query)
    assert actual.equals(baseline, check_metadata=True)
    assert actual.to_pylist() == normalized
    assert metadata["completed"] is True


def test_projection_filters_and_ranges_preserve_values_and_query_identity(ordering):
    native, legacy, _, _, _ = ordering
    query = Query(
        dataset="ordered",
        columns=("id", "ts"),
        order_by=("label",),
        filters=(Filter(column="score", op="ge", value=0.0),),
        start=datetime(2026, 12, 20, tzinfo=UTC),
        end=datetime(2026, 12, 21, tzinfo=UTC),
    )
    actual, metadata = native.read(query)
    expected, baseline = legacy.read(query)
    assert actual.equals(expected, check_metadata=True)
    assert actual["id"].to_pylist() == [1, 2]
    assert metadata["query_hash"] == baseline["query_hash"]
    assert metadata["mapping_hash"] == baseline["mapping_hash"]


@pytest.mark.parametrize("legacy", [False, True])
def test_nullable_physical_column_is_not_trusted_from_mapping(ordering, legacy):
    client = ordering[int(legacy)]
    document = client.config.model_dump()
    document["datasets"]["ordered"]["columns"]["score"]["nullable"] = False
    client = DataClient(
        AccessConfig.model_validate(document), env=client._env, plugins=client._plugins
    )
    with pytest.raises(ResultError, match="null"):
        client.read(Query(dataset="ordered", order_by=("score",), descending=True, batch_size=1))


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("batch_size", [1, 3])
def test_ties_and_null_duplicate_keys_still_fail_across_batches(ordering, legacy, batch_size):
    client = ordering[int(legacy)]
    document = client.config.model_dump()
    document["datasets"]["ordered"]["order_by"] = ["score"]
    client = DataClient(
        AccessConfig.model_validate(document), env=client._env, plugins=client._plugins
    )
    for filters in [(), (Filter(column="score", op="is_null"),)]:
        with pytest.raises(ResultError, match="not unique"):
            client.read(Query(dataset="ordered", filters=filters, batch_size=batch_size))


def test_schema_change_between_scans_does_not_reuse_nonnull_proof(ordering):
    native, legacy, execute, database, _ = ordering
    native.read(Query(dataset="ordered"))
    execute("UPDATE es01_ordering SET label=NULL WHERE id=1")
    database.commit()
    query = Query(dataset="ordered", order_by=("label",))
    assert native.read(query)[0].equals(legacy.read(query)[0])


def test_view_and_computed_key_keep_explicit_null_ordering(ordering):
    native, legacy, execute, database, _ = ordering
    execute("CREATE VIEW es01_view AS SELECT id,score*1.0 AS score,label,ts,day FROM es01_ordering")
    database.commit()
    try:
        document = native.config.model_dump()
        document["datasets"]["ordered"]["table"] = "es01_view"
        results = []
        for client in (native, legacy):
            reader = DataClient(
                AccessConfig.model_validate(document), env=client._env, plugins=client._plugins
            )
            results.append(reader.read(Query(dataset="ordered", order_by=("score",)))[0])
        assert results[0].equals(results[1], check_metadata=True)
    finally:
        execute("DROP VIEW es01_view")
        database.commit()


def test_partition_checksum_and_snapshot_are_unchanged(contracted):
    client, _, _, _, publication, _ = contracted
    source = client.config.sources["market"]
    adapter = client._adapter(source)
    legacy_adapter = type(
        "LegacyAdapter", (type(adapter),), {"capabilities": CAPABILITIES | {"end_to_end_deadline"}}
    )
    legacy = DataClient(client.config, env=client._env, plugins={source.plugin: legacy_adapter})
    actual, metadata = client.read_partition("prices", DAY, columns=("entity", "price"))
    expected, baseline = legacy.read_partition("prices", DAY, columns=("entity", "price"))
    assert actual.equals(expected, check_metadata=True)
    assert metadata["contract_validation"] == baseline["contract_validation"]
    assert metadata["contract_validation"]["checksum"] == publication["checksum"]
    assert metadata["snapshot_id"] == baseline["snapshot_id"]


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("keys", [("id",), ("score", "id")])
def test_matching_physical_indexes_remove_sorts_in_real_engines(ordering, descending, keys):
    native, legacy, execute, database, _ = ordering
    postgres = native.config.sources["local"].plugin == "postgresql"
    # A representative cardinality keeps the PostgreSQL cost-based choice real.
    cursor = database.cursor()
    try:
        placeholders = "%s,%s" if postgres else "?,?"
        cursor.executemany(
            f"INSERT INTO es01_ordering (id,score) VALUES ({placeholders})",
            ((index, float(index)) for index in range(100, 20100)),
        )
    finally:
        cursor.close()
    direction = "DESC" if descending else "ASC"
    suffix = " NULLS LAST" if postgres else ""
    terms = ",".join(f"{key} {direction}{suffix}" for key in keys)
    execute(f"CREATE INDEX es01_matching ON es01_ordering ({terms})")
    execute("ANALYZE es01_ordering")
    database.commit()
    query = Query(
        dataset="ordered",
        columns=("id", "score"),
        order_by=keys,
        descending=descending,
        max_rows=100,
    )
    plans = []
    outputs = []
    for client in (legacy, native):
        adapter = client._adapter(client.config.sources["local"])
        sql, parameters, _, _ = compile_query(query, client.describe("ordered"), adapter)
        explain = "EXPLAIN (FORMAT JSON) " if postgres else "EXPLAIN QUERY PLAN "
        plans.append(str(execute(explain + sql, parameters).fetchall()))
        outputs.append(execute(sql, parameters).fetchall())
    assert outputs[0] == outputs[1]
    assert "Sort" in plans[0] if postgres else "TEMP B-TREE" in plans[0]
    assert "es01_matching" in plans[1]
    if not postgres and not descending and keys == ("score", "id"):
        # SQLite may sort the remaining tie terms after its two-pass NULLS LAST
        # index scan. Qualify that limit explicitly instead of claiming no sort.
        assert "RIGHT PART" in plans[1] or "LAST TERM" in plans[1]
    else:
        assert "Sort" not in plans[1] if postgres else "TEMP B-TREE" not in plans[1]


def test_custom_adapter_without_native_capability_keeps_portable_order(ordering):
    native, legacy, _, _, _ = ordering
    query = Query(dataset="ordered", order_by=("label",), descending=True)
    adapter = legacy._adapter(legacy.config.sources["local"])
    sql, parameters, _, _ = compile_query(query, legacy.describe("ordered"), adapter)
    assert "IS NULL) ASC" in sql and "NULLS LAST" not in sql
    assert parameters == [query.max_rows + 1]
    assert native.read(query)[0].equals(legacy.read(query)[0])
