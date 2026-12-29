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
        account=lambda _: {"release": "updated"},
        release=lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=1)),
        cold_capacity=capacity,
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
    monkeypatch.setattr(hub, "viewer", lambda *_: "app")
    monkeypatch.setattr(hub, "authorize_native", native)

    class Handler:
        db = None
        users = {"app": bot}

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
    assert handler.destination == "https://viewer.example/user/app/dashboard/"
    assert calls == ["stop", "stopped", "capacity", "spawn", "redirect"]
    assert handler._starting_account is None


def test_current_session_is_reused_without_stop_or_spawn(reopening):
    handler, bot, calls, _ = reopening
    bot.spawner.workspace_session = "new"
    assert asyncio.run(hub.StartingAccount.start_viewer(handler, "demo")).endswith("/dashboard/")
    assert calls == []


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

    def viewer(*_):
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
        assert (await opened).endswith("/dashboard/")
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

    def viewer(*_):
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
