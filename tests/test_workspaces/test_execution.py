"""Native authority faults and Hub-thread projection through bounded workers."""

import asyncio
import statistics
import threading
import time
from types import SimpleNamespace

import pytest

from jobs.common.data_access import deadline
from jobs.common.workspaces import execution, operations
from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry
from tests.test_host.test_registry_execution import until

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def service(f):
    value = object.__new__(Broker)
    value.config, value.env = f["config"], f["controller_env"]
    return value


def hub_runtime():
    pytest.importorskip("dockerspawner")
    pytest.importorskip("oauthenticator")
    from jobs.common.workspaces import hub

    return hub


def test_disabled_controller_denies_workspace_handler_and_recovers(workspace, monkeypatch):
    from tornado.web import HTTPError

    hub = hub_runtime()
    f = workspace
    monkeypatch.setattr(hub, "BROKER", service(f))
    outputs = []
    handler = SimpleNamespace(
        actor=lambda: "alice", get_argument=lambda *_: "0", finish=outputs.append
    )
    f["owner"].execute("UPDATE workspace_controller SET enabled=FALSE")
    f["owner"].commit()
    try:
        with pytest.raises(HTTPError) as error:
            asyncio.run(hub.WorkspaceHandler.get.__wrapped__(handler))
        assert error.value.status_code == 403
        assert outputs == []
    finally:
        f["owner"].execute("UPDATE workspace_controller SET enabled=TRUE")
        f["owner"].commit()
    asyncio.run(hub.WorkspaceHandler.get.__wrapped__(handler))
    assert outputs[0]["username"] == "alice"


def test_native_handler_reads_overlap_and_own_every_connection_off_loop(
    workspace, monkeypatch, record_property
):
    hub = hub_runtime()
    f, records = workspace, []
    main = threading.get_ident()
    original_user, original_close = Registry.user, Registry.__exit__
    create = Registry.__enter__

    def opened(registry):
        assert threading.get_ident() != main
        result = create(registry)
        records.append(("create", threading.get_ident(), registry.db.info.backend_pid))
        return result

    def delayed(registry, *args, **kwargs):
        assert threading.get_ident() != main
        registry.db.execute("SELECT pg_sleep(0.3)")
        records.append(("use", threading.get_ident(), registry.db.info.backend_pid))
        return original_user(registry, *args, **kwargs)

    def closed(registry, *args):
        owner, pid = threading.get_ident(), registry.db.info.backend_pid
        original_close(registry, *args)
        assert registry.state.connection.closed
        records.append(("close", owner, pid))

    monkeypatch.setattr(Registry, "__enter__", opened)
    monkeypatch.setattr(Registry, "user", delayed)
    monkeypatch.setattr(Registry, "__exit__", closed)
    monkeypatch.setattr(hub, "BROKER", service(f))

    class Human:
        name = "alice"

    monkeypatch.setattr(hub, "User", Human)

    def scope(*args, **kwargs):
        assert threading.get_ident() == main, "Hub scope/ORM state crossed a worker boundary"
        return True

    monkeypatch.setattr(hub, "has_scope", scope)

    async def run():
        latencies, outputs = [], []

        def handler():
            value = SimpleNamespace(
                current_user=Human(),
                request=SimpleNamespace(method="GET"),
                parsed_scopes={},
                db=object(),
                get_argument=lambda *_: "0",
            )
            value.actor = lambda: hub.WorkspaceHandler.actor(value)

            def finish(result):
                assert threading.get_ident() == main
                outputs.append(result)

            value.finish = finish
            return value

        async def heartbeat():
            for _ in range(20):
                started = time.monotonic()
                await asyncio.sleep(0.005)
                latencies.append(time.monotonic() - started)

        await asyncio.gather(
            hub.WorkspaceHandler.get.__wrapped__(handler()),
            hub.WorkspaceHandler.get.__wrapped__(handler()),
            heartbeat(),
        )
        assert len(outputs) == 2 and all(row["username"] == "alice" for row in outputs)
        assert {r[0] for r in records} == {"create", "use", "close"}
        pids = {r[2] for r in records}
        assert len(pids) == 2, "one batched registry connection per request"
        for pid in pids:
            assert len({row[1] for row in records if row[2] == pid}) == 1
        p95 = statistics.quantiles(latencies, n=20)[18]
        record_property("native_event_loop_p95_seconds", p95)
        record_property("connections_for_two_requests", len(pids))
        assert p95 < 0.15 and max(latencies) < 0.25

    asyncio.run(run())


def test_locked_authority_times_out_cleans_up_and_a_fresh_operation_recovers(workspace):
    f, pool = workspace, execution.Workers(1, 0.3, "native-lock-test")
    native = service(f)
    f["owner"].execute("LOCK TABLE workspace_user IN ACCESS EXCLUSIVE MODE")

    async def run():
        try:
            started = time.monotonic()
            with pytest.raises(execution.Unavailable):
                await pool.run(operations.workspace_details, native, "alice")
            assert time.monotonic() - started < 1
            await until(lambda: pool.snapshot()["admitted"] == 0)
        finally:
            # The owner belongs to the test/event-loop thread, not the worker.
            f["owner"].rollback()
        result = await pool.run(operations.workspace_details, native, "alice")
        assert result[0].username == "alice"

    try:
        asyncio.run(run())
    finally:
        pool.close()


def test_successful_intermediate_close_does_not_consume_the_finalization_reserve(workspace):
    native, pool = service(workspace), execution.Workers(1, 3, "intermediate-close-test")

    def operation():
        for index in range(2):
            with native.registry() as registry:
                assert registry.user("alice")[0].username == "alice"
            assert deadline.current().cleanup_end is None
            if index == 0:
                deadline.current().sleep(1.05)
        return "closed"

    try:
        assert asyncio.run(pool.run(operation)) == "closed"
    finally:
        pool.close()


def test_registry_guard_rejects_cross_thread_use_before_touching_or_closing_connection(workspace):
    pool = execution.Workers(1, 1, "ownership-test")
    try:
        with service(workspace).registry() as registry:

            async def run():
                with pytest.raises(WorkspaceError, match="cannot cross threads"):
                    await pool.run(lambda: registry.db.execute("SELECT 1"))

            asyncio.run(run())
            assert registry.db.execute("SELECT 1").fetchone() == (1,)
    finally:
        pool.close()


def test_control_lane_can_revoke_during_slow_authority_and_new_reads_deny(workspace, monkeypatch):
    native = service(workspace)
    authority, control = (
        execution.Workers(1, 2, "reads-test"),
        execution.Workers(1, 2, "revoke-test"),
    )
    monkeypatch.setattr(execution, "POOLS", {"authority": authority, "control": control})
    entered = threading.Event()

    def slow():
        with native.registry() as registry:
            entered.set()
            registry.db.execute("SELECT pg_sleep(0.4)")

    async def run():
        pending = asyncio.create_task(execution.run(slow))
        try:
            await until(entered.is_set)
            await execution.run(operations.revoke, native, "alice", "bob", lane="control")
            assert not pending.done()
            with pytest.raises(WorkspaceError):
                await control.run(operations.workspace_details, native, "bob")
        finally:
            await pending

    try:
        asyncio.run(run())
    finally:
        authority.close()
        control.close()


def test_stop_does_not_retire_a_replacement_admitted_during_the_hub_await(workspace, monkeypatch):
    hub = hub_runtime()
    native = service(workspace)
    with native.registry() as registry:
        old = registry.claim("alice")
    finished, outputs = [], []
    native.finish = lambda *args, **kwargs: finished.append(args)
    monkeypatch.setattr(hub, "BROKER", native)
    spawner = SimpleNamespace(workspace_session=old["id"], pending=False)
    own = SimpleNamespace(spawners={"": spawner}, spawner=spawner)
    handler = SimpleNamespace(
        actor=lambda: "alice",
        users={"alice": own},
        request=SimpleNamespace(
            body=b'{"action":"stop"}', headers={"Content-Type": "application/json"}
        ),
        get_json_body=lambda: {"action": "stop"},
        finish=outputs.append,
    )
    replacement = []

    async def stop(user):
        assert user is own
        # Another valid controller replaces the stopped generation while the
        # Hub awaits. Its fresh native claim must survive this old request.
        with native.registry() as registry:
            registry.update(old["id"], status="stopped")
            replacement.append(registry.claim("alice"))
        spawner.workspace_session = replacement[0]["id"]
        await asyncio.sleep(0)

    handler.stop_single_user = stop
    from tornado.web import HTTPError

    with pytest.raises(HTTPError) as error:
        asyncio.run(hub.WorkspaceHandler.post.__wrapped__(handler))
    assert error.value.status_code == 409 and not finished and not outputs
    with native.registry() as registry:
        assert [row["id"] for row in registry.sessions()] == [replacement[0]["id"]]
