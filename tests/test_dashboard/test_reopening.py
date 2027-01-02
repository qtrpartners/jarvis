"""A superseded native session must never count as a ready viewer."""

import asyncio
from contextlib import nullcontext
from types import SimpleNamespace

import psycopg
import pytest
from tornado import web

from jobs.common.dashboard import hub
from jobs.common.workspaces.models import WorkspaceError


@pytest.fixture
def reopening(monkeypatch):
    calls = []
    bot = SimpleNamespace(
        url="https://viewer.example/user/app/",
        spawner=SimpleNamespace(
            ready=True, pending=False, workspace_session="old", _spawn_future=None
        ),
    )

    def capacity(_):
        calls.append("capacity")
        return True

    registry = SimpleNamespace(
        account=lambda _: {"app": "demo", "release": "updated", "version": 2},
        release=lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=1)),
        cold_capacity=capacity,
        sessions=lambda: [],
    )
    monkeypatch.setattr(
        hub, "dashboards", lambda: SimpleNamespace(registry=lambda: nullcontext(registry))
    )

    async def synchronize(*_):
        pass

    def native(_, sid):
        if sid != "new":
            raise WorkspaceError("superseded release")
        return {"account": "app"}

    monkeypatch.setattr(hub, "synchronize", synchronize)

    async def viewer(*_):
        return "app"

    monkeypatch.setattr(hub, "viewer", viewer)
    monkeypatch.setattr(hub, "authorize_native", native)

    class Handler:
        db = None
        users = {"app": bot}

        def get_query_argument(self, name, default=None):
            return default

        async def stop_single_user(self, stopped):
            assert stopped is bot
            calls.append("stop")
            bot.spawner.pending = True

            async def finish():
                await asyncio.sleep(0)
                bot.spawner.ready = bot.spawner.pending = False
                bot.spawner.workspace_session = None
                calls.append("stopped")

            return asyncio.create_task(finish())

        async def spawn_single_user(self, started):
            assert started is bot and not bot.spawner.ready and not bot.spawner.pending
            calls.append("spawn")
            bot.spawner.workspace_session = "new"
            bot.spawner.ready = True

        def set_header(self, *_):
            pass

        def xsrf_form_html(self):
            return "<input name='_xsrf'>"

        def finish(self, body):
            self.body = body

        def redirect(self, url):
            calls.append("redirect")
            self.destination = url

    return Handler(), bot, calls, registry


def test_stale_get_renders_post_form_without_stopping_or_redirecting(reopening):
    handler, _, calls, _ = reopening
    asyncio.run(hub.DashboardPage.get.__wrapped__(handler, "demo"))
    assert '<form method="post">' in handler.body
    assert "Open dashboard" in handler.body and calls == []


def test_authorized_post_awaits_old_cleanup_then_starts_current_release(reopening):
    handler, _, calls, _ = reopening
    handler.request = SimpleNamespace(body=b"")
    handler.start_viewer = lambda identifier: hub.StartingAccount.start_viewer(handler, identifier)
    asyncio.run(hub.DashboardPage.post.__wrapped__(handler, "demo"))
    assert handler.destination == "https://viewer.example/user/app/dashboard/sessions/new/"
    assert calls == ["stop", "stopped", "capacity", "spawn", "redirect"]
    assert handler._starting_account is None


def test_current_session_is_reused_without_stop_or_spawn(reopening):
    handler, bot, calls, _ = reopening
    bot.spawner.workspace_session = "new"
    assert asyncio.run(hub.StartingAccount.start_viewer(handler, "demo")).endswith(
        "/dashboard/sessions/new/"
    )
    assert calls == []


@pytest.mark.parametrize("method", ["get", "post"])
def test_exact_pin_is_retained_and_rechecked_before_redirect(reopening, monkeypatch, method):
    handler, bot, calls, _ = reopening
    bot.spawner.workspace_session = "new"
    values = {"release": "a" * 32, "generation": "2", "sha256": "b" * 64}
    handler.get_query_argument = lambda key, default=None: values.get(key, default)
    checked = []

    async def check(request, identifier):
        assert request.expected_release.release == values["release"] and identifier == "demo"
        checked.append(True)
        # Replacement after native readiness must never change the returned URL.
        if len(checked) == (2 if method == "get" else 4):
            bot.spawner.workspace_session = "replacement"

    monkeypatch.setattr(hub, "check_release_pin", check)
    handler.request = SimpleNamespace(body=b"")
    handler.start_viewer = lambda identifier: hub.StartingAccount.start_viewer(handler, identifier)
    asyncio.run(getattr(hub.DashboardPage, method).__wrapped__(handler, "demo"))
    assert handler.destination.endswith("/dashboard/sessions/new/")
    assert len(checked) == (2 if method == "get" else 4)
    assert calls == ["redirect"]


def test_release_change_during_startup_denies_pinned_redirect(reopening, monkeypatch):
    handler, _, calls, _ = reopening
    checked = []

    async def check(*_):
        checked.append(True)
        if len(checked) == 4:
            raise web.HTTPError(404)

    monkeypatch.setattr(hub, "check_release_pin", check)
    with pytest.raises(web.HTTPError) as denied:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert denied.value.status_code == 404
    assert calls == ["stop", "stopped", "capacity", "spawn"]
    assert not hasattr(handler, "destination")


def test_status_reports_stale_viewer_stopped(reopening):
    handler, _, calls, registry = reopening
    registry.account = lambda _: {"release": "updated", "version": 2}
    registry.release = lambda _: SimpleNamespace(state_notice="reset", data_disclosure="bounded")
    asyncio.run(hub.DashboardHandler.get.__wrapped__(handler, "demo"))
    assert handler.body["state"] == "stopped" and handler.body["version"] == 2
    assert calls == []


@pytest.mark.parametrize("changed", ["session", "pending"])
def test_concurrent_replacement_is_not_stopped_from_stale_observation(
    reopening, monkeypatch, changed
):
    handler, bot, calls, _ = reopening

    def native(*_):
        if changed == "session":
            bot.spawner.workspace_session = "new"
        else:
            bot.spawner.pending = True
        raise WorkspaceError("old session")

    monkeypatch.setattr(hub, "authorize_native", native)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 409 and calls == []


def test_authority_outage_does_not_destroy_existing_viewer(reopening, monkeypatch):
    handler, _, calls, _ = reopening

    def unavailable(*_):
        raise psycopg.OperationalError("unavailable")

    monkeypatch.setattr(hub, "authorize_native", unavailable)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == []


def test_foreign_session_binding_cannot_route_or_stop_another_account(reopening, monkeypatch):
    handler, _, calls, _ = reopening
    monkeypatch.setattr(hub, "authorize_native", lambda *_: {"account": "other"})
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == []


def test_revocation_during_cleanup_prevents_replacement(reopening, monkeypatch):
    handler, bot, calls, _ = reopening

    async def viewer(*_):
        if bot.spawner.workspace_session is None:
            raise web.HTTPError(403)
        return "app"

    monkeypatch.setattr(hub, "viewer", viewer)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 403 and calls == ["stop", "stopped"]


def test_release_changes_again_during_startup_prevent_redirect(reopening, monkeypatch):
    handler, _, calls, _ = reopening

    def superseded(*_):
        raise WorkspaceError("release changed again")

    monkeypatch.setattr(hub, "authorize_native", superseded)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503
    assert calls == ["stop", "stopped", "capacity", "spawn"]


def test_cleanup_and_spawn_share_the_same_readiness_deadline(reopening):
    handler, _, calls, registry = reopening
    registry.release = lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=0.01))

    async def stop(_):
        calls.append("stop")
        await asyncio.sleep(1)

    handler.stop_single_user = stop
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == ["stop"]
    assert handler._starting_account is None


@pytest.mark.parametrize("change", ["stop", "finished", "replacement"])
def test_get_renders_form_when_native_read_overlaps_cleanup(reopening, monkeypatch, change):
    handler, bot, calls, _ = reopening

    def native(*_):
        if change == "stop":
            bot.spawner.pending = "stop"
        elif change == "finished":
            bot.spawner.ready = False
            bot.spawner.workspace_session = None
        else:
            bot.spawner.workspace_session = "new"
        raise WorkspaceError("superseded")

    monkeypatch.setattr(hub, "authorize_native", native)
    asyncio.run(hub.DashboardPage.get.__wrapped__(handler, "demo"))
    assert "Open dashboard" in handler.body and calls == []


def test_post_waits_for_background_stop_before_starting_current_viewer(reopening):
    pytest.importorskip("dockerspawner", reason="requires workspace optional dependencies")

    async def run():
        from jobs.common.workspaces.hub import stop_reconciled_user

        handler, bot, calls, _ = reopening
        entered, release = asyncio.Event(), asyncio.Event()
        bot.spawner._stop_pending = False

        class Spawner:
            workspace_session = "old"
            _spawn_future = None
            _stop_pending = False
            server = True

            @property
            def pending(self):
                return "stop" if self._stop_pending else None

            @property
            def ready(self):
                return self.server and not self.pending

            @ready.setter
            def ready(self, value):
                self.server = value

        bot.spawner = Spawner()

        async def delete(_):
            assert bot.spawner.pending == "stop"
            calls.append("proxy_stop")
            entered.set()
            await release.wait()

        async def stopped():
            calls.append("background_stop")
            bot.spawner.workspace_session = None
            bot.spawner.server = False

        bot.stop = stopped
        cleanup = asyncio.create_task(
            stop_reconciled_user(SimpleNamespace(delete_user=delete), bot, bot.spawner)
        )
        await entered.wait()
        opened = asyncio.create_task(hub.StartingAccount.start_viewer(handler, "demo"))
        await asyncio.sleep(0)
        assert not opened.done() and calls == ["proxy_stop"]
        release.set()
        await cleanup
        assert (await opened).endswith("/dashboard/sessions/new/")
        assert calls == ["proxy_stop", "background_stop", "capacity", "spawn"]

    asyncio.run(run())


def test_background_stop_wait_keeps_original_readiness_bound(reopening):
    handler, bot, calls, registry = reopening
    bot.spawner.pending = "stop"
    registry.release = lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=0.01))
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == []


def test_revocation_while_waiting_for_background_stop_cannot_start_viewer(reopening, monkeypatch):
    handler, bot, calls, _ = reopening
    bot.spawner.pending = "stop"
    checks = []

    async def viewer(*_):
        checks.append(True)
        if len(checks) > 1:
            raise web.HTTPError(403)
        return "app"

    monkeypatch.setattr(hub, "viewer", viewer)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 403 and calls == []


def test_reconciliation_releases_stop_claim_when_proxy_cleanup_fails():
    pytest.importorskip("dockerspawner", reason="requires workspace optional dependencies")
    from jobs.common.workspaces.hub import stop_reconciled_user

    spawner = SimpleNamespace(_stop_pending=False)
    calls = []

    async def failed(_):
        assert spawner._stop_pending
        raise RuntimeError("proxy unavailable")

    async def stopped():
        calls.append("unexpected_stop")

    with pytest.raises(RuntimeError):
        asyncio.run(
            stop_reconciled_user(
                SimpleNamespace(delete_user=failed), SimpleNamespace(stop=stopped), spawner
            )
        )
    assert spawner._stop_pending is False and calls == []


@pytest.fixture
def reconciliation_snapshot(monkeypatch):
    """Run the real Hub callback while another user's proxy cleanup yields."""
    pytest.importorskip("dockerspawner", reason="requires workspace optional dependencies")
    from jupyterhub.app import JupyterHub

    from jobs.common.workspaces import hub as workspace_hub

    state = SimpleNamespace(live=set(), events=[], callbacks=[], on_bob=None)

    class Spawner(workspace_hub.WorkspaceSpawner):
        def __init__(self, sid, ready):
            self.workspace_session = sid
            self._ready = ready
            self._stop_pending = False

        @property
        def ready(self):
            return self._ready and not self._stop_pending

        @property
        def pending(self):
            return "stop" if self._stop_pending else None

    def user(name, sid, ready):
        person = SimpleNamespace(name=name, spawners={"": Spawner(sid, ready)})

        async def stop():
            spawner = person.spawners[""]
            state.events.append(("stop", name, spawner.workspace_session in state.live))
            spawner._ready = False

        person.stop = stop
        return person

    alice = user("alice", "old-alice", False)
    bob = user("bob", "old-bob", True)
    state.alice, state.bob, state.Spawner = alice, bob, Spawner

    async def delete(person):
        state.events.append(("proxy_delete", person.name))
        if person is bob and state.on_bob is not None:
            await asyncio.sleep(0)
            await state.on_bob()

    individual = SimpleNamespace(
        config=SimpleNamespace(collaboration=False, dashboards=True, reconcile_seconds=2),
        reconcile=lambda: None,
        registry=lambda: nullcontext(SimpleNamespace(sessions=lambda: [])),
    )
    dashboards = SimpleNamespace(
        reconcile=lambda: None,
        registry=lambda: nullcontext(
            SimpleNamespace(sessions=lambda: [{"id": sid} for sid in state.live])
        ),
    )

    class Callback:
        def __init__(self, callback, interval):
            state.callbacks.append(callback)

        def start(self):
            pass

    class App(workspace_hub.WorkspaceHub):
        def __init__(self):
            self._periodic_callbacks = {}

        @property
        def users(self):
            return {"bob": bob, "alice": alice}

        @property
        def proxy(self):
            return SimpleNamespace(delete_user=delete)

        @property
        def db(self):
            return None

        @property
        def log(self):
            return SimpleNamespace(error=lambda *_: None)

    async def upstream_start(_):
        pass

    async def synchronize(*_):
        pass

    monkeypatch.setattr(JupyterHub, "start", upstream_start)
    monkeypatch.setattr(workspace_hub, "broker", lambda: individual)
    monkeypatch.setattr(workspace_hub, "PeriodicCallback", Callback)
    monkeypatch.setattr(hub, "dashboards", lambda: dashboards)
    monkeypatch.setattr(hub, "synchronize", synchronize)

    async def start():
        await workspace_hub.WorkspaceHub.start(App())
        assert len(state.callbacks) == 1
        state.reconcile = state.callbacks[0]

    state.start = start
    return state


@pytest.mark.parametrize("replacement", ["new_session", "new_spawner", "same_id_new_spawner"])
def test_reconciliation_snapshot_cannot_stop_a_new_current_viewer(
    reconciliation_snapshot, replacement
):
    state = reconciliation_snapshot

    async def run():
        async def admitted():
            sid = "old-alice" if replacement == "same_id_new_spawner" else "new-alice"
            if replacement != "new_session":
                state.alice.spawners[""] = state.Spawner(sid, True)
            else:
                state.alice.spawners[""].workspace_session = sid
                state.alice.spawners[""]._ready = True
            state.live.add(sid)

        state.on_bob = admitted
        await state.start()
        await state.reconcile()
        assert ("stop", "bob", False) in state.events
        assert not any(event[:2] == ("stop", "alice") for event in state.events)
        assert state.alice.spawners[""].ready

    asyncio.run(run())


def test_reconciliation_snapshot_still_stops_unchanged_revoked_viewer(reconciliation_snapshot):
    state = reconciliation_snapshot
    state.alice.spawners[""]._ready = True

    async def run():
        await state.start()
        await state.reconcile()
        assert state.events == [
            ("proxy_delete", "bob"),
            ("stop", "bob", False),
            ("proxy_delete", "alice"),
            ("stop", "alice", False),
        ]

    asyncio.run(run())


def test_reconciliation_snapshot_changed_but_revoked_session_is_checked_next_tick(
    reconciliation_snapshot,
):
    state = reconciliation_snapshot

    async def run():
        async def replaced():
            state.alice.spawners[""].workspace_session = "new-revoked"
            state.alice.spawners[""]._ready = True

        state.on_bob = replaced
        await state.start()
        await state.reconcile()
        assert state.alice.spawners[""].ready
        assert not any(event[:2] == ("stop", "alice") for event in state.events)
        await state.reconcile()
        assert ("stop", "alice", False) in state.events
        assert not state.alice.spawners[""].ready

    asyncio.run(run())


def test_reconciliation_snapshot_keeps_unchanged_current_viewer(reconciliation_snapshot):
    state = reconciliation_snapshot
    state.alice.spawners[""]._ready = True
    state.live.add("old-alice")

    async def run():
        await state.start()
        await state.reconcile()
        assert state.alice.spawners[""].ready
        assert state.events == [("proxy_delete", "bob"), ("stop", "bob", False)]

    asyncio.run(run())


def native_claim(reopening):
    _, bot, _, registry = reopening
    bot.spawner.ready = False
    bot.spawner.workspace_session = None
    rows = [{"username": "app", "id": "old-native"}]
    registry.sessions = lambda: list(rows)
    registry.session_binding = lambda _: {
        "account": "app",
        "app": "demo",
        "release": "previous",
        "version": 1,
    }
    return rows


def test_post_waits_for_native_claim_after_hub_already_reports_stopped(reopening):
    handler, _, calls, _ = reopening
    rows = native_claim(reopening)

    async def run():
        opened = asyncio.create_task(hub.StartingAccount.start_viewer(handler, "demo"))
        await asyncio.sleep(0.02)
        assert not opened.done() and calls == []
        rows.clear()
        assert (await opened).endswith("/dashboard/sessions/new/")
        assert calls == ["capacity", "spawn"]

    asyncio.run(run())


def test_native_cleanup_wait_uses_original_cold_deadline(reopening):
    handler, _, calls, registry = reopening
    native_claim(reopening)
    registry.release = lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=0.01))
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == []
    assert handler._starting_account is None


def test_revocation_during_native_cleanup_wait_prevents_spawn(reopening, monkeypatch):
    handler, _, calls, _ = reopening
    native_claim(reopening)
    revoked = False

    async def viewer(*_):
        if revoked:
            raise web.HTTPError(403)
        return "app"

    monkeypatch.setattr(hub, "viewer", viewer)

    async def run():
        nonlocal revoked
        opened = asyncio.create_task(hub.StartingAccount.start_viewer(handler, "demo"))
        await asyncio.sleep(0.02)
        revoked = True
        with pytest.raises(web.HTTPError) as error:
            await opened
        assert error.value.status_code == 403 and calls == []

    asyncio.run(run())


@pytest.mark.parametrize("change", ["current", "foreign_account", "foreign_app", "multiple"])
def test_native_cleanup_cannot_replace_current_foreign_or_ambiguous_claim(reopening, change):
    handler, _, calls, registry = reopening
    rows = native_claim(reopening)
    binding = registry.session_binding("old-native")
    if change == "current":
        binding.update(release="updated", version=2)
    elif change == "foreign_account":
        binding["account"] = "other"
    elif change == "foreign_app":
        binding["app"] = "other"
    else:
        rows.append({"username": "app", "id": "another"})
    registry.session_binding = lambda _: binding
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == (409 if change == "current" else 503)
    assert calls == []


@pytest.mark.parametrize("removed", [False, True])
def test_native_binding_disappearing_during_cleanup_is_rechecked(reopening, removed):
    _, _, _, registry = reopening
    rows = native_claim(reopening)

    def binding(_):
        if removed:
            rows.clear()
        raise WorkspaceError("binding unavailable")

    registry.session_binding = binding
    if removed:
        assert hub.native_cleanup_pending("demo", "app") is False
    else:
        with pytest.raises(web.HTTPError) as error:
            hub.native_cleanup_pending("demo", "app")
        assert error.value.status_code == 409


def test_native_cleanup_authority_outage_is_bounded503(reopening):
    _, _, _, registry = reopening
    native_claim(reopening)

    def unavailable():
        raise psycopg.OperationalError("unavailable")

    registry.sessions = unavailable
    with pytest.raises(web.HTTPError) as error:
        hub.native_cleanup_pending("demo", "app")
    assert error.value.status_code == 503


def test_same_account_admission_race_retries_inside_original_request(reopening):
    from jobs.common.workspaces.models import WorkspaceConcurrencyError

    handler, bot, calls, _ = reopening
    bot.spawner.ready = False
    original = handler.spawn_single_user
    first = True

    async def spawn(user):
        nonlocal first
        if first:
            first = False
            calls.append("native_busy")
            raise WorkspaceConcurrencyError(same_account=True)
        await original(user)

    handler.spawn_single_user = spawn
    assert asyncio.run(hub.StartingAccount.start_viewer(handler, "demo")).endswith(
        "/dashboard/sessions/new/"
    )
    assert calls == ["capacity", "native_busy", "capacity", "spawn"]


def test_global_native_concurrency_quota_returns429_without_retry(reopening):
    from jobs.common.workspaces.models import WorkspaceConcurrencyError

    handler, bot, calls, _ = reopening
    bot.spawner.ready = False

    async def spawn(_):
        calls.append("native_busy")
        raise WorkspaceConcurrencyError(same_account=False)

    handler.spawn_single_user = spawn
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 429 and calls == ["capacity", "native_busy"]


def test_current_replacement_after_admission_race_returns409(reopening):
    from jobs.common.workspaces.models import WorkspaceConcurrencyError

    handler, bot, calls, registry = reopening
    bot.spawner.ready = False

    async def spawn(_):
        calls.append("native_busy")
        registry.sessions = lambda: [{"username": "app", "id": "new-current"}]
        registry.session_binding = lambda _: {
            "account": "app",
            "app": "demo",
            "release": "updated",
            "version": 2,
        }
        raise WorkspaceConcurrencyError(same_account=True)

    handler.spawn_single_user = spawn
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 409 and calls == ["capacity", "native_busy"]


def test_other_native_startup_failure_is_bounded503(reopening):
    handler, bot, calls, _ = reopening
    bot.spawner.ready = False

    async def spawn(_):
        raise WorkspaceError("native startup unavailable")

    handler.spawn_single_user = spawn
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 503 and calls == ["capacity", "capacity"]


@pytest.mark.parametrize("pending_future", [False, True])
def test_real_daily_resource_denial_returns503_and_retains_charges(
    reopening, tmp_path, pending_future
):
    from jobs.common.resources import (
        CATALOG,
        GRACE_SECONDS,
        Admission,
        AdmissionConfig,
        cost_labels,
        resource_class,
    )

    handler, bot, calls, _ = reopening
    bot.spawner.ready = False
    config = AdmissionConfig.model_validate(
        {"state": {"plugin": "sqlite", "path": str(tmp_path / "quota.sqlite")}, "initialize": True}
    )
    admission = Admission(config)
    labels = cost_labels("small", {"RP_ENV": "dev"})
    shape = resource_class("small")
    charge = shape["cpu"] * (shape["timeout_seconds"] + GRACE_SECONDS)
    count = CATALOG["daily_cpu_seconds"] // charge
    try:
        for _ in range(count):
            admission.finish(admission.acquire("small", labels), "failed")

        async def denied():
            admission.acquire("small", labels)

        async def spawn(_):
            if pending_future:
                bot.spawner._spawn_future = asyncio.create_task(denied())
            else:
                await denied()

        handler.spawn_single_user = spawn
        with pytest.raises(web.HTTPError) as error:
            asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
        assert error.value.status_code == 503 and calls == ["capacity", "capacity"]
        assert handler._starting_account is None
        assert admission.store.execute(
            "SELECT count(*),sum(cpu_seconds) FROM resource_attempt"
        ).fetchone() == (count, count * charge)
        assert (
            admission.store.execute(
                "SELECT count(*) FROM resource_attempt WHERE status='running'"
            ).fetchone()[0]
            == 0
        )
    finally:
        admission.close()


@pytest.mark.parametrize("revoked", [False, True])
def test_resource_denial_rechecks_current_grant_and_capacity(reopening, monkeypatch, revoked):
    from jobs.common.resources import ResourceError

    handler, bot, _, registry = reopening
    bot.spawner.ready = False

    async def spawn(_):
        if revoked:

            def denied(*_):
                raise web.HTTPError(403)

            monkeypatch.setattr(hub, "viewer", denied)
        else:
            registry.cold_capacity = lambda _: False
        raise ResourceError("resource reservation denied")

    handler.spawn_single_user = spawn
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == (403 if revoked else 429)
    assert handler._starting_account is None


@pytest.mark.parametrize("same_account", [False, True])
def test_native_claim_keeps_quota_predicate_and_identifies_busy_scope(same_account):
    from jobs.common.workspaces.models import WorkspaceConcurrencyError
    from jobs.common.workspaces.store import Registry

    active = [("app", "policy")] if same_account else [("other", "policy")] * 2

    def execute(sql, parameters=()):
        if "to_regprocedure" in sql:
            return SimpleNamespace(fetchone=lambda: (None,))
        if "workspace_live" in sql:
            return SimpleNamespace(fetchone=lambda: (True,))
        if "SELECT username,policy_id" in sql:
            return SimpleNamespace(fetchall=lambda: active)
        assert "pg_advisory_xact_lock" in sql
        return None

    registry = SimpleNamespace(
        db=SimpleNamespace(execute=execute),
        config=SimpleNamespace(environment="test", project="test", collaboration=False),
        user=lambda *_a, **_k: (None, SimpleNamespace(hub="hub", max_sessions=2)),
        before_claim=lambda *_: None,
    )
    with pytest.raises(WorkspaceConcurrencyError) as error:
        Registry.claim(registry, "app")
    assert error.value.same_account is same_account
    assert isinstance(error.value, WorkspaceError)
    assert str(error.value) == "workspace concurrency quota exceeded"


def test_current_native_replacement_is_not_stopped_even_when_local_hub_is_ready(reopening):
    handler, bot, calls, registry = reopening
    native_claim(reopening)
    bot.spawner.ready = True
    bot.spawner.workspace_session = "old-local"
    registry.session_binding = lambda _: {
        "account": "app",
        "app": "demo",
        "release": "updated",
        "version": 2,
    }
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 409 and calls == []


def test_concurrent_start_during_native_cleanup_read_is_rejected(reopening, monkeypatch):
    handler, bot, calls, _ = reopening
    bot.spawner.ready = False

    def changed(*_):
        bot.spawner.workspace_session = "another-current"
        bot.spawner.pending = "spawn"
        return False

    monkeypatch.setattr(hub, "native_cleanup_pending", changed)
    with pytest.raises(web.HTTPError) as error:
        asyncio.run(hub.StartingAccount.start_viewer(handler, "demo"))
    assert error.value.status_code == 409 and calls == []


def test_owned_stale_native_claim_is_released_by_supervised_local_stop(reopening):
    handler, bot, calls, _ = reopening
    rows = native_claim(reopening)
    bot.spawner.ready = True
    bot.spawner.workspace_session = "old-local"
    original = handler.stop_single_user

    async def stop(user):
        stopped = await original(user)

        async def cleanup():
            await stopped
            rows.clear()

        return asyncio.create_task(cleanup())

    handler.stop_single_user = stop
    assert asyncio.run(hub.StartingAccount.start_viewer(handler, "demo")).endswith(
        "/dashboard/sessions/new/"
    )
    assert calls == ["stop", "stopped", "capacity", "spawn"]


def test_stop_starting_during_native_read_is_awaited_without_second_stop(reopening, monkeypatch):
    handler, bot, calls, _ = reopening
    bot.spawner.ready = False
    first = True

    async def run():
        loop = asyncio.get_running_loop()

        def native(*_):
            nonlocal first
            if first:
                first = False
                bot.spawner.pending = "stop"

                def finish():
                    bot.spawner.pending = False
                    bot.spawner.workspace_session = None

                loop.call_soon_threadsafe(finish)
            return False

        monkeypatch.setattr(hub, "native_cleanup_pending", native)
        assert (await hub.StartingAccount.start_viewer(handler, "demo")).endswith(
            "/dashboard/sessions/new/"
        )
        assert calls == ["capacity", "spawn"]

    asyncio.run(run())
