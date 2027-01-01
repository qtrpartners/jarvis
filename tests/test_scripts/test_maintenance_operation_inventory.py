import copy
import hashlib
import json
import os

import pytest

from scripts.maintenance_operation_inventory import (
    reconcile,
    reconcile_journal,
    reconcile_runtime_traces,
    reconcile_trace_records,
)

REQUEST = "5994d564-6cb9-4d70-ade2-4583c9c75999"
OP = {
    "name": "operation-1-test",
    "id": "123456789",
    "clientOperationId": REQUEST,
    "status": "DONE",
    "insertTime": "2027-01-01T08:51:43.812-08:00",
}
KNOWN = [{"scope": "zonal", "operation": OP}]


class Reader:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def get(self, host, path, **kwargs):
        self.calls.append((host, path, kwargs))
        assert "insertTime" not in str(kwargs)
        return copy.deepcopy(self.value)


def test_offset_timestamp_does_not_hide_known_operation():
    reader = Reader(OP)
    result = reconcile(reader, KNOWN, [])
    assert result["complete_reconciliation"]
    assert reader.calls[0][1].endswith("/operations/operation-1-test")


@pytest.mark.parametrize(
    "change",
    [
        {"id": "999"},
        {"id": "0"},
        {"name": "operation-other"},
        {"clientOperationId": "other"},
        {"status": "UNKNOWN"},
        {"selfLink": "https://attacker.example/operation-1-test"},
    ],
)
def test_identity_or_state_drift_refuses_success(change):
    with pytest.raises(ValueError):
        reconcile(Reader({**OP, **change}), KNOWN, [])


@pytest.mark.parametrize(
    "change,field",
    [
        ({"status": "RUNNING"}, "pending"),
        ({"error": {"errors": [{"code": "FAILED"}]}}, "errors"),
    ],
)
def test_pending_and_error_remain_blocking(change, field):
    result = reconcile(Reader({**OP, **change}), KNOWN, [])
    assert result[field] == [OP["name"]]
    assert not result["complete_reconciliation"]


def test_empty_lookup_preserves_unknown_acceptance():
    result = reconcile(Reader({"items": []}), [], [{"scope": "zonal", "request_id": REQUEST}])
    assert result["unknown_acceptance_request_ids"] == [REQUEST]
    assert not result["complete_reconciliation"]


def test_pagination_follows_cursor_and_never_uses_timestamp():
    class Pages(Reader):
        def get(self, host, path, query):
            assert "insertTime" not in query["filter"]
            self.calls.append(query)
            if "pageToken" not in query:
                return {"items": [], "nextPageToken": "second"}
            return {"items": [OP]}

    reader = Pages(None)
    result = reconcile(reader, [], [{"scope": "zonal", "request_id": REQUEST}])
    assert result["complete_reconciliation"] and len(reader.calls) == 2


@pytest.mark.parametrize("kind", ["gap", "loop", "malformed"])
def test_incomplete_pages_cannot_be_success(kind):
    class Pages:
        def get(self, host, path, query):
            if kind == "gap" and "pageToken" in query:
                raise TimeoutError("read gap")
            if kind == "malformed":
                return {"items": None}
            return {"items": [], "nextPageToken": "repeat"}

    with pytest.raises((ValueError, TimeoutError)):
        reconcile(Pages(), [], [{"scope": "zonal", "request_id": REQUEST}])


def test_duplicate_operation_receipts_are_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        reconcile(Reader(OP), KNOWN * 2, [])


def test_actual_dispatch_journal_blocks_unacknowledged_write(tmp_path):
    transaction = tmp_path / "create-helper"
    transaction.mkdir()
    (transaction / "compute-intent.json").write_text(
        json.dumps({"scope": "zonal", "request_id": REQUEST})
    )
    result = reconcile_journal(Reader({"items": []}), tmp_path)
    assert result["dispatch_count"] == 1 and not result["complete_reconciliation"]
    (transaction / "compute-operation.json").write_text(json.dumps(OP))
    assert reconcile_journal(Reader(OP), tmp_path)["complete_reconciliation"]


def test_journal_symlink_cannot_hide_receipt(tmp_path):
    transaction = tmp_path / "create-helper"
    transaction.mkdir()
    (transaction / "compute-intent.json").symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError):
        reconcile_journal(Reader(OP), tmp_path)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX special-file boundary")
def test_journal_special_file_cannot_block_reader(tmp_path):
    transaction = tmp_path / "create-helper"
    transaction.mkdir()
    os.mkfifo(transaction / "compute-intent.json")
    with pytest.raises(ValueError):
        reconcile_journal(Reader(OP), tmp_path)


def trace_records(acknowledged=True):
    records = [
        {
            "file": "request-1.json",
            "value": {
                "host": "compute.googleapis.com",
                "path": (
                    "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/"
                    "instances/fixture/start"
                ),
                "method": "POST",
                "query": {"requestId": REQUEST},
            },
        }
    ]
    if acknowledged:
        records.append(
            {
                "file": "response-1.json",
                "value": {
                    "status": 200,
                    "failure": None,
                    "truncated": False,
                    "body": json.dumps(OP),
                },
            }
        )
    return records


def test_killed_worker_trace_missing_reply_stays_unknown():
    result = reconcile_trace_records(Reader({"items": []}), trace_records(False))
    assert not result["complete_reconciliation"]
    assert result["unknown_acceptance_request_ids"] == [REQUEST]


def test_supervisor_trace_acknowledgement_is_reconciled_by_exact_identity():
    result = reconcile_trace_records(Reader(OP), trace_records())
    assert result["dispatch_count"] == 1 and result["complete_reconciliation"]


@pytest.mark.parametrize("kind", ["missing-request", "orphan-response", "duplicate", "truncated"])
def test_incomplete_runtime_trace_refuses_cleanup_success(kind):
    records = trace_records()
    if kind == "missing-request":
        records[0]["file"] = "request-2.json"
    elif kind == "orphan-response":
        records = records[1:]
    elif kind == "duplicate":
        records += [records[0]]
    else:
        records[1]["value"]["truncated"] = True
    with pytest.raises(ValueError):
        reconcile_trace_records(Reader(OP), records)


@pytest.mark.parametrize("kind", ["valid", "wrong-scope", "bad-hash", "missing-actor", "count"])
def test_both_hash_bound_actor_exports_are_required(tmp_path, kind):
    scope = "a" * 64
    index = {"scope_sha256": scope, "actors": {}, "record_counts": {}}
    for actor in ["worker", "supervisor"]:
        path = tmp_path / "runtime-traces" / actor / "part.json"
        path.parent.mkdir(parents=True)
        raw = json.dumps({"scope_sha256": scope, "records": trace_records()}).encode()
        path.write_bytes(raw)
        index["actors"][actor] = [
            {"path": str(path.relative_to(tmp_path)), "sha256": hashlib.sha256(raw).hexdigest()}
        ]
        index["record_counts"][actor] = 2
    if kind == "wrong-scope":
        index["scope_sha256"] = "b" * 64
    elif kind == "bad-hash":
        index["actors"]["worker"][0]["sha256"] = "0" * 64
    elif kind == "missing-actor":
        del index["actors"]["supervisor"]
    elif kind == "count":
        index["record_counts"]["worker"] = 1
    (tmp_path / "runtime-traces.json").write_text(json.dumps(index))
    if kind == "valid":
        assert reconcile_runtime_traces(Reader(OP), tmp_path, scope)["complete_reconciliation"]
    else:
        with pytest.raises(ValueError):
            reconcile_runtime_traces(Reader(OP), tmp_path, scope)
