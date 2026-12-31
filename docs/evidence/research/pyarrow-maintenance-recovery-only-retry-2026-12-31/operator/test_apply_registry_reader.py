import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

import apply_registry_reader as operator
from qualification_controller import save


@pytest.fixture
def planned(tmp_path, monkeypatch):
    private = tmp_path / "iam-plan-private"
    private.mkdir()
    binary = private / "registry-reader.tfplan"
    binary.write_bytes(b"fixture saved plan; no cloud state")
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    save(
        private / "plan-scope-summary.json",
        {
            "plan_sha256": digest,
            "managed_changes": [{"address": operator.TARGET, "actions": ["create"]}],
            "exact_binding": operator.EXPECTED,
            "apply_executed": False,
        },
    )
    save(private / "post-plan-state-object-metadata.json", {"generation": "before"})
    save(
        tmp_path / "owner-iam-apply-approval.json",
        {
            "owner": "joshuamyers22",
            "explicit_iam_apply_approval": True,
            "apply_not_after": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "source_merge": operator.MERGE,
            "plan_sha256": digest,
        },
    )
    calls = []
    monkeypatch.setattr(operator, "require_main", lambda: None)
    monkeypatch.setattr(operator, "generation", lambda: "before")
    monkeypatch.setattr(
        operator,
        "binding_readback",
        lambda: {"expected_membership_present": True, "etag": "after"},
    )

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(operator.subprocess, "run", run)
    return tmp_path, private, calls


def test_only_exact_saved_plan_can_apply_once(planned):
    root, _, calls = planned
    assert operator.apply(root)["applied_binding"] == operator.EXPECTED
    with pytest.raises(ValueError):
        operator.apply(root)
    assert len(calls) == 1 and calls[0][2] == "apply"


def test_source_approval_without_iam_approval_makes_no_apply(planned):
    root, _, calls = planned
    p = root / "owner-iam-apply-approval.json"
    value = json.loads(p.read_text())
    value["explicit_iam_apply_approval"] = False
    save(p, value)
    with pytest.raises(ValueError):
        operator.apply(root)
    assert calls == []


def test_plan_or_state_drift_blocks_apply(planned, monkeypatch):
    root, private, calls = planned
    monkeypatch.setattr(operator, "generation", lambda: "changed")
    with pytest.raises(ValueError):
        operator.apply(root)
    assert calls == []
    (private / "registry-reader.tfplan").write_bytes(b"changed plan")
    with pytest.raises(ValueError):
        operator.apply(root)
    assert calls == []


def test_failed_apply_does_not_gain_a_retry(planned, monkeypatch):
    root, _, calls = planned

    def fail(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1, stdout="", stderr="fixture failure")

    monkeypatch.setattr(operator.subprocess, "run", fail)
    with pytest.raises(RuntimeError):
        operator.apply(root)
    with pytest.raises(ValueError):
        operator.apply(root)
    assert len(calls) == 1


def test_expired_iam_apply_window_does_not_change_permissions(planned):
    root, _, calls = planned
    p = root / "owner-iam-apply-approval.json"
    value = json.loads(p.read_text())
    value["apply_not_after"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    save(p, value)
    with pytest.raises(ValueError):
        operator.apply(root)
    assert calls == []
