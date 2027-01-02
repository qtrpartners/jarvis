"""Native lifecycle faults and end-to-end evidence, without production services."""

from __future__ import annotations

import select
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager, suppress

import psycopg
import pytest

from jobs.common.data_access import (
    AccessConfig,
    DataClient,
    Query,
    QueryCancelled,
    QueryTimeout,
)
from jobs.common.data_access.adapters import PostgreSQLAdapter, SQLiteAdapter
from jobs.common.data_access.contracts import validation_session
from jobs.common.data_access.models import ReadCleanupError
from tests.test_data_access.test_conformance import client as client


@contextmanager
def server(handler):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    listener.settimeout(0.02)
    stopped = threading.Event()
    children = []

    def run():
        while not stopped.is_set():
            try:
                peer, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return

            def handle(peer=peer):
                with peer:
                    peer.settimeout(0.5)
                    with suppress(OSError):
                        handler(peer, stopped)

            thread = threading.Thread(target=handle)
            children.append(thread)
            thread.start()

    worker = threading.Thread(target=run)
    worker.start()
    try:
        yield listener.getsockname()[1]
    finally:
        stopped.set()
        listener.close()
        worker.join(timeout=1)
        for thread in children:
            thread.join(timeout=1)
        assert not worker.is_alive() and not any(thread.is_alive() for thread in children)


def config(source: dict) -> AccessConfig:
    return AccessConfig.model_validate(
        {
            "sources": {"local": source},
            "datasets": {
                "fixture": {
                    "source": "local",
                    "table": "items",
                    "revision": "v1",
                    "order_by": ["id"],
                    "columns": {"id": {"physical": "id", "dtype": "int64"}},
                }
            },
        }
    )


@pytest.mark.parametrize("tls", [False, True])
def test_stalled_authentication_or_tls_is_bounded_before_a_stream_exists(tls, record_property):
    entered = threading.Event()

    def stall(peer, stopped):
        peer.recv(8)
        entered.set()
        if tls:
            peer.sendall(b"S")
        stopped.wait(2)

    with server(stall) as port:
        source = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": port,
            "database": "jarvis_test",
            "user": "postgres",
            "credential_env": "AUTH",
            "sslmode": "verify-full" if tls else "disable",
            **({"sslrootcert": "system"} if tls else {}),
        }
        reader = DataClient(
            config(source), env={"RP_ENV": "dev", "AUTH": '{"password":"synthetic"}'}
        )
        started = time.monotonic()
        with pytest.raises(QueryTimeout), validation_session() as reads:
            reader.read(Query(dataset="fixture", timeout_seconds=0.2))
        assert entered.is_set()
        elapsed = time.monotonic() - started
        record_property("read_elapsed_seconds", elapsed)
        assert elapsed < 0.7
        assert reads and reads[0]["completed"] is False


def test_encrypted_client_key_cannot_prompt_on_open_stdin(tmp_path):
    import os

    executable = shutil.which("openssl")
    assert executable, "native TLS fault qualification requires OpenSSL fixture generation"
    key, certificate = tmp_path / "client.key", tmp_path / "client.crt"
    subprocess.run(
        [
            executable,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
            "-days",
            "1",
            "-passout",
            "pass:jarvis-test-only",
            "-subj",
            "/CN=deadline-fixture",
        ],
        check=True,
        timeout=10,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    entered = threading.Event()

    def tls(peer, stopped):
        peer.recv(8)
        entered.set()
        peer.sendall(b"S")
        stopped.wait(3)

    with server(tls) as port:
        script = """import sys
from jobs.common.data_access import DataAccessError, Query
from tests.test_data_access.test_deadlines import config
from jobs.common.data_access import DataClient
reader=DataClient(config({'plugin':'postgresql','host':'127.0.0.1',
    'port':int(sys.argv[1]),'database':'jarvis_test','user':'postgres',
    'credential_env':'AUTH','sslmode':'verify-full','sslrootcert':'system'}),
    env={'RP_ENV':'dev','AUTH':'{\"password\":\"synthetic\"}'})
try:
    reader.read(Query(dataset='fixture',timeout_seconds=0.2))
except DataAccessError:
    print('bounded')
else:
    raise AssertionError('unexpected TLS success')
"""
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(port)],
            env=dict(os.environ, PGSSLCERT=str(certificate), PGSSLKEY=str(key)),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            # wait(), unlike communicate(), deliberately leaves stdin open.
            # A native passphrase prompt must not be able to consume it forever.
            process.wait(timeout=3)
            output, errors = process.communicate(timeout=1)
            assert process.returncode == 0 and output.strip() == b"bounded"
            assert b"Enter PEM pass phrase" not in errors
            assert entered.is_set(), "fault must reach actual libpq TLS setup"
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=1)


def test_delayed_connect_reproduces_the_old_probe_without_accepting_a_late_result(
    client, record_property
):
    source = client.config.sources["primary"]
    if source.plugin != "postgresql":
        pytest.skip("real PostgreSQL startup proxy")

    def proxy(peer, stopped):
        with socket.create_connection((source.host, source.port), timeout=0.5) as upstream:
            if stopped.wait(0.15):
                return
            while not stopped.is_set():
                readable, _, _ = select.select([peer, upstream], [], [], 0.01)
                for connection in readable:
                    data = connection.recv(65536)
                    if not data:
                        return
                    (upstream if connection is peer else peer).sendall(data)

    with server(proxy) as port:
        started = time.monotonic()
        with psycopg.connect(
            host="127.0.0.1",
            port=port,
            dbname="jarvis_test",
            user=source.user,
            password="jarvis-test-only",
            sslmode="disable",
            connect_timeout=2,
        ) as old_connection:
            assert old_connection.execute("SELECT 1").fetchone() == (1,)
        elapsed = time.monotonic() - started
        record_property("legacy_connect_elapsed_seconds", elapsed)
        assert elapsed >= 0.15
        document = client.config.model_dump()
        document["sources"]["primary"]["port"] = port
        bounded = DataClient(AccessConfig.model_validate(document), env=client._env)
        started = time.monotonic()
        with pytest.raises(QueryTimeout):
            bounded.read(Query(dataset="prices", timeout_seconds=0.02))
        elapsed = time.monotonic() - started
        record_property("read_elapsed_seconds", elapsed)
        assert elapsed < 0.15


def test_retry_backoff_cannot_restart_or_outlive_the_read_budget(tmp_path):
    attempts = []

    class Failing(PostgreSQLAdapter):
        def connect(self, source, env):
            attempts.append(time.monotonic())
            raise psycopg.errors.ConnectionFailure("synthetic-sensitive-message")

    reader = DataClient(
        config({"plugin": "fault", "connect_attempts": 3}), plugins={"fault": Failing}
    )
    started = time.monotonic()
    with pytest.raises(QueryTimeout) as error:
        reader.read(Query(dataset="fixture", timeout_seconds=0.15))
    assert len(attempts) == 2
    assert time.monotonic() - started < 0.5
    assert "synthetic-sensitive" not in str(error.value)


def test_window_partitions_share_one_budget_and_never_publish_partial_success(monkeypatch):
    from datetime import date

    import pyarrow as pa

    from jobs.common.data_access import deadline

    reader = DataClient(config({"plugin": "sqlite", "path": "unused.sqlite"}))
    attempts = []

    def partition(*args, **kwargs):
        attempts.append(True)
        with deadline.scope(30) as budget:
            budget.sleep(0.08)
        return pa.table({"id": [len(attempts)]}), {"completed": True}

    monkeypatch.setattr(reader, "read_partition", partition)
    started = time.monotonic()
    with pytest.raises(QueryTimeout), validation_session() as reads:
        reader.read_window("fixture", date(2026, 1, 1), date(2026, 1, 4), timeout_seconds=0.2)
    assert len(attempts) == 2
    assert time.monotonic() - started < 0.5
    assert len(reads) == 1 and reads[0]["completed"] is False


def test_query_and_fetch_interrupts_leave_no_active_postgres_work(client, record_property):
    source = client.config.sources["primary"]
    if source.plugin != "postgresql":
        pytest.skip("real PostgreSQL backend cancellation")

    class Slow(PostgreSQLAdapter):
        def table(self, dataset):
            return super().table(dataset) + ", LATERAL (SELECT pg_sleep(2)) AS owned_delay"

    reader = DataClient(client.config, env=client._env, plugins={"postgresql": Slow})
    started = time.monotonic()
    with pytest.raises(QueryTimeout), validation_session() as reads:
        reader.read(Query(dataset="prices", timeout_seconds=0.2, batch_size=1))
    elapsed = time.monotonic() - started
    record_property("read_elapsed_seconds", elapsed)
    assert elapsed < 0.7
    assert not reads[0]["completed"]
    with psycopg.connect(
        host=source.host,
        port=source.port,
        dbname=source.database,
        user="postgres",
        password="jarvis-test-only",
    ) as owner:
        assert owner.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE pid<>pg_backend_pid() "
            "AND state='active' AND query LIKE '%%pg_sleep(2)%%'"
        ).fetchone() == (0,)
    assert client.read(Query(dataset="prices"))[0].num_rows == 4


def test_native_sqlite_work_is_interrupted_without_a_timer_thread(tmp_path):
    import sqlite3

    path = tmp_path / "source.sqlite"
    with sqlite3.connect(path) as owner:
        owner.execute(
            "CREATE VIEW items AS WITH RECURSIVE n(id) AS "
            "(SELECT 1 UNION ALL SELECT id+1 FROM n WHERE id<100000000) SELECT id FROM n"
        )
    reader = DataClient(config({"plugin": "sqlite", "path": str(path)}))
    threads = {thread.ident for thread in threading.enumerate()}
    started = time.monotonic()
    with pytest.raises(QueryTimeout):
        reader.read(Query(dataset="fixture", timeout_seconds=0.05))
    assert time.monotonic() - started < 0.4
    assert {thread.ident for thread in threading.enumerate()} <= threads


def test_sqlite_lock_wait_uses_the_remaining_budget(tmp_path):
    import sqlite3

    path = tmp_path / "locked.sqlite"
    with sqlite3.connect(path) as setup:
        setup.execute("CREATE TABLE items (id INTEGER)")
        setup.execute("INSERT INTO items VALUES (1)")
    owner = sqlite3.connect(path)
    owner.execute("BEGIN EXCLUSIVE")
    try:
        reader = DataClient(config({"plugin": "sqlite", "path": str(path)}))
        started = time.monotonic()
        with pytest.raises(QueryTimeout) as error:
            reader.read(Query(dataset="fixture", timeout_seconds=0.1))
        assert "sensitive" not in str(error.value)
        assert time.monotonic() - started < 0.5
    finally:
        owner.rollback()
        owner.close()


def test_cancelled_before_authority_does_not_connect(client, monkeypatch):
    event = threading.Event()
    event.set()
    monkeypatch.setattr(client, "_connect", lambda *_: pytest.fail("cancelled request connected"))
    with pytest.raises(QueryCancelled):
        client.read(Query(dataset="prices"), cancel_event=event)


def test_total_and_query_timing_are_distinct_and_cleanup_is_recorded(client):
    _, metadata = client.read(Query(dataset="prices"))
    assert metadata["timeout_scope"] == "end_to_end"
    assert metadata["total_elapsed_seconds"] >= metadata["query_elapsed_seconds"]
    assert metadata["elapsed_seconds"] >= metadata["query_elapsed_seconds"]
    assert 0 <= metadata["cleanup_elapsed_seconds"] < metadata["cleanup_reserve_seconds"]
    assert metadata["completed"]


def test_finalization_connection_uses_the_reserve_after_the_work_cutoff(client):
    from jobs.common.data_access import deadline

    source = client.config.sources["primary"]
    adapter = PostgreSQLAdapter() if source.plugin == "postgresql" else SQLiteAdapter()
    connected = False
    with pytest.raises(QueryTimeout), deadline.scope(2) as budget:
        budget.work_end = time.monotonic() - 1
        budget.fail("timeout")
        with budget.cleanup():
            connection = adapter.connect(source, client._env)
            try:
                assert connection.execute("SELECT 1").fetchone() == (1,)
                connected = True
            finally:
                deadline.close(connection)
    assert connected


def test_credential_resolution_is_not_skipped_when_a_connection_is_reused(client, monkeypatch):
    from jobs.common.data_access import adapters
    from jobs.common.data_access.connection_scope import connections

    if client.config.sources["primary"].plugin != "postgresql":
        pytest.skip("native scoped PostgreSQL connection")
    observed = []
    original = adapters._credentials

    def fresh(*args, **kwargs):
        observed.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(adapters, "_credentials", fresh)
    with connections():
        for _ in range(2):
            assert client.read(Query(dataset="prices"))[0].num_rows == 4
    assert len(observed) == 2


def test_native_cleanup_wait_is_limited_to_the_reserved_budget(client, record_property):
    if client.config.sources["primary"].plugin != "postgresql":
        pytest.skip("native PostgreSQL cleanup fault")

    class Closing(psycopg.ServerCursor):
        def close(self):
            if not self.closed:
                self.connection.execute("SELECT pg_sleep(2)")
            super().close()

    class Adapter(PostgreSQLAdapter):
        def cursor(self, connection):
            return Closing(connection, "owned_cleanup_fault")

    reader = DataClient(client.config, env=client._env, plugins={"postgresql": Adapter})
    started = time.monotonic()
    with pytest.raises(QueryTimeout), validation_session() as reads:
        reader.read(Query(dataset="prices", timeout_seconds=1))
    elapsed = time.monotonic() - started
    record_property("read_elapsed_seconds", elapsed)
    assert elapsed < 0.8
    assert reads[0]["completed"] is False
    assert reads[0]["timeout_stage"] == "cleanup"
    assert reads[0]["cleanup_verified"] is True


def test_unverified_close_holds_capacity_and_cannot_look_successful(client):
    source = client.config.sources["primary"]
    base_adapter = PostgreSQLAdapter if source.plugin == "postgresql" else SQLiteAdapter
    opened = []

    class Proxy:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def close(self):
            raise RuntimeError("synthetic-sensitive-close")

    class Adapter(base_adapter):
        def connect(self, source, env):
            connection = super().connect(source, env)
            opened.append(connection)
            return Proxy(connection)

    reader = DataClient(
        client.config, env=client._env, plugins={source.plugin: Adapter}, max_connections=1
    )
    try:
        with pytest.raises(ReadCleanupError) as error, validation_session() as reads:
            reader.read(Query(dataset="prices"))
        assert "synthetic-sensitive" not in str(error.value)
        assert not reads[0]["completed"] and not reads[0]["cleanup_verified"]
        assert reader._slots.acquire(blocking=False) is False
    finally:
        for connection in opened:
            connection.close()


def test_unqualified_plugin_is_denied_before_io(tmp_path):
    from jobs.common.data_access import CapabilityError
    from jobs.common.data_access.adapters import CAPABILITIES

    class Legacy(SQLiteAdapter):
        capabilities = CAPABILITIES

        def connect(self, *args):
            pytest.fail("unqualified plugin attempted I/O")

    reader = DataClient(config({"plugin": "legacy"}), plugins={"legacy": Legacy})
    with pytest.raises(CapabilityError, match="not qualified"):
        reader.read(Query(dataset="fixture"))
