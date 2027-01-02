"""Generation recovery after async gaps keeps native grants and ordering fresh."""

import asyncio
import threading
from types import SimpleNamespace

import pytest
from tornado.web import HTTPError

from jobs.common.collaboration import operations
from jobs.common.collaboration.broker import CollaborationBroker
from jobs.common.collaboration.store import CollaborationRegistry
from jobs.common.data_access import deadline
from jobs.common.workspaces import execution
from jobs.common.workspaces.execution import Workers
from jobs.common.workspaces.models import WorkspaceError
from tests.test_host.test_registry_execution import until

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def service(f, tmp_path):
    native = object.__new__(CollaborationBroker)
    native.config, native.env = f["config"], f["controller_env"]
    writes, owner = [], threading.get_ident()
    native.homes = SimpleNamespace(ensure=lambda *_: (tmp_path, False))

    def initialize(doc, home, raw):
        assert threading.get_ident() != owner
        writes.append(doc.epoch)
        (home / "restored.ipynb").write_bytes(raw)

    native.initialize_generation = initialize
    return native, writes


def state(f):
    return (
        f["owner"]
        .execute("SELECT epoch,state FROM collaboration_document WHERE id=%s", (f["document"].id,))
        .fetchone()
    )


def plan(f, native, pool, *, epoch=1, recovering=False):
    body = {"action": "recover" if recovering else "restore", "epoch": epoch}
    if not recovering:
        body["snapshot"] = f["initial"]
    return pool.run(
        operations.restore_plan, native, "alice", f["document"].id, body, snapshot_live=False
    )


def test_revoked_owner_cannot_complete_after_an_await_and_recovery_rechecks_native_state(
    collaboration, tmp_path
):
    f, pool = collaboration, Workers(1, 5, "restore-revoke-test")
    native, writes = service(f, tmp_path)

    async def run():
        doc, _, raw, _ = await plan(f, native, pool)
        assert state(f) == (2, "restoring")
        # Simulate revocation while the handler awaits Hub server shutdown.
        f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username='alice'")
        f["owner"].commit()
        with pytest.raises(WorkspaceError):
            await pool.run(operations.restore_complete, native, "alice", doc.id, doc.epoch, raw)
        assert writes == [] and state(f) == (2, "restoring")
        f["owner"].execute("UPDATE workspace_user SET enabled=TRUE WHERE username='alice'")
        f["owner"].commit()
        doc, _, raw, _ = await plan(f, native, pool, epoch=2, recovering=True)
        await pool.run(operations.restore_complete, native, "alice", doc.id, doc.epoch, raw)
        assert state(f) == (2, "ready") and writes == [2]
        assert (tmp_path / "restored.ipynb").read_bytes() == f["source"]

    try:
        asyncio.run(run())
    finally:
        pool.close()


def test_stale_completion_cannot_overwrite_a_newer_native_restore_generation(
    collaboration, tmp_path
):
    f, pool = collaboration, Workers(1, 5, "restore-generation-test")
    native, writes = service(f, tmp_path)

    async def run():
        old, _, raw, _ = await plan(f, native, pool)
        await pool.run(operations.restore_complete, native, "alice", old.id, old.epoch, raw)
        new, _, replacement, _ = await plan(f, native, pool, epoch=2)
        assert state(f) == (3, "restoring")
        with pytest.raises(HTTPError) as error:
            await pool.run(operations.restore_complete, native, "alice", old.id, old.epoch, raw)
        assert error.value.status_code == 409 and writes == [2]
        await pool.run(operations.restore_complete, native, "alice", new.id, new.epoch, replacement)
        assert state(f) == (3, "ready") and writes == [2, 3]

    try:
        asyncio.run(run())
    finally:
        pool.close()


def test_cancelled_restore_keeps_capacity_and_native_generation_unready_until_recovery(
    collaboration, tmp_path
):
    f, pool = collaboration, Workers(1, 5, "restore-cancel-test")
    native, writes = service(f, tmp_path)
    entered, release = threading.Event(), threading.Event()
    initialize = native.initialize_generation

    def delayed(*args):
        entered.set()
        assert release.wait(1)
        return initialize(*args)

    async def run():
        doc, _, raw, _ = await plan(f, native, pool)
        native.initialize_generation = delayed
        task = asyncio.create_task(
            pool.run(operations.restore_complete, native, "alice", doc.id, doc.epoch, raw)
        )
        try:
            await until(entered.is_set)
            assert state(f) == (2, "restoring")
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert pool.snapshot()["admitted"] == 1
        finally:
            release.set()
        await until(lambda: pool.snapshot()["admitted"] == 0)
        assert state(f) == (2, "restoring")
        native.initialize_generation = initialize
        recovered, _, raw, _ = await plan(f, native, pool, epoch=2, recovering=True)
        await pool.run(
            operations.restore_complete, native, "alice", recovered.id, recovered.epoch, raw
        )
        assert state(f) == (2, "ready") and writes == [2, 2]

    try:
        asyncio.run(run())
    finally:
        release.set()
        pool.close()


@pytest.mark.parametrize("graceful", [False, True])
def test_shutdown_grace_preserves_real_reconciliation_fail_closed_behavior(
    collaboration, tmp_path, monkeypatch, graceful
):
    native, _ = service(collaboration, tmp_path)
    entered, removals = threading.Event(), []
    container = SimpleNamespace(
        labels={"jarvis.workspace.collaboration": "true"},
        remove=lambda **_: removals.append("removed"),
    )
    native.client = SimpleNamespace(containers=SimpleNamespace(list=lambda **_: [container]))
    original = CollaborationRegistry.__enter__

    def delayed(registry):
        entered.set()
        deadline.current().sleep(0.1)
        return original(registry)

    monkeypatch.setattr(CollaborationRegistry, "__enter__", delayed)
    pool = Workers(1, 2, "native-shutdown-test")
    monkeypatch.setattr(execution, "POOLS", {"authority": pool})

    async def run():
        task = asyncio.create_task(execution.run(native.reconcile))
        try:
            await until(entered.is_set)
            if graceful:
                await execution.drain(timeout=0.5)
            execution.close()
            if graceful:
                await task
                assert removals == []
            else:
                with pytest.raises(HTTPError) as error:
                    await task
                assert error.value.status_code == 503
                assert removals == ["removed"]
            assert pool.snapshot()["admitted"] == 0
        finally:
            pool.close()

    asyncio.run(run())
