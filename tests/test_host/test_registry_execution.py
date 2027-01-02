"""Real bounded threads: responsiveness, overload, cancellation and isolation."""

import asyncio
import statistics
import threading
import time
from contextvars import ContextVar

import pytest
from tornado.web import HTTPError

from jobs.common.data_access import ReadCleanupError, deadline
from jobs.common.data_access.connection_scope import ACTIVE
from jobs.common.workspaces import execution


async def until(predicate, timeout=2):
    end = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < end, "bounded worker did not drain"
        await asyncio.sleep(0.005)


def test_slow_native_operations_overlap_while_the_event_loop_keeps_progressing(record_property):
    async def run():
        main = threading.get_ident()
        pool = execution.Workers(2, 2, "responsive-test")
        ownership, delays = [], []

        def native():
            owner = threading.get_ident()
            assert owner != main
            ownership.append(("create", owner))
            try:
                time.sleep(0.3)  # bounded stand-in for a stalled native dependency
                ownership.append(("use", threading.get_ident()))
                return {"owner": owner}
            finally:
                ownership.append(("close", threading.get_ident()))

        async def heartbeat():
            for _ in range(25):
                started = time.monotonic()
                await asyncio.sleep(0.005)
                delays.append(time.monotonic() - started)

        try:
            started = time.monotonic()
            results = await asyncio.gather(pool.run(native), pool.run(native), heartbeat())
            elapsed = time.monotonic() - started
            assert len({results[0]["owner"], results[1]["owner"]}) == 2
            assert all(
                sum(t == owner for _, t in ownership) == 3
                for owner in {results[0]["owner"], results[1]["owner"]}
            )
            p95 = statistics.quantiles(delays, n=20)[18]
            record_property("event_loop_p95_seconds", p95)
            record_property("native_pair_elapsed_seconds", elapsed)
            assert p95 < 0.15 and max(delays) < 0.25
            assert pool.snapshot()["admitted"] == 0
        finally:
            pool.close()

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "timeout"])
def test_abandoned_request_holds_capacity_until_actual_worker_exit_and_discards_late_value(mode):
    async def run():
        pool = execution.Workers(1, 0.08 if mode == "timeout" else 2, "abandoned-test")
        entered, release = threading.Event(), threading.Event()
        published = []

        def delayed():
            entered.set()
            assert release.wait(1)
            return "late"

        async def request():
            published.append(await pool.run(delayed))

        task = asyncio.create_task(request())
        try:
            await until(entered.is_set)
            if mode == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                with pytest.raises(execution.Unavailable):
                    await task
            assert pool.snapshot()["running"] == pool.snapshot()["admitted"] == 1
            with pytest.raises(execution.Busy):
                await pool.run(lambda: "must not enqueue")
            assert pool.snapshot()["queued"] == 0
            release.set()
            await until(lambda: pool.snapshot()["admitted"] == 0)
            assert published == []
            assert await pool.run(lambda: "fresh") == "fresh"
        finally:
            release.set()
            await until(lambda: pool.snapshot()["running"] == 0)
            pool.close()

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "timeout"])
def test_expired_queued_operation_never_starts_a_late_mutation(mode):
    async def run():
        pool = execution.Workers(1, 2, "queued-test", queue=1)
        release = threading.Event()
        entered = threading.Event()

        def slow():
            entered.set()
            assert release.wait(1)

        blocker = asyncio.create_task(pool.run(slow))
        calls = []
        try:
            await until(entered.is_set)
            task = asyncio.create_task(pool.run(lambda: calls.append("mutation"), timeout=0.05))
            await until(lambda: pool.snapshot()["queued"] == 1)
            if mode == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                with pytest.raises(execution.Unavailable):
                    await task
            assert pool.snapshot()["admitted"] == 2
            assert pool.snapshot()["queued"] == 1
            with pytest.raises(execution.Busy):
                await pool.run(lambda: calls.append("overflow"))
            release.set()
            await until(lambda: pool.snapshot()["admitted"] == 0)
            assert calls == []
            assert await pool.run(lambda: "recovered") == "recovered"
        finally:
            release.set()
            await blocker
            pool.close()

    asyncio.run(run())


def test_browser_authorization_burst_has_a_finite_queue_and_fixed_threads():
    async def run():
        pool = execution.Workers(4, 2, "browser-burst-test", queue=16)
        release = threading.Event()
        owners = set()

        def native():
            with pool.lock:
                owners.add(threading.get_ident())
            assert release.wait(1)
            return "authorized"

        tasks = [asyncio.create_task(pool.run(native)) for _ in range(20)]
        try:
            await until(lambda: pool.snapshot()["admitted"] == 20)
            await until(lambda: pool.snapshot()["running"] == 4)
            assert pool.snapshot()["queued"] == 16
            with pytest.raises(execution.Busy):
                await pool.run(lambda: "overflow")
            release.set()
            assert await asyncio.gather(*tasks) == ["authorized"] * 20
            assert len(owners) == 4
            assert pool.snapshot()["admitted"] == 0
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            pool.close()

    asyncio.run(run())


def test_cancellation_interrupts_native_deadline_without_a_background_timer():
    async def run():
        pool = execution.Workers(1, 2, "cooperative-test")
        entered = threading.Event()

        def native():
            entered.set()
            deadline.current().sleep(1)

        task = asyncio.create_task(pool.run(native))
        try:
            await until(entered.is_set)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            await until(lambda: pool.snapshot()["admitted"] == 0, timeout=0.5)
        finally:
            pool.close()

    asyncio.run(run())


def test_unverified_native_cleanup_quarantines_capacity():
    async def run():
        pool = execution.Workers(1, 1, "unknown-cleanup-test")

        def native():
            deadline.current().unresolved()
            raise ReadCleanupError("synthetic unknown cleanup")

        try:
            with pytest.raises(execution.Unavailable):
                await pool.run(native)
            assert pool.snapshot() == {
                "admitted": 1,
                "running": 0,
                "queued": 0,
                "rejected": 0,
                "unresolved": 1,
            }
            with pytest.raises(execution.Busy):
                await pool.run(lambda: None)
        finally:
            pool.close()

    asyncio.run(run())


def test_worker_copies_trace_context_but_never_borrows_the_hub_threads_connection_pool():
    async def run():
        trace = ContextVar("registry-test-trace")
        trace.set("safe-correlation")
        hub_pool = object()
        token = ACTIVE.set(hub_pool)
        pool = execution.Workers(1, 1, "context-test")
        try:

            def native():
                assert ACTIVE.get() is None
                assert deadline.current() is not None
                return trace.get()

            assert await pool.run(native) == "safe-correlation"
            assert ACTIVE.get() is hub_pool
        finally:
            ACTIVE.reset(token)
            pool.close()

    asyncio.run(run())


def test_saturated_authority_lane_does_not_queue_or_block_control_work(monkeypatch):
    async def run():
        authority = execution.Workers(1, 1, "authority-test")
        control = execution.Workers(1, 1, "control-test")
        monkeypatch.setattr(execution, "POOLS", {"authority": authority, "control": control})
        entered, release = threading.Event(), threading.Event()

        def slow():
            entered.set()
            assert release.wait(1)

        task = asyncio.create_task(execution.run(slow))
        try:
            await until(entered.is_set)
            with pytest.raises(HTTPError) as error:
                await execution.run(lambda: "must not enqueue")
            assert error.value.status_code == 503
            assert isinstance(error.value, execution.NotAdmitted)
            assert await execution.run(lambda: "revoked", lane="control") == "revoked"
            assert authority.snapshot()["admitted"] == 1
            assert authority.snapshot()["rejected"] == 1
        finally:
            release.set()
            await task
            authority.close()
            control.close()

    asyncio.run(run())


def test_busy_exception_from_admitted_native_work_never_proves_rejected_admission(monkeypatch):
    async def run():
        pool = execution.Workers(1, 1, "native-busy-test")
        monkeypatch.setattr(execution, "POOLS", {"authority": pool})
        effects = []

        def native():
            effects.append("operation entered")
            raise execution.Busy("native operation cannot establish its outcome")

        try:
            with pytest.raises(HTTPError) as error:
                await execution.run(native)
            assert error.value.status_code == 503
            assert not isinstance(error.value, execution.NotAdmitted)
            assert effects == ["operation entered"]
            assert pool.snapshot()["admitted"] == 0
        finally:
            pool.close()

    asyncio.run(run())


def test_orderly_shutdown_drains_healthy_reconciliation_before_signalling(monkeypatch):
    async def run():
        pool = execution.Workers(1, 2, "shutdown-drain-test")
        monkeypatch.setattr(execution, "POOLS", {"authority": pool})
        entered = threading.Event()
        removals = []

        def reconcile():
            entered.set()
            try:
                deadline.current().sleep(0.1)
                return "existing-session-preserved"
            except Exception:
                # Native brokers remove owned containers on authority failure.
                removals.append("fail-closed-removal")
                raise

        task = asyncio.create_task(execution.run(reconcile))
        try:
            await until(entered.is_set)
            await execution.drain(timeout=0.5)
            with pytest.raises(HTTPError) as error:
                await execution.run(lambda: "new admission")
            assert error.value.status_code == 503
            execution.close()
            assert await task == "existing-session-preserved"
            assert removals == [] and pool.snapshot()["admitted"] == 0
        finally:
            pool.close()

    asyncio.run(run())


def test_shutdown_grace_is_bounded_and_unresponsive_work_is_still_cancelled(monkeypatch):
    async def run():
        pool = execution.Workers(1, 2, "shutdown-bound-test")
        monkeypatch.setattr(execution, "POOLS", {"authority": pool})
        entered = threading.Event()

        def stalled():
            entered.set()
            deadline.current().sleep(1)

        task = asyncio.create_task(execution.run(stalled))
        try:
            await until(entered.is_set)
            started = time.monotonic()
            await execution.drain(timeout=0.03)
            assert time.monotonic() - started < 0.3
            assert pool.snapshot()["admitted"] == 1
            execution.close()
            with pytest.raises(HTTPError) as error:
                await task
            assert error.value.status_code == 503
            assert not isinstance(error.value, execution.NotAdmitted)
            await until(lambda: pool.snapshot()["admitted"] == 0)
        finally:
            pool.close()

    asyncio.run(run())
