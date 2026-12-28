"""A slow maintained Hub spawn must finish before exposing the app route."""

import asyncio
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from tornado import web

from jobs.common.dashboard import hub


@pytest.mark.parametrize("revoke", [False, True])
def test_slow_spawn_waits_for_supervised_future_and_rechecks_current_grant(monkeypatch, revoke):
    async def run():
        bot = SimpleNamespace(
            url="https://viewer.example/user/app/",
            spawner=SimpleNamespace(pending=False, ready=False, _spawn_future=None),
        )
        registry = SimpleNamespace(
            account=lambda _: {"release": "retained"},
            release=lambda _: SimpleNamespace(limits=SimpleNamespace(cold_seconds=1)),
            cold_capacity=lambda _: True,
        )
        monkeypatch.setattr(
            hub, "dashboards", lambda: SimpleNamespace(registry=lambda: nullcontext(registry))
        )
        monkeypatch.setattr(hub, "synchronize", lambda *_: None)
        checks = []

        def viewer(*_):
            checks.append(True)
            if revoke and len(checks) > 1:
                raise web.HTTPError(403)
            return "app"

        monkeypatch.setattr(hub, "viewer", viewer)

        class Handler:
            db = None
            users = {"app": bot}

            async def spawn_single_user(self, _):
                bot.spawner._spawn_future = asyncio.get_running_loop().create_future()
                # Match maintained slow_spawn_timeout: return before readiness.

        handler = Handler()
        task = asyncio.create_task(hub.StartingAccount.start_viewer(handler, "demo"))
        await asyncio.sleep(0)
        assert bot.spawner._spawn_future is not None and not task.done()
        assert handler._starting_account == "app"
        bot.spawner.ready = True
        bot.spawner._spawn_future.set_result(None)
        if revoke:
            with pytest.raises(web.HTTPError) as error:
                await task
            assert error.value.status_code == 403
        else:
            assert await task == bot.url + "dashboard/"
        assert len(checks) == 2 and handler._starting_account is None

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
    with pytest.raises(WorkspaceError):
        service.reconcile()
    assert calls == ["candidate_authority_unavailable", "viewer_fail_closed_cleanup"]
