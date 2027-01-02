"""The merged project/record surfaces retain finite, owned authority capacity."""

import asyncio
import threading
from types import SimpleNamespace

import pytest
from tornado.httputil import HTTPHeaders
from tornado.web import HTTPError

pytest.importorskip("jupyterhub")

from jobs.common.data_access import ReadCleanupError
from jobs.common.projects import hub
from jobs.common.projects.models import ProjectError
from jobs.common.studies import hub as records
from jobs.common.studies.models import MAX_BYTES
from jobs.common.workspaces import ingress
from tests.test_host.test_registry_execution import until


def test_project_principal_overload_keeps_peers_and_record_revocation_available():
    async def run():
        release = threading.Event()

        def stalled(actor):
            assert release.wait(2)
            return actor

        tasks = [asyncio.create_task(hub.read(stalled, "alice")) for _ in range(2)]
        try:
            await until(lambda: hub.POOL is not None and hub.POOL.snapshot()["running"] == 2)
            with pytest.raises(HTTPError) as error:
                await hub.read(lambda actor: "overflow", "alice")
            assert error.value.status_code == 429
            assert await asyncio.wait_for(hub.read(lambda actor: "peer", "bob"), 0.3) == "peer"
            request = SimpleNamespace(action="grant", mode="revoke")
            assert await hub.read(lambda actor, change: "revoked", "alice", request) == "revoked"
            assert hub.POOL.snapshot()["admitted"] == 2
            release.set()
            assert await asyncio.gather(*tasks) == ["alice", "alice"]
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)

    asyncio.run(run())


def test_project_close_before_dispatch_releases_known_unstarted_gate(monkeypatch):
    async def run():
        gate = threading.BoundedSemaphore(1)
        monkeypatch.setattr(hub, "GATE", gate)
        entered = []
        task = asyncio.create_task(hub.read(lambda actor: entered.append(actor), "alice"))
        await asyncio.sleep(0)  # admitted, while native dispatch is still pending
        assert hub.POOL.snapshot()["admitted"] == 1
        hub.close()
        with pytest.raises(HTTPError) as error:
            await task
        assert error.value.status_code == 503 and entered == []
        assert gate.acquire(blocking=False)
        gate.release()
        with pytest.raises(HTTPError) as error:
            await hub.read(lambda actor: "closed", "alice")
        assert error.value.status_code == 503

    asyncio.run(run())


def test_project_unknown_cleanup_quarantines_gate_and_reconfiguration(monkeypatch):
    async def run():
        gate = threading.BoundedSemaphore(1)
        monkeypatch.setattr(hub, "GATE", gate)

        def unresolved(actor):
            raise ReadCleanupError("synthetic unresolved cleanup")

        with pytest.raises(HTTPError) as error:
            await hub.read(unresolved, "alice")
        assert error.value.status_code == 503
        assert not gate.acquire(blocking=False)
        assert hub.POOL.snapshot()["unresolved"] == 1
        with pytest.raises(ProjectError, match="drain"):
            hub.configure(SimpleNamespace())

    asyncio.run(run())


@pytest.mark.parametrize(
    "raw, mime, status",
    [(b"x" * (MAX_BYTES + 1), "application/json", 413), (b"{}", "text/plain", 415)],
)
def test_record_byte_and_type_limits_precede_decoding(raw, mime, status, monkeypatch):
    calls = []
    monkeypatch.setattr(records, "actor", lambda handler: "alice")
    monkeypatch.setattr(ingress, "decode_json", lambda body: calls.append("decoded"))
    handler = SimpleNamespace(
        request=SimpleNamespace(body=raw, headers=HTTPHeaders({"Content-Type": mime}))
    )
    model = SimpleNamespace(model_validate=lambda value: calls.append("validated"))
    with pytest.raises(HTTPError) as error:
        records.body(handler, model)
    assert error.value.status_code == status and calls == []


def test_native_record_body_limit_is_preserved(monkeypatch):
    monkeypatch.setattr(records, "actor", lambda handler: "alice")
    prefix, suffix = b'{"value":"', b'"}'
    raw = prefix + b"x" * (MAX_BYTES - len(prefix) - len(suffix)) + suffix
    handler = SimpleNamespace(
        request=SimpleNamespace(body=raw, headers=HTTPHeaders({"Content-Type": "application/json"}))
    )
    model = SimpleNamespace(model_validate=lambda value: value)
    assert len(raw) == MAX_BYTES
    assert len(records.body(handler, model)["value"]) == MAX_BYTES - len(prefix) - len(suffix)
    assert ingress.body_limit("/hub/api/projects/example/records/record", "hub") == MAX_BYTES
