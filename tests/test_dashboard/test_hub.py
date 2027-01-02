"""A slow maintained Hub spawn must finish before exposing the app route."""

import asyncio
import threading
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from tornado import web

from jobs.common.dashboard import hub


def test_scope_sync_moves_only_native_reads_off_the_hub_event_loop(monkeypatch):
    async def run():
        main = threading.get_ident()
        gate = threading.Event()

        def native():
            assert threading.get_ident() != main
            assert gate.wait(1)
            return [("app", "alice", False)]

        applied = []

        def apply(db, users, records):
            assert threading.get_ident() == main
            applied.extend(records)

        monkeypatch.setattr(hub, "synchronization_records", native)
        monkeypatch.setattr(hub, "apply_synchronization", apply)

        async def responsive():
            await asyncio.sleep(0)
            gate.set()

        await asyncio.gather(hub.synchronize(None, None), responsive())
        assert applied == [("app", "alice", False)]

    asyncio.run(run())


def test_native_authorization_overlaps_without_moving_hub_scope_state_to_threads(monkeypatch):
    async def run():
        event_loop_thread = threading.get_ident()
        barrier = threading.Barrier(2, timeout=2)
        native_calls, scope_calls = [], []

        class Human:
            name = "alice"

        monkeypatch.setattr(hub, "User", Human)
        binding = {"viewer": "alice", "account": "app_alice"}

        def native(identifier, sid):
            assert threading.get_ident() != event_loop_thread
            native_calls.append((identifier, sid))
            barrier.wait()
            return binding.copy()

        def scope(*args, **kwargs):
            assert threading.get_ident() == event_loop_thread
            scope_calls.append(args[0])
            return True

        monkeypatch.setattr(hub, "authorize_native", native)
        monkeypatch.setattr(hub, "has_scope", scope)
        handler = SimpleNamespace(
            current_user=Human(),
            parsed_scopes={},
            db=None,
            get_query_argument=lambda *_: "a" * 32,
        )
        results = await asyncio.wait_for(
            asyncio.gather(
                *(hub.AuthorizationHandler.authorize(handler, "demo") for _ in range(2))
            ),
            timeout=3,
        )
        assert results == [binding, binding]
        assert native_calls == [("demo", "a" * 32)] * 2
        assert scope_calls == ["access:servers!server=app_alice/"] * 2

    asyncio.run(run())


def test_native_authorization_rechecks_individual_permission_each_time(monkeypatch):
    from jobs.common.workspaces.models import WorkspaceError

    binding = {"viewer": "alice", "account": "app_alice"}
    live = iter([True, False])
    service = SimpleNamespace(
        registry=lambda: nullcontext(SimpleNamespace(authorize_session=lambda *_: binding.copy())),
        individual_allowed=lambda _, **kwargs: next(live),
    )
    monkeypatch.setattr(hub, "dashboards", lambda: service)
    assert hub.authorize_native("demo", "a" * 32) == binding
    with pytest.raises(WorkspaceError):
        hub.authorize_native("demo", "a" * 32)


@pytest.mark.parametrize("revoke", [False, True])
def test_slow_spawn_waits_for_supervised_future_and_rechecks_current_grant(monkeypatch, revoke):
    async def run():
        bot = SimpleNamespace(
            url="https://viewer.example/user/app/",
            spawner=SimpleNamespace(
                pending=False, ready=False, workspace_session=None, _spawn_future=None
            ),
        )
        registry = SimpleNamespace(
            account=lambda _: {"release": "retained"},
            release=lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=1)),
            cold_capacity=lambda _: True,
            sessions=lambda: [],
        )
        monkeypatch.setattr(
            hub, "dashboards", lambda: SimpleNamespace(registry=lambda: nullcontext(registry))
        )

        async def synchronize(*_):
            pass

        monkeypatch.setattr(hub, "synchronize", synchronize)

        async def ready(*_, **kwargs):
            return bot.spawner.ready

        monkeypatch.setattr(hub, "current_viewer_ready", ready)
        checks = []

        async def viewer(*_):
            checks.append(bot.spawner.ready)
            if revoke and bot.spawner.ready:
                raise web.HTTPError(403)
            return "app"

        monkeypatch.setattr(hub, "viewer", viewer)

        spawn_entered = asyncio.Event()

        class Handler:
            db = None
            users = {"app": bot}

            async def spawn_single_user(self, _):
                bot.spawner._spawn_future = asyncio.get_running_loop().create_future()
                bot.spawner.workspace_session = "a" * 32
                spawn_entered.set()
                # Match maintained slow_spawn_timeout: return before readiness.

        handler = Handler()
        task = asyncio.create_task(hub.StartingAccount.start_viewer(handler, "demo"))
        await asyncio.wait_for(spawn_entered.wait(), timeout=1)
        assert bot.spawner._spawn_future is not None and not task.done()
        assert handler._starting_account == "app"
        bot.spawner.ready = True
        bot.spawner._spawn_future.set_result(None)
        if revoke:
            with pytest.raises(web.HTTPError) as error:
                await task
            assert error.value.status_code == 403
        else:
            assert (
                await task == bot.url + "dashboard/sessions/" + bot.spawner.workspace_session + "/"
            )
        assert checks[0] is False and checks[-1] is True
        assert handler._starting_account is None

    asyncio.run(run())


def test_candidate_reconciliation_failure_cannot_skip_viewer_fail_closed_cleanup(monkeypatch):
    from jobs.common.dashboard.broker import DashboardBroker
    from jobs.common.dashboard.lifecycle import Lifecycle
    from jobs.common.workspaces.broker import Broker
    from jobs.common.workspaces.models import WorkspaceError

    calls = []

    def failed(_):
        calls.append("candidate_authority_unavailable")
        raise WorkspaceError("unavailable")

    monkeypatch.setattr(Lifecycle, "reconcile", failed)
    monkeypatch.setattr(Broker, "reconcile", lambda _: calls.append("viewer_fail_closed_cleanup"))
    service = object.__new__(DashboardBroker)
    service.config, service.env = None, {}
    monkeypatch.setattr(
        service,
        "_reconcile_coordinated",
        lambda viewers: _candidate_then_viewers(service, viewers),
    )

    def _candidate_then_viewers(service, viewers):
        try:
            Lifecycle(service).reconcile()
        finally:
            viewers()

    with pytest.raises(WorkspaceError):
        service.reconcile()
    assert calls == ["candidate_authority_unavailable", "viewer_fail_closed_cleanup"]


def test_reconciliation_lock_failure_still_runs_viewer_fail_closed_cleanup(monkeypatch):
    from jobs.common.dashboard.broker import DashboardBroker
    from jobs.common.workspaces.broker import Broker
    from jobs.common.workspaces.models import WorkspaceError

    service = object.__new__(DashboardBroker)
    calls = []

    def unavailable(_):
        raise WorkspaceError("authority unavailable")

    monkeypatch.setattr(service, "_reconcile_coordinated", unavailable)
    monkeypatch.setattr(Broker, "reconcile", lambda _: calls.append("fail_closed"))
    with pytest.raises(WorkspaceError):
        service.reconcile()
    assert calls == ["fail_closed"]
