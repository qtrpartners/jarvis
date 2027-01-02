"""The same requests and expected results exercise real SQLite and PostgreSQL."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pytest
from pydantic import ValidationError

from jobs.common.data_access import (
    AccessConfig,
    CapabilityError,
    ConfigurationError,
    ConnectionError,
    DataClient,
    Filter,
    Query,
    QueryCancelled,
    QueryError,
    QueryTimeout,
    ResultError,
)
from jobs.common.data_access.adapters import PostgreSQLAdapter, SQLiteAdapter

ROWS = [
    (1, "BBB", "2026-12-19T12:00:00.000000+00:00", 22.5, 20, True, "2026-12-19"),
    (2, "AAA", "2026-12-20T00:00:00.000000+00:00", 10.25, 10, False, "2026-12-20"),
    (3, "AAA", "2026-12-20T01:00:00.000000+00:00", None, 11, True, "2026-12-20"),
    (4, "BBB", "2026-12-21T00:00:00.000000+00:00", 25.0, 15, True, "2026-12-21"),
]


def mapping(source: dict, table: str = "bars") -> dict:
    return {
        "schema_version": 1,
        "sources": {"primary": source},
        "datasets": {
            "prices": {
                "source": "primary",
                "table": table,
                "revision": "v1",
                "order_by": ["id"],
                "time_column": "ts",
                "symbol_column": "symbol",
                "calendar": "test_utc",
                "columns": {
                    "id": {"physical": "row_id", "dtype": "int64"},
                    "symbol": {"physical": "asset", "dtype": "string"},
                    "ts": {"physical": "observed", "dtype": "timestamp"},
                    "price": {
                        "physical": "px",
                        "dtype": "float64",
                        "nullable": True,
                        "unit": "USD",
                    },
                    "quantity": {"physical": "qty", "dtype": "int64"},
                    "active": {"physical": "enabled", "dtype": "bool"},
                    "day": {"physical": "trade_date", "dtype": "date"},
                },
            }
        },
    }


@pytest.fixture(params=["sqlite", "postgresql"])
def client(request: pytest.FixtureRequest, tmp_path: Path):
    engine = request.param
    if engine == "sqlite":
        path = tmp_path / "market.sqlite"
        connection = sqlite3.connect(path)
        connection.execute(
            "CREATE TABLE bars (row_id INTEGER, asset TEXT, observed TEXT, "
            "px REAL, qty INTEGER, enabled INTEGER, trade_date TEXT)"
        )
        connection.executemany("INSERT INTO bars VALUES (?,?,?,?,?,?,?)", ROWS)
        connection.commit()
        connection.close()
        source = {"plugin": "sqlite", "path": str(path)}
    else:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("set JARVIS_TEST_POSTGRES_PORT to run real PostgreSQL conformance")
        import psycopg

        source = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": int(port),
            "database": "jarvis_test",
            "user": "postgres",
            "sslmode": "disable",
            "credential_env": "JARVIS_TEST_DB_AUTH",
        }
        with psycopg.connect(
            host=source["host"],
            port=source["port"],
            dbname=source["database"],
            user="postgres",
            password="jarvis-test-only",
        ) as connection:
            connection.execute("DROP TABLE IF EXISTS bars")
            connection.execute(
                "CREATE TABLE bars (row_id BIGINT, asset TEXT, observed TIMESTAMPTZ, "
                "px DOUBLE PRECISION, qty BIGINT, enabled BOOLEAN, trade_date DATE)"
            )
            with connection.cursor() as cursor:
                cursor.executemany("INSERT INTO bars VALUES (%s,%s,%s,%s,%s,%s,%s)", ROWS)
            connection.execute("""DO $$ BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'jarvis_reader') THEN
                    CREATE ROLE jarvis_reader LOGIN PASSWORD 'jarvis-test-only';
                END IF;
            END $$""")
            connection.execute("GRANT SELECT ON bars TO jarvis_reader")
        source["user"] = "jarvis_reader"
    config = AccessConfig.model_validate(mapping(source))
    return DataClient(
        config, env={"RP_ENV": "dev", "JARVIS_TEST_DB_AUTH": '{"password":"jarvis-test-only"}'}
    )


def test_portable_query_projection_range_and_provenance(client: DataClient):
    query = Query(
        dataset="prices",
        columns=("symbol", "ts", "price"),
        symbols=("AAA",),
        start=datetime(2026, 12, 20, tzinfo=UTC),
        end=datetime(2026, 12, 21, tzinfo=UTC),
        batch_size=1,
    )
    with client.scan(query) as stream:
        batches = list(stream)
        assert [b.num_rows for b in batches] == [1, 1]
        table = pa.Table.from_batches(batches)
    assert table.to_pylist() == [
        {"symbol": "AAA", "ts": datetime(2026, 12, 20, tzinfo=UTC), "price": 10.25},
        {"symbol": "AAA", "ts": datetime(2026, 12, 20, 1, tzinfo=UTC), "price": None},
    ]
    assert table.schema.field("price").metadata == {b"unit": b"USD"}
    assert stream.metadata["rows"] == 2
    assert stream.metadata["completed"] is True
    assert stream.metadata["mapping_revision"] == "v1"
    assert stream.metadata["consistency"] == "transaction_snapshot"
    assert stream.metadata["replayable_snapshot"] is False
    assert "jarvis-test-only" not in json.dumps(stream.metadata)
    assert client.datasets() == ("prices",)
    assert "read" in client.capabilities("prices")


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (Filter(column="price", op="is_null"), [3]),
        (Filter(column="price", op="not_null"), [1, 2, 4]),
        (Filter(column="quantity", op="ge", value=15), [1, 4]),
        (Filter(column="active", value=False), [2]),
        (Filter(column="id", op="in", value=(1, 3)), [1, 3]),
        (Filter(column="day", value=date(2026, 12, 20)), [2, 3]),
        (Filter(column="symbol", value="AAA' OR 1=1 --"), []),
    ],
)
def test_typed_filters_are_portable_and_parameterized(client, condition, expected):
    table, _ = client.read(Query(dataset="prices", columns=("id",), filters=(condition,)))
    assert table["id"].to_pylist() == expected


def test_empty_results_preserve_schema(client):
    table, metadata = client.read(Query(dataset="prices", symbols=("missing",)))
    assert table.num_rows == metadata["rows"] == 0
    assert table.schema.field("ts").type == pa.timestamp("us", tz="UTC")


@pytest.mark.parametrize(
    "changes",
    [
        {"as_of": datetime(2026, 12, 20, tzinfo=UTC)},
        {"snapshot": "old"},
        {"required_capabilities": frozenset({"cdc"})},
    ],
)
def test_unsupported_capabilities_fail_before_connect(client, monkeypatch, changes):
    def unexpected(*args):
        pytest.fail("unsupported query attempted a database connection")

    monkeypatch.setattr(client, "_connect", unexpected)
    with pytest.raises(CapabilityError):
        client.read(Query(dataset="prices", **changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"columns": ("missing",)},
        {"columns": ("id", "id")},
        {"filters": (Filter(column="id", value="1 OR 1=1"),)},
        {"filters": (Filter(column="id", op="in", value=()),)},
        {"filters": (Filter(column="price", value=None),)},
        {"start": date(2026, 12, 20)},
    ],
)
def test_invalid_requests_fail_before_database_execution(client, changes):
    with pytest.raises(QueryError):
        client.read(Query(dataset="prices", **changes))


def test_limits_never_silently_truncate_and_cleanup(client):
    with pytest.raises(QueryError, match="max_rows"):
        client.read(Query(dataset="prices", max_rows=2, batch_size=1))
    assert client.read(Query(dataset="prices"))[0].num_rows == 4


def test_cancel_and_early_exit_release_connection_slot(client):
    client._slots = threading.BoundedSemaphore(1)
    with client.scan(Query(dataset="prices", batch_size=1)) as stream:
        assert next(iter(stream)).num_rows == 1
        with pytest.raises(ConnectionError, match="limit"):
            client.read(Query(dataset="prices"))
        stream.cancel()
        assert stream.metadata["completed"] is False
        with pytest.raises(QueryCancelled):
            next(iter(stream))
    assert client.read(Query(dataset="prices"))[0].num_rows == 4
    with pytest.raises(QueryError, match="closed"):
        next(iter(stream))


def test_deadline_and_consumer_exception_cleanup(client):
    with client.scan(Query(dataset="prices", timeout_seconds=0.02)) as stream:
        time.sleep(0.04)
        with pytest.raises(QueryTimeout):
            next(iter(stream))
    with pytest.raises(RuntimeError, match="consumer"), client.scan(Query(dataset="prices")):
        raise RuntimeError("consumer")
    assert client.read(Query(dataset="prices"))[0].num_rows == 4


def test_read_only_connections(client):
    source = client.config.sources["primary"]
    adapter = client._adapter(source)
    connection = adapter.connect(source, client._env)
    try:
        adapter.begin(connection, 5)
        import psycopg

        with pytest.raises((sqlite3.OperationalError, psycopg.errors.ReadOnlySqlTransaction)):
            connection.execute("DELETE FROM bars")
    finally:
        connection.rollback()
        connection.close()


def test_timezone_normalization_in_query_and_rows(client):
    # Equivalent UTC+01 request selects the UTC midnight record on both engines.
    query = Query(
        dataset="prices", start="2026-12-20T01:00:00+01:00", end="2026-12-20T02:00:00+01:00"
    )
    assert client.read(query)[0]["id"].to_pylist() == [2]


def test_config_validation_redacts_credentials(tmp_path):
    path = tmp_path / "empty.sqlite"
    sqlite3.connect(path).close()
    document = mapping({"plugin": "sqlite", "path": str(path), "password": "secret-value"})
    with pytest.raises(ConfigurationError) as error:
        DataClient.from_env({"RP_DATA_ACCESS_CONFIG": json.dumps(document)})
    assert "secret-value" not in str(error.value)
    with pytest.raises(ValidationError):
        AccessConfig.model_validate(
            mapping({"plugin": "sqlite", "path": str(path)}, table="bars; DROP TABLE bars")
        )
    with pytest.raises(ValidationError):
        Query(dataset="prices", start=datetime(2026, 12, 20))


def test_missing_database_and_unregistered_plugin_do_not_fallback(tmp_path, monkeypatch):
    def vendor_call(*args, **kwargs):
        pytest.fail("database failure attempted a vendor HTTP call")

    monkeypatch.setattr("httpx.Client.request", vendor_call)
    missing = tmp_path / "not-created.sqlite"
    client = DataClient(
        AccessConfig.model_validate(mapping({"plugin": "sqlite", "path": str(missing)}))
    )
    with pytest.raises(ConfigurationError):
        client.read(Query(dataset="prices"))
    assert not missing.exists()
    document = mapping({"plugin": "vendor"})
    with pytest.raises(ConfigurationError, match="not registered"):
        DataClient(AccessConfig.model_validate(document)).read(Query(dataset="prices"))


def test_malformed_results_and_duplicate_keys_fail(tmp_path):
    path = tmp_path / "bad.sqlite"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE bars (id INTEGER, value TEXT)")
    connection.execute("INSERT INTO bars VALUES (1,'not-an-integer')")
    connection.commit()
    document = {
        "sources": {"local": {"plugin": "sqlite", "path": str(path)}},
        "datasets": {
            "bad": {
                "source": "local",
                "table": "bars",
                "revision": "v1",
                "order_by": ["id"],
                "columns": {
                    "id": {"physical": "id", "dtype": "int64"},
                    "value": {"physical": "value", "dtype": "int64"},
                },
            }
        },
    }
    client = DataClient(AccessConfig.model_validate(document))
    with pytest.raises(ResultError, match="schema"):
        client.read(Query(dataset="bad"))
    connection.execute("DELETE FROM bars")
    connection.executemany("INSERT INTO bars VALUES (?,?)", [(1, "1"), (1, "2")])
    connection.commit()
    with pytest.raises(ResultError, match="not unique"):
        client.read(Query(dataset="bad", columns=("id",), batch_size=1))
    connection.close()


def test_connection_retries_only_before_any_rows_and_sanitizes_errors(tmp_path):
    import psycopg

    class FailingAdapter(PostgreSQLAdapter):
        attempts = 0

        def connect(self, source, env):
            type(self).attempts += 1
            raise psycopg.errors.ConnectionFailure("password=secret-value host=private-host")

    document = mapping({"plugin": "test", "connect_attempts": 3})
    client = DataClient(AccessConfig.model_validate(document), plugins={"test": FailingAdapter})
    with pytest.raises(ConnectionError) as error:
        client.read(Query(dataset="prices"))
    assert "secret-value" not in str(error.value)
    assert "private-host" not in str(error.value)
    assert FailingAdapter.attempts == 3


def test_auth_provider_is_independent_of_compute_provider(monkeypatch):
    from jobs.common.data_access.adapters import _credentials
    from jobs.common.data_access.models import Source

    calls = []
    monkeypatch.setattr(
        "jobs.common.data_access.adapters.fetch_secret",
        lambda provider, ref, env: (
            calls.append((provider, ref, env.get("RP_REGION"))) or '{"password":"secret-value"}'
        ),
    )
    source = Source(
        plugin="postgresql", secret_provider="aws", secret_id="approved", secret_region="us-east-1"
    )
    assert _credentials(source, {"RP_CLOUD": "gcp", "RP_ENV": "prod"})["password"] == "secret-value"
    assert calls == [("aws", "approved", "us-east-1")]
    with pytest.raises(ConfigurationError):
        _credentials(
            Source(plugin="postgresql", credential_env="LOCAL_AUTH"),
            {"RP_ENV": "prod", "LOCAL_AUTH": '{"password":"secret-value"}'},
        )


def test_postgres_requires_verified_tls_before_credentials():
    from jobs.common.data_access.models import Source

    source = Source(
        plugin="postgresql",
        host="remote.invalid",
        database="db",
        user="reader",
        sslmode="disable",
        credential_env="AUTH",
    )
    with pytest.raises(ConfigurationError, match="TLS"):
        PostgreSQLAdapter().connect(source, {"RP_ENV": "dev"})


def test_malformed_types_fail_across_adapters(client):
    changed = client.config.model_dump()
    changed["datasets"]["prices"]["columns"]["price"]["dtype"] = "int64"
    malformed = DataClient(AccessConfig.model_validate(changed), env=client._env)
    with pytest.raises(ResultError):
        malformed.read(Query(dataset="prices"))


def test_mapping_changes_do_not_change_consumer_query(client):
    query = Query(dataset="prices", columns=("symbol", "quantity"), order_by=("symbol",))
    table, evidence = client.read(query)
    assert table.to_pylist() == [
        {"symbol": "AAA", "quantity": 10},
        {"symbol": "AAA", "quantity": 11},
        {"symbol": "BBB", "quantity": 20},
        {"symbol": "BBB", "quantity": 15},
    ]
    assert len(evidence["mapping_hash"]) == 64


def test_deadline_interrupts_database_work(client):
    """Exercise cancellation during SQL/fetch, beyond a consumer-side timer check."""
    source = client.config.sources["primary"]
    if source.plugin == "sqlite":

        class SlowAdapter(SQLiteAdapter):
            def connect(self, profile, env):
                from jobs.common.data_access.deadline import current

                connection = super().connect(profile, env)

                def pause(value):
                    budget = current()
                    if budget is not None:
                        budget.sleep(0.1)
                    else:
                        time.sleep(0.1)
                    return value

                connection.create_function("pause", 1, pause)
                return connection

            def expression(self, physical, column):
                return (
                    f"pause({physical})"
                    if column.physical == "row_id"
                    else super().expression(physical, column)
                )
    else:

        class SlowAdapter(PostgreSQLAdapter):
            def table(self, dataset):
                return super().table(dataset) + ", LATERAL (SELECT pg_sleep(0.1)) AS delay"

    document = client.config.model_dump()
    document["sources"]["primary"]["plugin"] = "slow"
    slow = DataClient(
        AccessConfig.model_validate(document), env=client._env, plugins={"slow": SlowAdapter}
    )
    with pytest.raises(QueryTimeout):
        slow.read(Query(dataset="prices", timeout_seconds=0.02))
    assert client.read(Query(dataset="prices"))[0].num_rows == 4


def test_postgres_connection_is_repeatable_read_and_read_only(client):
    if client.config.sources["primary"].plugin != "postgresql":
        pytest.skip("PostgreSQL transaction properties")
    adapter = client._adapter(client.config.sources["primary"])
    connection = adapter.connect(client.config.sources["primary"], client._env)
    try:
        adapter.begin(connection, 5)
        assert connection.execute("SHOW transaction_isolation").fetchone() == ("repeatable read",)
        assert connection.execute("SHOW transaction_read_only").fetchone() == ("on",)
    finally:
        connection.rollback()
        connection.close()


def test_postgres_authentication_and_permission_failures_are_safe(client):
    if client.config.sources["primary"].plugin != "postgresql":
        pytest.skip("PostgreSQL authentication and table permissions")
    unauthorized = DataClient(
        client.config,
        env={"RP_ENV": "dev", "JARVIS_TEST_DB_AUTH": '{"password":"wrong-sensitive-password"}'},
    )
    with pytest.raises(ConnectionError) as error:
        unauthorized.read(Query(dataset="prices"))
    assert "wrong-sensitive-password" not in str(error.value)
    document = client.config.model_dump()
    document["datasets"]["prices"].update(
        {
            "table": "pg_authid",
            "namespace": "pg_catalog",
            "columns": {"id": {"physical": "oid", "dtype": "int64"}},
            "order_by": ["id"],
            "time_column": None,
            "symbol_column": None,
        }
    )
    denied = DataClient(AccessConfig.model_validate(document), env=client._env)
    with pytest.raises(QueryError, match="execution failed"):
        denied.read(Query(dataset="prices"))
