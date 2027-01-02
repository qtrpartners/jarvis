"""Real bounded workers: scoped overload, reserved work and cancellation ownership."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from tornado.httputil import HTTPHeaders
from tornado.web import HTTPError

from jobs.common.data_access import ReadCleanupError, deadline
from jobs.common.workspaces import execution, ingress, work_limits
from jobs.common.workspaces.authentication import PAMExecutor
from jobs.common.workspaces.ingress import json_body, request_scope
from jobs.common.workspaces.work_limits import Identity, Limited, Quotas
from tests.test_host.test_registry_execution import until


def test_one_principal_cannot_fill_authority_workers_or_reserved_lanes(monkeypatch):
    async def run():
        pools = {
            lane: execution.Workers(
                4 if lane == "authority" else 1,
                2,
                lane,
                queue=4 if lane == "authority" else 0,
                quotas=Quotas(2 if lane == "authority" else 1, 8, 6, 20),
            )
            for lane in ("authority", "control", "revalidate", "maintenance")
        }
        monkeypatch.setattr(execution, "POOLS", pools)
        entered, release = [], threading.Event()

        def stalled():
            entered.append(threading.get_ident())
            assert release.wait(1)

        async def request():
            with execution.scope("alice", "workspaces"):
                return await execution.run(stalled)

        tasks = [asyncio.create_task(request()) for _ in range(2)]
        try:
            await until(lambda: len(entered) == 2)
            with execution.scope("alice", "workspaces"):
                with pytest.raises(HTTPError) as error:
                    await execution.run(lambda: "overflow")
                assert error.value.status_code == 429
                for lane in ("control", "revalidate", "maintenance"):
                    assert await execution.run(lambda: "reserved", lane=lane) == "reserved"
            with execution.scope("bob", "workspaces"):
                assert await asyncio.wait_for(execution.run(lambda: "fresh"), 0.3) == "fresh"
            assert pools["authority"].snapshot()["admitted"] == 2
        finally:
            release.set()
            await asyncio.gather(*tasks)
            for pool in pools.values():
                pool.close()

    asyncio.run(run())


def test_bounded_principal_burst_waits_without_occupying_other_principals_threads():
    async def run():
        quota = Quotas(8, 16, 12, 20)
        pool = execution.Workers(4, 2, "fair-burst", queue=16, quotas=quota, principal_workers=2)
        alice, bob = (Identity("project", "hub", name, "dashboard") for name in ("alice", "bob"))
        release, entered = threading.Event(), []

        def native(index):
            entered.append(index)
            assert release.wait(1)
            return index

        tasks = [asyncio.create_task(pool.run(native, index, identity=alice)) for index in range(8)]
        try:
            await until(lambda: pool.snapshot()["admitted"] == 8 and len(entered) == 2)
            assert pool.snapshot()["running"] == 2 and pool.snapshot()["queued"] == 6
            with pytest.raises(Limited):
                await pool.run(lambda: "ninth", identity=alice)
            assert await asyncio.wait_for(pool.run(lambda: "bob", identity=bob), 0.3) == "bob"
            tasks[2].cancel()
            with pytest.raises(asyncio.CancelledError):
                await tasks[2]
            await until(lambda: pool.snapshot()["admitted"] == 7)
            assert 2 not in entered
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            assert set(entered) == set(range(8)) - {2}
            assert not quota.active and not pool.principal_slots
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            pool.close()

    asyncio.run(run())


def test_ten_viewer_revalidation_reserve_is_finite_and_keeps_control_capacity():
    async def run():
        release = threading.Event()

        def native():
            assert release.wait(2)
            return "current"

        async def request(principal):
            with execution.scope(principal, "dashboard", lane="revalidate"):
                return await execution.run(native)

        # Three overlapping checks per live viewer plus six new asset reads.
        principals = [f"viewer-{index}" for index in range(10) for _ in range(3)]
        tasks = [asyncio.create_task(request(name)) for name in principals + ["new"] * 6]
        try:
            await until(
                lambda: (
                    "revalidate" in execution.POOLS
                    and execution.POOLS["revalidate"].snapshot()["admitted"] == 36
                    and execution.POOLS["revalidate"].snapshot()["running"] == 4
                )
            )
            pool = execution.POOLS["revalidate"]
            assert pool.snapshot()["queued"] == 32
            with execution.scope("overflow", "dashboard", lane="revalidate"):
                with pytest.raises(HTTPError) as error:
                    await execution.run(lambda: "late")
                assert error.value.status_code == 503
            with execution.scope("owner", "dashboard"):
                assert await execution.run(lambda: "stopped", lane="control") == "stopped"
                assert await execution.run(lambda: "cleaned", lane="maintenance") == "cleaned"
            assert pool.snapshot()["admitted"] == 36
            release.set()
            assert await asyncio.gather(*tasks) == ["current"] * 36
            assert not pool.quotas.active and not pool.principal_slots
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(run())


def test_native_asset_revalidation_burst_is_bounded_and_preserves_peers():
    async def run():
        with execution.scope("viewer", "dashboard", lane="revalidate"):
            assert await execution.run(lambda: "ready") == "ready"
            pool = execution.POOLS["revalidate"]
            assert not pool.quotas.active
            pool.quotas.buckets.clear()
            now = [0]
            pool.quotas.clock = lambda: now[0]
            # Freeze refill time: native bundles exceed 130 assets, and every
            # request still performs fresh identity/native permission checks.
            for _ in range(640):
                assert await execution.run(lambda: "fresh") == "fresh"
            with pytest.raises(HTTPError) as error:
                await execution.run(lambda: "overflow")
            assert error.value.status_code == 429
            now[0] = 1
            for _ in range(80):
                assert await execution.run(lambda: "refilled") == "refilled"
            with pytest.raises(HTTPError) as error:
                await execution.run(lambda: "refill overflow")
            assert error.value.status_code == 429
            assert await execution.run(lambda: "stopped", lane="control") == "stopped"
        with execution.scope("peer", "dashboard", lane="revalidate"):
            assert await execution.run(lambda: "peer") == "peer"
        assert pool.snapshot()["admitted"] == 0 and not pool.quotas.active

    asyncio.run(run())


def test_revalidation_browser_waiters_are_finite_and_leave_peer_threads():
    async def run():
        release = threading.Event()

        async def request():
            with execution.scope("browser", "dashboard", lane="revalidate"):
                return await execution.run(lambda: release.wait(2))

        tasks = [asyncio.create_task(request()) for _ in range(18)]
        try:
            await until(
                lambda: (
                    "revalidate" in execution.POOLS
                    and execution.POOLS["revalidate"].snapshot()["admitted"] == 18
                    and execution.POOLS["revalidate"].snapshot()["running"] == 2
                )
            )
            with execution.scope("browser", "dashboard", lane="revalidate"):
                with pytest.raises(HTTPError) as error:
                    await execution.run(lambda: "overflow")
                assert error.value.status_code == 429
            with execution.scope("peer", "dashboard", lane="revalidate"):
                assert await asyncio.wait_for(execution.run(lambda: "peer"), 0.3) == "peer"
            assert execution.POOLS["revalidate"].snapshot()["running"] == 2
            release.set()
            assert all(await asyncio.gather(*tasks))
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(run())


def test_project_and_service_bounds_do_not_merge_unrelated_realms():
    quota = Quotas(2, 3, 2, 20)
    alice = Identity("project_a", "hub", "alice", "dashboard")
    bob = Identity("project_a", "hub", "bob", "dashboard")
    a = quota.admit(alice)
    b = quota.admit(alice)
    with pytest.raises(Limited, match="concurrency"):
        quota.admit(bob)
    c = quota.admit(Identity("project_a", "hub", "bob", "workspace"))
    with pytest.raises(Limited, match="concurrency"):
        quota.admit(Identity("project_a", "hub", "charlie", "collaboration"))
    d = quota.admit(Identity("project_b", "hub", "alice", "dashboard"))
    for keys in (a, b, c, d):
        quota.release(keys)
    assert not quota.active


@pytest.mark.parametrize("burst", [2, 8])
def test_rate_window_and_cardinality_do_not_reset_depleted_or_active_keys(burst):
    now = [0.0]
    quota = Quotas(2, 20, 20, 1, clock=lambda: now[0], burst_seconds=burst)
    quota.maximum = 4
    alice = Identity("project", "hub", "alice", "dashboard")
    bob = Identity("project", "hub", "bob", "dashboard")
    charlie = Identity("project", "hub", "charlie", "dashboard")
    for _ in range(burst):
        quota.release(quota.admit(alice))
    with pytest.raises(Limited, match="rate"):
        quota.admit(alice)
    b = quota.admit(bob)
    with pytest.raises(Limited, match="identity budget"):
        quota.admit(charlie)
    assert len(quota.buckets) == 4
    if burst == 8:
        now[0] = 3
        with pytest.raises(Limited, match="identity budget"):
            quota.admit(charlie)
    now[0] = burst + 1
    c = quota.admit(charlie)
    assert quota.active[b[0]] == 1 and len(quota.buckets) <= quota.maximum
    quota.release(b)
    quota.release(c)
    quota.release(quota.admit(alice))


@pytest.mark.parametrize("mode", ["cancel", "unknown_cleanup"])
def test_cancelled_or_unresolved_native_work_retains_principal_capacity(mode):
    async def run():
        quota = Quotas(1, 4, 4, 20)
        pool = execution.Workers(2, 2, "abandoned-scoped", quotas=quota)
        alice = Identity("project", "hub", "alice", "dashboard")
        bob = Identity("project", "hub", "bob", "dashboard")
        entered, release = threading.Event(), threading.Event()

        def native():
            entered.set()
            assert release.wait(1)
            if mode == "unknown_cleanup":
                deadline.current().unresolved()
                raise ReadCleanupError("synthetic cleanup")

        task = asyncio.create_task(pool.run(native, identity=alice))
        try:
            await until(entered.is_set)
            if mode == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                release.set()
                with pytest.raises(execution.Unavailable):
                    await task
            with pytest.raises(Limited):
                await pool.run(lambda: "same principal", identity=alice)
            assert await pool.run(lambda: "other principal", identity=bob) == "other principal"
            release.set()
            await until(lambda: pool.snapshot()["running"] == 0)
            if mode == "cancel":
                assert await pool.run(lambda: "recovered", identity=alice) == "recovered"
            else:
                assert pool.snapshot()["unresolved"] == 1
                assert quota.active[quota.keys(alice)[0]] == 1
        finally:
            release.set()
            pool.close()

    asyncio.run(run())


def test_only_bounded_validated_cleanup_action_selects_control_capacity():
    async def run():
        headers = HTTPHeaders({"Content-Type": "application/json", "X-Authority-Lane": "control"})
        handler = SimpleNamespace(
            current_user=SimpleNamespace(name="alice"),
            request=SimpleNamespace(headers=headers, body=b'{"action":"start"}'),
        )
        handler.get_json_body = lambda: json.loads(handler.request.body)

        @request_scope("dashboard")
        async def endpoint(value):
            assert work_limits.ACTIVE.get().principal == "alice"
            json_body(value, 1024)
            return work_limits.ACTIVE.get().lane

        assert await endpoint(handler) == "authority"
        handler.request.body = b'{"action":"stop"}'
        assert await endpoint(handler) == "control"
        assert work_limits.ACTIVE.get() is None
        handler.request.body = b'{"action":[]}'
        with pytest.raises(HTTPError) as error:
            await endpoint(handler)
        assert error.value.status_code == 400

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "timeout"])
def test_abandoned_login_does_not_release_capacity_before_real_credential_work_exits(mode):
    async def run():
        gate = work_limits.LoginAdmission(count=1, timeout=0.04 if mode == "timeout" else 1)
        native = ThreadPoolExecutor(1)
        entered, release = threading.Event(), threading.Event()
        published = []
        identity = Identity("project", "hub", "alice", "authentication")

        def blocked():
            entered.set()
            assert release.wait(1)
            return "late login"

        async def request():
            published.append(
                await gate.run(lambda: asyncio.wrap_future(native.submit(blocked)), identity)
            )

        task = asyncio.create_task(request())
        try:
            await until(entered.is_set)
            if mode == "cancel":
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                with pytest.raises(TimeoutError):
                    await task
            with pytest.raises(Limited):
                await gate.run(lambda: asyncio.sleep(0), identity)
            assert len(gate.futures) == 1
            release.set()
            await until(lambda: not gate.futures)
            assert published == []
            assert (
                await gate.run(lambda: asyncio.sleep(0, result="fresh login"), identity)
                == "fresh login"
            )
        finally:
            release.set()
            native.shutdown(wait=True)

    asyncio.run(run())


def test_maintained_pam_work_has_finite_admission_and_separate_cleanup_capacity():
    pool = PAMExecutor()
    main = threading.get_ident()
    entered, release = [], threading.Event()

    class HubUser:
        @property
        def name(self):
            assert threading.get_ident() == main, "live Hub ORM crossed the PAM boundary"
            return "alice"

    def authenticate(auth, handler, data):
        assert threading.get_ident() != main
        entered.append(data["username"])
        assert release.wait(1)
        return data["username"]

    def post_spawn_stop(auth, user, spawner):
        assert threading.get_ident() != main
        assert spawner is None
        return user.name

    futures = []
    try:
        for name in ("alice", "alice", "bob", "bob"):
            futures.append(pool.submit(authenticate, None, None, {"username": name}))
        with pytest.raises(HTTPError) as error:
            pool.submit(authenticate, None, None, {"username": "charlie"})
        assert error.value.status_code == 429
        assert pool.submit(post_spawn_stop, None, HubUser(), object()).result(timeout=1) == "alice"
        assert sum(pool.normal.quotas.active.values()) == 12
        release.set()
        assert [future.result(timeout=1) for future in futures] == ["alice", "alice", "bob", "bob"]
    finally:
        release.set()
        pool.shutdown(wait=True)


def test_malformed_large_json_is_charged_before_decode_and_cannot_starve_small_control(monkeypatch):
    calls = []
    original = ingress.decode_json

    def decoder(raw):
        calls.append(len(raw))
        return original(raw)

    monkeypatch.setattr(ingress, "decode_json", decoder)
    handler = SimpleNamespace(
        request=SimpleNamespace(
            headers=HTTPHeaders({"Content-Type": "application/json"}),
            body=b"x" * 8193,
        )
    )
    with execution.scope("alice", "collaboration"):
        for _ in range(4):
            with pytest.raises(HTTPError) as error:
                json_body(handler, 4_100_000)
            assert error.value.status_code == 400
        with pytest.raises(HTTPError) as error:
            json_body(handler, 4_100_000)
        assert error.value.status_code == 429 and calls == [8193] * 4
        handler.request.body = b'{"action":"stop"}'
        assert json_body(handler, 8192) == {"action": "stop"}
        assert work_limits.ACTIVE.get().lane == "control"
    with execution.scope("bob", "collaboration"):
        handler.request.body = b"x" * 8193
        with pytest.raises(HTTPError) as error:
            json_body(handler, 4_100_000)
        assert error.value.status_code == 400
    assert all(not quota.active for quota in work_limits.INPUT.values())


def test_shutdown_rejects_new_lanes_and_login_before_their_lazy_pools_exist(monkeypatch):
    monkeypatch.setattr(execution, "POOLS", {})
    monkeypatch.setattr(execution, "LOGIN", None)

    async def run():
        await execution.drain(timeout=0.01)
        for lane in execution.LIMITS:
            with pytest.raises(HTTPError) as error:
                await execution.run(lambda: "late work", lane=lane)
            assert error.value.status_code == 503
        with pytest.raises(HTTPError) as error:
            await execution.authenticate(lambda: asyncio.sleep(0))
        assert error.value.status_code == 503
        assert execution.POOLS == {} and execution.LOGIN is None

    asyncio.run(run())
