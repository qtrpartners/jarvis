"""Sealed polling, correction and real transaction/crash recovery across databases."""

from __future__ import annotations

import json
import os
import selectors
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest

from jobs.common.data_access import AccessConfig, ConnectionError, DataClient, ResultError
from jobs.common.data_access.incremental import (
    ConcurrentConsumerError,
    GapError,
    IncrementalConfig,
    IncrementalConsumer,
    IncrementalError,
    StateError,
    StateStore,
)

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)


@pytest.fixture(params=["sqlite", "postgresql"])
def incremental(request, tmp_path):
    engine = request.param
    auth = {"RP_ENV": "dev", "JARVIS_TEST_DB_AUTH": '{"password":"jarvis-test-only"}'}
    if engine == "sqlite":
        source = {"plugin": "sqlite", "path": str(tmp_path / "source.sqlite")}
        state = {"plugin": "sqlite", "path": str(tmp_path / "state.sqlite")}
        publisher = sqlite3.connect(source["path"])
        timestamp = "TEXT"
    else:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("real PostgreSQL fixture requires JARVIS_TEST_POSTGRES_PORT")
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
        state = dict(source)
        publisher = psycopg.connect(
            host=source["host"],
            port=source["port"],
            user="postgres",
            dbname="jarvis_test",
            password="jarvis-test-only",
        )
        timestamp = "TIMESTAMPTZ"

    def execute(sql, params=()):
        return publisher.execute(sql.replace("?", "%s") if engine == "postgresql" else sql, params)

    for table in (
        "incremental_changes",
        "incremental_frontier",
        "feed_schema",
        "feed_checkpoint",
        "feed_records",
        "feed_receipts",
        "feed_quarantine",
    ):
        execute(f'DROP TABLE IF EXISTS "{table}"')
    execute(
        "CREATE TABLE incremental_changes (sequence BIGINT PRIMARY KEY, entity TEXT, "
        f"revision BIGINT, operation TEXT, updated_at {timestamp}, price DOUBLE PRECISION)"
    )
    execute(
        "CREATE TABLE incremental_frontier (complete_through BIGINT, first_sequence BIGINT, "
        f"epoch TEXT, published_at {timestamp})"
    )
    execute("INSERT INTO incremental_frontier VALUES (0,1,'epoch1',?)", (NOW.isoformat(),))
    publisher.commit()
    changes = {
        "source": "source",
        "table": "incremental_changes",
        "revision": "v1",
        "order_by": ["sequence"],
        "columns": {
            name: {"physical": name, "dtype": kind, "nullable": name == "price"}
            for name, kind in {
                "sequence": "int64",
                "entity": "string",
                "revision": "int64",
                "operation": "string",
                "updated_at": "timestamp",
                "price": "float64",
            }.items()
        },
    }
    frontier = {
        "source": "source",
        "table": "incremental_frontier",
        "revision": "v1",
        "order_by": ["complete_through"],
        "columns": {
            name: {"physical": name, "dtype": kind}
            for name, kind in {
                "complete_through": "int64",
                "first_sequence": "int64",
                "epoch": "string",
                "published_at": "timestamp",
            }.items()
        },
    }
    config = AccessConfig.model_validate(
        {"sources": {"source": source}, "datasets": {"changes": changes, "frontier": frontier}}
    )
    settings = IncrementalConfig.model_validate(
        {
            "consumer": "ticks",
            "dataset": "changes",
            "frontier_dataset": "frontier",
            "state": state,
            "key_columns": ["entity"],
            "batch_rows": 2,
        }
    )
    store = StateStore(settings.state, auth)
    store.initialize()
    consumer = IncrementalConsumer(DataClient(config, env=auth), store, settings)

    def append(sequence, revision=1, price=10.0, operation="upsert", entity="AAA"):
        execute(
            "INSERT INTO incremental_changes VALUES (?,?,?,?,?,?)",
            (sequence, entity, revision, operation, NOW.isoformat(), price),
        )
        execute("UPDATE incremental_frontier SET complete_through=?", (sequence,))
        publisher.commit()

    yield consumer, store, execute, append, auth
    store.close()
    publisher.close()


def checkpoint(store):
    value = store.checkpoint("ticks")
    return value[2] if value else 0


def records(store):
    rows = store.execute(
        "SELECT revision,deleted,payload FROM feed_records WHERE consumer='ticks'"
    ).fetchall()
    store.connection.commit()
    return rows


def test_corrections_duplicates_stale_versions_and_tombstones(incremental):
    consumer, store, _, append, _ = incremental
    append(1)
    append(2)  # An identical entity revision under a new log sequence is a duplicate.
    append(3, revision=2, price=11.0)
    append(4, revision=1)
    append(5, revision=3, price=None, operation="delete")
    first = consumer.poll_once(NOW)
    assert first["applied"] == first["duplicates"] == 1
    assert first["backlog_rows"] == 3
    second = consumer.poll_once(NOW)
    assert second["applied"] == second["stale"] == 1
    final = consumer.poll_once(NOW)
    assert final["checkpoint"] == 5 and final["backlog_rows"] == 0
    assert records(store)[0][:2] == (3, 1)
    assert len(store.receipts("ticks", 1, 5)) == 5
    assert consumer.poll_once(NOW)["rows"] == 0


def test_restart_resumes_without_reapplying(incremental):
    consumer, store, _, append, auth = incremental
    append(1)
    consumer.poll_once(NOW)
    replacement = StateStore(consumer.config.state, auth)
    try:
        restarted = IncrementalConsumer(consumer.client, replacement, consumer.config)
        result = restarted.poll_once(NOW)
        assert result["rows"] == result["applied"] == 0
        assert result["checkpoint"] == 1
        assert len(records(replacement)) == 1
    finally:
        replacement.close()


def test_publication_lag_requires_explicit_source_availability(incremental):
    consumer, store, _, append, _ = incremental
    append(1)
    ordinary = consumer.poll_once(NOW)
    assert ordinary["publication_lag_seconds"] is None
    assert ordinary["pending_age_seconds"] is None


def test_explicit_publication_to_commit_and_pending_age(incremental):
    consumer, store, _, append, _ = incremental
    for sequence in range(1, 4):
        append(sequence)
    # This fixture's source explicitly defines updated_at as publication availability.
    configured = IncrementalConsumer(
        consumer.client,
        store,
        consumer.config.model_copy(update={"availability_time_column": "updated_at"}),
    )
    result = configured.poll_once(NOW + timedelta(seconds=10))
    assert result["checkpoint"] == 2 and result["backlog_rows"] == 1
    assert 10 <= result["publication_lag_seconds"] < 15
    assert 10 <= result["pending_age_seconds"] < 15
    configured.poll_once(NOW + timedelta(seconds=10))
    idle = configured.poll_once(NOW + timedelta(seconds=11))
    assert idle["publication_lag_seconds"] == idle["pending_age_seconds"] == 0


def test_future_publication_clock_stays_unobservable(incremental):
    consumer, store, _, append, _ = incremental
    append(1)
    configured = IncrementalConsumer(
        consumer.client,
        store,
        consumer.config.model_copy(update={"availability_time_column": "updated_at"}),
    )
    result = configured.poll_once(NOW - timedelta(seconds=1))
    assert result["publication_lag_seconds"] is None
    assert result["pending_age_seconds"] is None


def test_pending_probe_failure_cannot_follow_a_checkpoint_commit(incremental):
    consumer, store, _, append, _ = incremental
    for sequence in (1, 2, 4):
        append(sequence)
    configured = IncrementalConsumer(
        consumer.client,
        store,
        consumer.config.model_copy(update={"availability_time_column": "updated_at"}),
    )
    with pytest.raises(GapError):
        configured.poll_once(NOW)
    assert checkpoint(store) == 0


def test_precommit_failure_rolls_back_rows_receipts_and_checkpoint(incremental, monkeypatch):
    consumer, store, _, append, _ = incremental
    append(1)
    original = store.execute

    def failing(sql, params=()):
        if sql.startswith("UPDATE feed_checkpoint"):
            raise RuntimeError("simulated crash before commit")
        return original(sql, params)

    monkeypatch.setattr(store, "execute", failing)
    with pytest.raises(StateError):
        consumer.poll_once(NOW)
    monkeypatch.setattr(store, "execute", original)
    assert checkpoint(store) == 0 and records(store) == []
    assert store.receipts("ticks", 1, 1) == {}
    assert consumer.poll_once(NOW)["applied"] == 1


def test_missing_sequence_blocks_and_quarantines(incremental):
    consumer, store, execute, append, _ = incremental
    append(2)
    with pytest.raises(GapError):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 0 and records(store) == []
    assert store.execute("SELECT reason FROM feed_quarantine").fetchone() == ("sequence_gap",)
    store.connection.commit()
    execute("INSERT INTO incremental_changes VALUES (1,'BBB',1,'upsert',?,5)", (NOW.isoformat(),))
    # Publisher commits through the existing fixture connection.
    append(3, entity="CCC")
    assert consumer.poll_once(NOW)["checkpoint"] == 2


def test_in_place_correction_is_detected_and_not_silently_accepted(incremental):
    consumer, store, execute, append, _ = incremental
    append(1)
    consumer.poll_once(NOW)
    execute("UPDATE incremental_changes SET price=99 WHERE sequence=1")
    append(2, revision=2, price=11)
    with pytest.raises(IncrementalError, match="corrections must append"):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 1
    assert json.loads(records(store)[0][2])["price"] == 10


def test_conflicting_revision_quarantines_without_partial_progress(incremental):
    consumer, store, _, append, _ = incremental
    append(1)
    consumer.poll_once(NOW)
    append(2, price=99)
    with pytest.raises(IncrementalError, match="conflicting"):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 1
    assert store.receipts("ticks", 2, 2) == {}
    assert store.execute("SELECT sequence FROM feed_quarantine").fetchone() == (2,)
    store.connection.commit()


def test_outage_does_not_acknowledge_or_quarantine_data(incremental, monkeypatch):
    consumer, store, _, append, _ = incremental
    append(1)
    consumer.poll_once(NOW)

    def unavailable(*args):
        raise ConnectionError("database unavailable")

    monkeypatch.setattr(consumer.client, "read", unavailable)
    with pytest.raises(ConnectionError):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 1
    assert store.execute("SELECT count(*) FROM feed_quarantine").fetchone() == (0,)
    store.connection.commit()


def test_expired_history_stale_frontier_and_epoch_change_fail_closed(incremental):
    consumer, store, execute, append, _ = incremental
    append(1)
    with pytest.raises(IncrementalError, match="stale"):
        consumer.poll_once(NOW + timedelta(minutes=5))
    consumer.poll_once(NOW)
    execute("UPDATE incremental_frontier SET epoch='new_epoch'")
    append(2, revision=2)
    with pytest.raises(StateError, match="epoch"):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 1


def test_concurrent_consumer_compare_and_swap(incremental):
    consumer, store, _, append, auth = incremental
    append(1)
    consumer.poll_once(NOW)
    contender = StateStore(consumer.config.state, auth)
    try:
        with pytest.raises(ConcurrentConsumerError):
            contender.apply(consumer.config, consumer.fingerprint, "epoch1", 0, [], NOW)
        assert checkpoint(contender) == 1
    finally:
        contender.close()


def test_invalid_result_schema_is_quarantined_without_advancing(incremental):
    consumer, store, _, append, auth = incremental
    append(1, price=10.5)
    config = consumer.client.config.model_dump()
    config["datasets"]["changes"]["columns"]["price"]["dtype"] = "int64"
    malformed = IncrementalConsumer(
        DataClient(AccessConfig.model_validate(config), env=auth), store, consumer.config
    )
    with pytest.raises(ResultError):
        malformed.poll_once(NOW)
    assert checkpoint(store) == 0
    assert store.execute("SELECT reason FROM feed_quarantine").fetchone() == (
        "invalid_source_schema",
    )
    store.connection.commit()


def test_killed_process_cannot_leave_partial_rows_or_checkpoint(incremental):
    consumer, store, _, append, auth = incremental
    append(1)
    script = """
import json, os, time
from datetime import datetime
from jobs.common.data_access import DataClient
from jobs.common.data_access.incremental import IncrementalConfig, IncrementalConsumer, StateStore
config = IncrementalConfig.model_validate_json(os.environ['RP_INCREMENTAL_CONFIG'])
store = StateStore(config.state)
execute = store.execute
def intercepted(sql, parameters=()):
    if sql.startswith('UPDATE feed_checkpoint'):
        print('BEFORE_COMMIT', flush=True)
        time.sleep(30)
    return execute(sql, parameters)
store.execute = intercepted
IncrementalConsumer(DataClient.from_env(), store, config).poll_once(
    datetime.fromisoformat('2026-12-20T12:00:00+00:00'))
"""
    env = {
        **os.environ,
        **auth,
        "RP_DATA_ACCESS_CONFIG": consumer.client.config.model_dump_json(),
        "RP_INCREMENTAL_CONFIG": consumer.config.model_dump_json(),
    }
    process = subprocess.Popen(
        [sys.executable, "-c", script],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        assert selector.select(timeout=10), "child failed to reach precommit fault point"
        assert process.stdout.readline().strip() == "BEFORE_COMMIT"
        selector.close()
        process.kill()
        process.wait(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)
    assert checkpoint(store) == 0 and records(store) == []
    assert consumer.poll_once(NOW)["applied"] == 1


def test_commit_acknowledgement_loss_does_not_duplicate(incremental):
    consumer, store, _, append, _ = incremental
    append(1)
    connection = store.connection

    class LostAcknowledgement:
        def __getattr__(self, name):
            return getattr(connection, name)

        def commit(self):
            connection.commit()
            raise RuntimeError("commit succeeded but acknowledgement was lost")

    # Inject only in the atomic apply, after source/frontier reads have finished.
    apply = store.apply

    def uncertain(*args):
        store.connection = LostAcknowledgement()
        try:
            return apply(*args)
        finally:
            store.connection = connection

    store.apply = uncertain
    with pytest.raises(StateError):
        consumer.poll_once(NOW)
    store.apply = apply
    assert checkpoint(store) == 1
    assert consumer.poll_once(NOW)["applied"] == 0
    assert len(records(store)) == 1


def test_unsealed_rows_are_not_acknowledged(incremental):
    consumer, store, execute, append, _ = incremental
    append(1)
    execute("UPDATE incremental_frontier SET complete_through=0")
    # Explicitly commit the publisher's frontier update.
    execute("COMMIT")
    assert consumer.poll_once(NOW)["rows"] == 0
    assert checkpoint(store) == 0
    append(2, revision=2, price=11)
    assert consumer.poll_once(NOW)["checkpoint"] == 2


def test_retention_gap_requires_reviewed_recovery(incremental):
    consumer, store, execute, append, _ = incremental
    append(3)
    execute("UPDATE incremental_frontier SET first_sequence=3")
    execute("COMMIT")
    with pytest.raises(GapError, match="expired"):
        consumer.poll_once(NOW)
    assert checkpoint(store) == 0


def test_daemon_retries_are_bounded_and_log_no_payloads(caplog):
    from types import SimpleNamespace

    from jobs.feed import serve

    class Stop:
        def __init__(self):
            self.delays = []

        def is_set(self):
            return False

        def wait(self, delay):
            self.delays.append(delay)

    def outage():
        raise ConnectionError("sensitive-connection-detail")

    consumer = SimpleNamespace(
        poll_once=outage,
        config=SimpleNamespace(max_failures=3, max_backoff_seconds=2, poll_seconds=1),
    )
    stop = Stop()
    assert serve(consumer, stop) == 1
    assert len(stop.delays) == 2 and all(0.5 <= delay <= 2 for delay in stop.delays)
    assert "sensitive-connection-detail" not in caplog.text


def test_fixture_configs_match_the_maintained_examples():
    from pathlib import Path

    from jobs.common.data_access.fixture import consumer_mapping, source_mapping

    root = Path("config/data-access")
    assert AccessConfig.model_validate_json(
        (root / "incremental-fixture.example.json").read_text()
    ) == AccessConfig.model_validate(source_mapping("/data/feed-fixture/source.sqlite"))
    assert json.loads((root / "incremental-consumer.example.json").read_text()) == consumer_mapping(
        "/data/feed-state/state.sqlite"
    )


def test_source_and_checkpoint_providers_are_independent(incremental, tmp_path):
    from uuid import uuid4

    from jobs.common.data_access.models import Source

    consumer, _, _, append, auth = incremental
    if consumer.config.state.plugin == "postgresql":
        source = Source(plugin="sqlite", path=str(tmp_path / "independent.sqlite"))
    else:
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("cross-provider state requires the PostgreSQL test service")
        source = Source(
            plugin="postgresql",
            host="127.0.0.1",
            port=int(port),
            database="jarvis_test",
            user="postgres",
            sslmode="disable",
            credential_env="JARVIS_TEST_DB_AUTH",
        )
    settings = consumer.config.model_copy(
        update={"state": source, "consumer": "cross_" + uuid4().hex}
    )
    store = StateStore(source, auth)
    try:
        store.initialize()
        append(1)
        other = IncrementalConsumer(consumer.client, store, settings)
        assert other.poll_once(NOW)["checkpoint"] == 1
        assert other.poll_once(NOW)["applied"] == 0
    finally:
        store.close()


def test_daemon_sigterm_preserves_committed_checkpoint(incremental):
    import time

    consumer, store, execute, append, auth = incremental
    append(1)
    current = datetime.now(UTC).isoformat()
    execute("UPDATE incremental_changes SET updated_at=?", (current,))
    execute("UPDATE incremental_frontier SET published_at=?", (current,))
    execute("COMMIT")
    config = consumer.config.model_copy(update={"poll_seconds": 0.1})
    env = {
        **os.environ,
        **auth,
        "RP_DATA_ACCESS_CONFIG": consumer.client.config.model_dump_json(),
        "RP_INCREMENTAL_CONFIG": config.model_dump_json(),
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "jobs.feed"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10
        while checkpoint(store) != 1 and time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail("consumer exited before committing its first range")
            time.sleep(0.05)
        assert checkpoint(store) == 1
        process.terminate()
        assert process.wait(timeout=5) == 0
        output, errors = process.communicate(timeout=5)
        assert "feed.poll_completed" in output and "feed.stopped" in output
        assert not errors
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)
    assert checkpoint(store) == 1 and len(store.receipts("ticks", 1, 1)) == 1


def test_killed_process_after_commit_resumes_without_duplicate(incremental):
    """SIGKILL after durable commit, before the worker receives acknowledgement."""
    consumer, store, _, append, auth = incremental
    append(1)
    script = """
import os, time
from datetime import datetime
from jobs.common.data_access import DataClient
from jobs.common.data_access.incremental import IncrementalConfig, IncrementalConsumer, StateStore
config = IncrementalConfig.model_validate_json(os.environ['RP_INCREMENTAL_CONFIG'])
store = StateStore(config.state)
connection = store.connection
class KillPoint:
    def __getattr__(self, name):
        return getattr(connection, name)
    def commit(self):
        connection.commit()
        print('AFTER_COMMIT', flush=True)
        time.sleep(60)
apply = store.apply
def intercepted(*args):
    store.connection = KillPoint()
    return apply(*args)
store.apply = intercepted
IncrementalConsumer(DataClient.from_env(), store, config).poll_once(
    datetime.fromisoformat('2026-12-20T12:00:00+00:00'))
"""
    env = {
        **os.environ,
        **auth,
        "RP_DATA_ACCESS_CONFIG": consumer.client.config.model_dump_json(),
        "RP_INCREMENTAL_CONFIG": consumer.config.model_dump_json(),
    }
    process = subprocess.Popen(
        [sys.executable, "-c", script],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=10), "worker did not reach postcommit fault point"
            assert process.stdout.readline().strip() == "AFTER_COMMIT"
        process.kill()
        assert process.wait(timeout=5) != 0
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)
    assert checkpoint(store) == 1 and len(records(store)) == 1
    assert consumer.poll_once(NOW)["applied"] == 0
    assert len(records(store)) == 1


def test_native_permission_revocation_preserves_checkpoint_and_recovers(incremental):
    from jobs.common.data_access import DataAccessError

    consumer, store, execute, append, auth = incremental
    if consumer.config.state.plugin != "postgresql":
        pytest.skip("native PostgreSQL permission drill")
    # Fixture database only; the drill runner creates and destroys this server.
    execute(
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='drill_reader') "
        "THEN CREATE ROLE drill_reader LOGIN PASSWORD 'jarvis-test-only' "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS; END IF; END $$"
    )
    execute("GRANT USAGE ON SCHEMA public TO drill_reader")
    execute("GRANT SELECT ON incremental_changes,incremental_frontier TO drill_reader")
    append(1)
    data = consumer.client.config.model_dump()
    data["sources"]["source"]["user"] = "drill_reader"
    reader = IncrementalConsumer(
        DataClient(AccessConfig.model_validate(data), env=auth), store, consumer.config
    )
    assert reader.poll_once(NOW)["applied"] == 1
    execute("REVOKE SELECT ON incremental_changes FROM drill_reader")
    append(2, revision=2)
    with pytest.raises(DataAccessError):
        reader.poll_once(NOW)
    assert checkpoint(store) == 1 and len(records(store)) == 1
    execute("GRANT SELECT ON incremental_changes TO drill_reader")
    # Commit the source-owner repair before the independent consumer connection.
    append(3, revision=3)
    assert reader.poll_once(NOW)["checkpoint"] == 3
    assert len(records(store)) == 1


def test_real_unavailable_database_endpoint_does_not_acknowledge(incremental):
    import socket

    from jobs.common.data_access import DataAccessError

    consumer, store, _, append, auth = incremental
    if consumer.config.state.plugin != "postgresql":
        pytest.skip("native PostgreSQL connectivity drill")
    append(1)
    assert consumer.poll_once(NOW)["checkpoint"] == 1
    append(2, revision=2)
    # A bound, non-listening loopback socket gives a real connection refusal;
    # retaining the binding prevents another service from acquiring this port.
    with socket.socket() as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        data = consumer.client.config.model_dump()
        data["sources"]["source"]["port"] = unavailable.getsockname()[1]
        data["sources"]["source"]["connect_timeout_seconds"] = 1
        outage = IncrementalConsumer(
            DataClient(AccessConfig.model_validate(data), env=auth), store, consumer.config
        )
        with pytest.raises(DataAccessError):
            outage.poll_once(NOW)
    assert checkpoint(store) == 1 and len(records(store)) == 1
    assert consumer.poll_once(NOW)["checkpoint"] == 2
