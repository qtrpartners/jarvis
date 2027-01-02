import copy
import io
import json
from datetime import UTC
from pathlib import Path

import cleanup_observer
import operator_http
import pytest
import rehearsal_policy as policy

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "plan-draft-private.json").read_text())
REQUEST_ID = "5994d564-6cb9-4d70-ade2-4583c9c75999"
OP = {
    "name": "operation-1-fixture",
    "id": "123",
    "clientOperationId": REQUEST_ID,
    "status": "DONE",
}


def dispatch(tmp_path, opener):
    request = {
        "host": "compute.googleapis.com",
        "path": policy.COMPUTE + "/instances",
        "method": "POST",
        "data": {"name": policy.identity(PLAN)["vms"]["helper"]},
    }
    admission = tmp_path / "admission.json"
    admission.write_text(
        json.dumps({"plan_sha256": policy.sha(PLAN), "request_sha256": policy.sha(request)})
    )
    return operator_http.send(
        PLAN,
        request,
        admission,
        evidence=tmp_path / "create-helper",
        request_id=REQUEST_ID,
        opener=opener,
        bearer="fixture-only",
    )


def test_http_intent_is_durable_before_transport_and_ack_is_retained(tmp_path):
    class Open:
        def open(self, request, timeout):
            recorded = json.loads((tmp_path / "create-helper/compute-intent.json").read_text())
            assert recorded == {"scope": "zonal", "request_id": REQUEST_ID}
            return io.BytesIO(json.dumps(OP).encode())

    assert dispatch(tmp_path, Open()) == OP
    assert json.loads((tmp_path / "create-helper/compute-operation.json").read_text()) == OP
    with pytest.raises(FileExistsError):
        dispatch(tmp_path, Open())


def test_timeout_has_intent_but_no_false_ack_or_retry(tmp_path):
    calls = []

    class Open:
        def open(self, request, timeout):
            calls.append(request)
            raise TimeoutError("unknown write")

    with pytest.raises(RuntimeError, match="Unknown acceptance"):
        dispatch(tmp_path, Open())
    assert len(calls) == 1
    assert (tmp_path / "create-helper/compute-intent.json").is_file()
    assert not (tmp_path / "create-helper/compute-operation.json").exists()


@pytest.mark.parametrize(
    "operation",
    [
        None,
        OP,
        {**OP, "status": "RUNNING"},
        {**OP, "error": {"errors": [{"code": "FAILED"}]}},
    ],
)
def test_actual_cleanup_observer_requires_complete_operation_inventory(
    tmp_path, monkeypatch, operation
):
    p = copy.deepcopy(PLAN)
    p["operator_auth"]["private_key"] = str(tmp_path / "removed-key")
    (tmp_path / "operator-transactions/create-helper").mkdir(parents=True)
    transaction = tmp_path / "operator-transactions/create-helper"
    (transaction / "compute-intent.json").write_text(
        json.dumps({"scope": "zonal", "request_id": REQUEST_ID})
    )
    if operation is not None:
        (transaction / "compute-operation.json").write_text(json.dumps(operation))
    for name in [
        "prephase-project-IAM-private.json",
        "prephase-repository-IAM-private.json",
    ]:
        (tmp_path / name).write_text('{"bindings": []}')

    class Reader:
        def original_state(self):
            return {"verified_fixture": True}

        def get(self, host, path, fields=None, *, optional=False, query=None):
            if optional:
                return None
            if "/operations/" in path:
                return operation
            if path.endswith("/operations"):
                return {"items": []}
            if "getIamPolicy" in path:
                return {"bindings": []}
            if path.endswith("/disks/" + p["source_disks"]["notebook-data"]["name"]):
                return {**p["source_disks"]["notebook-data"], "status": "READY"}
            raise AssertionError(path)

    monkeypatch.setattr(cleanup_observer, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_observer.readonly_originals, "Reader", Reader)
    monkeypatch.setattr(
        cleanup_observer.subprocess,
        "check_output",
        lambda *args, **kwargs: '{"bindings": [], "sshPublicKeys": {}}',
    )
    result = cleanup_observer.observe(p)
    assert result["new_phase_operations_reconciled"] == (operation == OP)
    assert result["acceptable_observed_state"] == (operation == OP)
    assert result["prior_helper_acceptance_unresolved"] is True


def test_forward_guard_refuses_missing_operation_reconciliation(tmp_path):
    from datetime import datetime

    import operator_reads

    with pytest.raises(ValueError, match="operation reconciliation"):
        operator_reads.require_fresh(PLAN, {"observed_at": datetime.now(UTC).isoformat()})


def test_final_observer_cannot_count_before_forward_closed(tmp_path, monkeypatch):
    (tmp_path / "plan-private.json").write_text(json.dumps(PLAN))
    monkeypatch.setattr(cleanup_observer, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_observer, "OUT", tmp_path / "observations")
    monkeypatch.setattr(policy, "verify_assets", lambda *args, **kwargs: None)
    with pytest.raises(ValueError, match="durably closed"):
        cleanup_observer.main()


@pytest.mark.parametrize("failure", ["read-gap", "late-sample", "pending-operation"])
def test_final_observer_actual_loop_resets_or_blocks(tmp_path, monkeypatch, failure):
    from datetime import UTC, datetime, timedelta

    (tmp_path / "plan-private.json").write_text(json.dumps(PLAN))
    (tmp_path / "FORWARD-CLOSED.json").write_text('{"closed": true}')
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"plan_sha256": policy.sha(PLAN), "started_at": "2027-01-01T20:45:00Z"})
    )
    monkeypatch.setattr(cleanup_observer, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_observer, "OUT", tmp_path / "observations")
    monkeypatch.setattr(policy, "verify_assets", lambda *args, **kwargs: None)

    class Clock:
        elapsed = 0
        calls = 0

        @staticmethod
        def now(tz):
            return datetime(2027, 1, 1, 20, 45, tzinfo=UTC) + timedelta(seconds=Clock.elapsed)

    def sleep(seconds):
        Clock.elapsed += seconds

    def observe(*args):
        Clock.calls += 1
        if failure == "read-gap" and Clock.calls == 4:
            raise TimeoutError("fixture read gap")
        if failure == "late-sample":
            Clock.elapsed = 7201
        return {
            "acceptable_observed_state": failure != "pending-operation",
            "completed_at": Clock.now(UTC).isoformat(),
            "new_phase_operations_reconciled": True,
        }

    monkeypatch.setattr(cleanup_observer, "datetime", Clock)
    monkeypatch.setattr(cleanup_observer.time, "monotonic", lambda: Clock.elapsed)
    monkeypatch.setattr(cleanup_observer.time, "sleep", sleep)
    monkeypatch.setattr(cleanup_observer, "observe", observe)
    if failure == "read-gap":
        cleanup_observer.main()
        result = json.loads((tmp_path / "observations/RESULT.json").read_text())
        assert result["complete_consecutive_samples"] == 10 and Clock.calls == 14
        assert result["new_phase_cleanup_reconciled"]
        assert not result["full_cleanup_certainty_claimed"]
        assert Clock.elapsed >= 13 * 60
    else:
        with pytest.raises((TimeoutError, RuntimeError)):
            cleanup_observer.main()
        assert not (tmp_path / "observations/RESULT.json").exists()


@pytest.mark.parametrize("failure", [None, "digest", "count", "worker-alive"])
def test_actual_exporter_requires_finished_worker_and_complete_supervisor(
    tmp_path, monkeypatch, failure
):
    import export_runtime_traces as exporter

    from scripts.maintenance_cloud_io import canonical, digest

    scope = {
        "prefix": PLAN["prefix"],
        "state_bucket": PLAN["prefix"] + "-state",
        "operator_auth": {"evidence_directory": str(tmp_path / "native")},
    }
    scope_sha256 = digest(scope)
    (tmp_path / "plan-private.json").write_text(json.dumps(PLAN))
    (tmp_path / "scope-private.json").write_text(json.dumps(scope))
    (tmp_path / "runtime-launched.json").write_text(
        json.dumps({"scope_sha256": scope_sha256, "pid": 1234})
    )
    (tmp_path / "worker-exited.json").write_text('{"pid": 1234, "returncode": -9}')
    worker = tmp_path / "native/provider"
    worker.mkdir(parents=True)
    (worker / "request-1.json").write_text('{"host":"storage.googleapis.com","method":"GET"}')
    part = {
        "scope_sha256": scope_sha256,
        "records": [
            {"file": "request-1.json", "value": {"host": "storage.googleapis.com", "method": "GET"}}
        ],
    }
    manifest = {
        "scope_sha256": scope_sha256,
        "complete": True,
        "records": 1,
        "parts": [{"name": "supervisor-trace-part-0.json", "sha256": digest(part), "records": 1}],
    }
    if failure == "digest":
        manifest["parts"][0]["sha256"] = "0" * 64
    elif failure == "count":
        manifest["records"] = 2

    class State:
        def __init__(self, *args):
            pass

        def get(self, name):
            return manifest if name == "supervisor-trace-manifest.json" else part

    def kill(*args):
        if failure != "worker-alive":
            raise ProcessLookupError()

    monkeypatch.setattr(exporter, "ROOT", tmp_path)
    monkeypatch.setattr(exporter, "GoogleJSON", lambda *args, **kwargs: None)
    monkeypatch.setattr(exporter, "GCSState", State)
    monkeypatch.setattr(exporter.os, "kill", kill)
    monkeypatch.setattr(policy, "verify_assets", lambda *args, **kwargs: None)
    if failure:
        with pytest.raises(ValueError):
            exporter.main()
        assert not (tmp_path / "runtime-traces.json").exists()
    else:
        exporter.main()
        index = json.loads((tmp_path / "runtime-traces.json").read_text())
        assert index["record_counts"] == {"worker": 1, "supervisor": 1}
        assert (tmp_path / index["actors"]["supervisor"][0]["path"]).read_bytes() == canonical(part)


def test_real_final_verifier_allows_required_key_removal_in_actual_observer(tmp_path, monkeypatch):
    import hashlib
    from datetime import UTC, datetime, timedelta

    p = copy.deepcopy(PLAN)
    (tmp_path / "reviewed.txt").write_text("reviewed input")
    p["asset_sha256"] = {
        "reviewed.txt": hashlib.sha256((tmp_path / "reviewed.txt").read_bytes()).hexdigest(),
        "key/client.pub": p["public_key_sha256"],
    }
    (tmp_path / "plan-private.json").write_text(json.dumps(p))
    (tmp_path / "FORWARD-CLOSED.json").write_text('{"closed": true}')
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"plan_sha256": policy.sha(p), "started_at": "2027-01-01T20:45:00Z"})
    )
    monkeypatch.setattr(cleanup_observer, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_observer, "OUT", tmp_path / "observations")

    class Clock:
        elapsed = 0

        @staticmethod
        def now(tz):
            return datetime(2027, 1, 1, 20, 45, tzinfo=UTC) + timedelta(seconds=Clock.elapsed)

    def sleep(seconds):
        Clock.elapsed += seconds

    monkeypatch.setattr(cleanup_observer, "datetime", Clock)
    monkeypatch.setattr(cleanup_observer.time, "monotonic", lambda: Clock.elapsed)
    monkeypatch.setattr(cleanup_observer.time, "sleep", sleep)
    monkeypatch.setattr(
        cleanup_observer,
        "observe",
        lambda *args: {
            "acceptable_observed_state": True,
            "completed_at": Clock.now(UTC).isoformat(),
            "new_phase_operations_reconciled": True,
        },
    )
    # No mock of verify_assets: this executes the actual final-only integrity path.
    cleanup_observer.main()
    result = json.loads((tmp_path / "observations/RESULT.json").read_text())
    assert result["complete_consecutive_samples"] == 10
    assert not (tmp_path / "key/client.pub").exists()
