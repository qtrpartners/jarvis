"""Awaited authority must not publish stale revisions or revoked Hub scopes."""

import asyncio
import threading
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from tornado.web import HTTPError

from jobs.common.dashboard import hub
from tests.test_host.test_registry_execution import until


@pytest.mark.parametrize("changed", [False, True])
def test_status_rechecks_release_revision_after_readiness_await(monkeypatch, changed):
    state = {"app": "demo", "viewer": "alice", "release": "old", "version": 1}
    release = SimpleNamespace(state_notice="reset", data_disclosure={"source": "fixture"})
    main = threading.get_ident()

    def account(_):
        assert threading.get_ident() != main
        return state.copy()

    registry = SimpleNamespace(account=account, release=lambda _: release)
    monkeypatch.setattr(
        hub, "dashboards", lambda: SimpleNamespace(registry=lambda: nullcontext(registry))
    )

    async def viewer(*_):
        return "app"

    async def readiness(*_):
        if changed:
            state.update(release="replacement", version=2)
        await asyncio.sleep(0)
        return True

    monkeypatch.setattr(hub, "viewer", viewer)
    monkeypatch.setattr(hub, "current_viewer_ready", readiness)
    outputs = []
    handler = SimpleNamespace(
        users={"app": SimpleNamespace()}, set_header=lambda *_: None, finish=outputs.append
    )
    if changed:
        with pytest.raises(HTTPError) as error:
            asyncio.run(hub.DashboardHandler.get.__wrapped__(handler, "demo"))
        assert error.value.status_code == 409 and not outputs
    else:
        asyncio.run(hub.DashboardHandler.get.__wrapped__(handler, "demo"))
        assert outputs[0]["version"] == 1 and outputs[0]["state"] == "running"


def test_viewer_rechecks_hub_scopes_on_the_loop_after_native_authority_returns(monkeypatch):
    async def run():
        main = threading.get_ident()
        entered, release = threading.Event(), threading.Event()
        scopes = [True]

        class Human:
            name = "alice"

        monkeypatch.setattr(hub, "User", Human)

        def scope(*args, **kwargs):
            assert threading.get_ident() == main
            return scopes[0]

        monkeypatch.setattr(hub, "has_scope", scope)

        def native(*_):
            assert threading.get_ident() != main
            entered.set()
            assert release.wait(1)
            return "app"

        monkeypatch.setattr(hub, "viewer_native", native)
        handler = SimpleNamespace(
            current_user=Human(),
            request=SimpleNamespace(method="GET"),
            parsed_scopes={},
            db=object(),
        )
        task = asyncio.create_task(hub.viewer(handler, "demo"))
        try:
            await until(entered.is_set)
            scopes[0] = False
            release.set()
            with pytest.raises(HTTPError) as error:
                await task
            assert error.value.status_code == 403
        finally:
            release.set()

    asyncio.run(run())


def test_candidate_cancel_retains_individual_identity_check_after_actor_becomes_hub_only(
    monkeypatch,
):
    calls = []
    monkeypatch.setattr(
        hub, "dashboards", lambda: SimpleNamespace(individual_allowed=lambda _: False)
    )
    service = SimpleNamespace(
        config=SimpleNamespace(hub="fixture"), call=lambda *args: calls.append(args)
    )

    async def run():
        with pytest.raises(HTTPError) as error:
            await hub.run(hub.cancel_candidate, "alice", service, "demo", "a" * 32, lane="control")
        assert error.value.status_code == 403 and calls == []

    asyncio.run(run())
