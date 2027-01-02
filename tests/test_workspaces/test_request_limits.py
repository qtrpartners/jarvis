"""Real PostgreSQL queued requests reauthorize after revoke without starving control."""

import asyncio
import threading
from types import SimpleNamespace

import psycopg
import pytest
from tornado.httputil import HTTPHeaders
from tornado.web import HTTPError

from jobs.common.workspaces import execution, operations, work_limits
from jobs.common.workspaces.store import Registry
from tests.test_host.test_registry_execution import until
from tests.test_workspaces.test_execution import hub_runtime, service

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_completed_sql_error_keeps_native_rollback_and_recovery_bounded(workspace):
    native = service(workspace)

    def recovered():
        with native.registry() as registry:
            with pytest.raises(psycopg.errors.DivisionByZero):
                registry.db.execute("SELECT 1 / 0")
            assert not registry.db.closed
            registry.db.rollback()
            assert registry.db.execute("SELECT 1").fetchone() == (1,)
        return True

    assert asyncio.run(execution.run(recovered))


def test_queued_native_request_rechecks_revocation_while_control_and_revalidation_progress(
    workspace, monkeypatch, record_property
):
    hub = hub_runtime()
    native = service(workspace)
    monkeypatch.setattr(hub, "BROKER", native)
    pools = {
        lane: execution.Workers(
            2 if lane == "authority" else 1,
            2,
            "ss05-" + lane,
            queue=4 if lane == "authority" else 0,
            quotas=work_limits.Quotas(2, 6, 6, 20),
        )
        for lane in ("authority", "control", "revalidate")
    }
    monkeypatch.setattr(execution, "POOLS", pools)
    original, entered = Registry.user, []

    def delayed(registry, actor, *args, **kwargs):
        identity = work_limits.ACTIVE.get()
        if actor == "alice" and identity and identity.lane == "authority":
            entered.append(threading.get_ident())
            registry.db.execute("SELECT pg_sleep(0.3)")
        return original(registry, actor, *args, **kwargs)

    monkeypatch.setattr(Registry, "user", delayed)
    outputs = []

    def handler(name):
        return SimpleNamespace(
            current_user=SimpleNamespace(name=name),
            actor=lambda: name,
            request=SimpleNamespace(method="GET", headers=HTTPHeaders()),
            get_argument=lambda *_: "0",
            set_header=lambda *_: None,
            finish=lambda result: outputs.append(result["username"]),
        )

    async def run():
        alice = [
            asyncio.create_task(hub.WorkspaceHandler.get.__wrapped__(handler("alice")))
            for _ in range(2)
        ]
        try:
            await until(lambda: len(entered) == 2)
            queued = asyncio.create_task(hub.WorkspaceHandler.get.__wrapped__(handler("bob")))
            await until(lambda: pools["authority"].snapshot()["queued"] == 1)
            with execution.scope("alice", "workspaces", lane="control"):
                await execution.run(operations.revoke, native, "alice", "bob")
            with execution.scope("bob", "workspaces", lane="revalidate"):
                with pytest.raises(HTTPError) as error:
                    await execution.run(operations.require_allowed, native, "bob")
                assert error.value.status_code == 403
            with pytest.raises(HTTPError) as error:
                await queued
            assert error.value.status_code == 403
            await asyncio.gather(*alice)
            assert outputs == ["alice", "alice"]
            assert all(not pool.quotas.active for pool in pools.values())
            record_property("queued_request_denied_after_revoke", True)
            record_property("protected_revalidation_denied_while_authority_busy", True)
        finally:
            await asyncio.gather(*alice, return_exceptions=True)
            for pool in pools.values():
                pool.close()

    asyncio.run(run())
