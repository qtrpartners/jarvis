import json
import os
from datetime import UTC, datetime, timedelta

import pytest

import apply_registry_reader as registry
import qualification_controller as controller


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    value = {
        "owner": "joshuamyers22",
        "new_execution_lease_authorized": True,
        "approved_source_head": controller.APPROVED_HEAD,
        "actual_harness_merge_sha": controller.MERGE,
        "lease_review": "https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/review.md",
        "total_incremental_cap_usd": "5.00",
        "phase_start_cutoff": (now + timedelta(hours=1)).isoformat(),
        "integration_dispatches_allowed": 1,
        "integration_dispatches_used": 0,
        "recovery_dispatches_allowed": 1,
        "recovery_dispatches_used": 0,
        "integration_run": 999,
        "staging_pause_approved": True,
        "staging_pause_used": 0,
        "source_notebook_identity": "123",
        "iam_plan_sha256": "b" * 64,
    }
    controller.save(tmp_path / "owner-execution-approval.json", value)
    private = tmp_path / "iam-plan-private"
    private.mkdir()
    controller.save(
        private / "apply-verified.json",
        {
            "source_merge": controller.MERGE,
            "plan_sha256": "b" * 64,
            "applied_binding": registry.EXPECTED,
            "repository_readback": {"expected_membership_present": True},
        },
    )
    monkeypatch.setattr(
        registry, "binding_readback", lambda: {"expected_membership_present": True}
    )
    for name in ["phase-a", "phase-b"]:
        p = tmp_path / name
        p.mkdir()
        controller.save(p / "baseline.json", {})
    controller.save(
        tmp_path / "phase-a" / "qualification-verified.json",
        {
            "trusted_qualification_validation": "pass",
            "run": 999,
            "harness": controller.MERGE,
        },
    )
    controller.save(
        tmp_path / "phase-a" / "active-resources-absent.json",
        {"run_id": "999", "repeated_absence_observation_window_seconds": 181},
    )
    marker = {
        "project": "qtr-jarvis-stage",
        "name": "research-stage-notebook",
        "identity": "123",
        "prior_status": "RUNNING",
        "stop_requested": True,
        "pause_requested_at": (now - timedelta(seconds=30)).isoformat(),
        "paused_verified_at": (now - timedelta(seconds=2)).isoformat(),
    }
    controller.save(tmp_path / "phase-b" / "source-pause.json", marker)
    controller.save(
        tmp_path / "phase-b" / "pause-supervisor-heartbeat.json",
        {
            "pid": os.getpid(),
            "at": now.isoformat(),
            "source_pause_verified_at": marker["paused_verified_at"],
        },
    )
    state = {"posted": 0, "created": False, "fail_post": False, "reject_post": False}
    run = {"id": 1234, "head_sha": controller.MERGE, "status": "waiting"}

    def fake(path, payload=None):
        if payload is not None:
            state["posted"] += 1
            state["created"] = not state["reject_post"]
            if state["fail_post"]:
                raise RuntimeError("uncertain response")
            return None
        if path == "user":
            return {"login": "joshuamyers22"}
        selected = (
            "maintenance-staging.yml" in path
            or "maintenance-staging-recovery.yml" in path
        )
        rows = [run] if selected and state["created"] else []
        return {"workflow_runs": rows, "total_count": len(rows)}

    monkeypatch.setattr(
        controller, "arm_observer", lambda *args: state.update(observer_armed=True)
    )
    monkeypatch.setattr(controller, "gh", fake)
    monkeypatch.setattr(controller, "require_main", lambda: None)
    monkeypatch.setattr(controller, "run_proof", lambda *args: run)
    monkeypatch.setattr(
        controller, "metadata", lambda: {"id": "123", "status": "TERMINATED"}
    )
    monkeypatch.setattr(controller.time, "sleep", lambda _: None)
    return tmp_path, value, state, marker


def test_dispatch_is_one_post_even_when_its_response_is_uncertain(prepared):
    root, _, state, _ = prepared
    state["fail_post"] = True
    assert controller.dispatch("integration", root)["id"] == 1234
    assert state["posted"] == 1
    assert state["observer_armed"] is True
    with pytest.raises(ValueError):
        controller.dispatch("integration", root)
    assert state["posted"] == 1


def test_rejected_dispatch_consumes_authority_without_an_automatic_retry(prepared):
    root, _, state, _ = prepared
    state.update(fail_post=True, reject_post=True)
    with pytest.raises(RuntimeError):
        controller.dispatch("integration", root)
    assert state["posted"] == 1
    assert (
        json.loads((root / "owner-execution-approval.json").read_text())[
            "integration_dispatches_used"
        ]
        == 1
    )


def test_source_only_approval_cannot_authorize_a_dispatch(prepared):
    root, value, state, _ = prepared
    value["new_execution_lease_authorized"] = False
    controller.save(root / "owner-execution-approval.json", value)
    with pytest.raises(ValueError):
        controller.dispatch("integration", root)
    assert state["posted"] == 0


def test_recovery_posts_only_after_verified_pause_and_armed_restoration(prepared):
    root, _, state, marker = prepared
    assert controller.dispatch("recovery", root)["id"] == 1234
    intent = json.loads((root / "phase-b" / "dispatch-intent.json").read_text())
    assert intent["source_pause_verified_at"] == marker["paused_verified_at"]
    assert datetime.fromisoformat(intent["requested_at"]) >= datetime.fromisoformat(
        marker["paused_verified_at"]
    )
    assert state["posted"] == 1


@pytest.mark.parametrize("status", ["RUNNING", "STOPPING"])
def test_recovery_with_unfinished_pause_makes_no_post(prepared, monkeypatch, status):
    root, _, state, _ = prepared
    monkeypatch.setattr(controller, "metadata", lambda: {"id": "123", "status": status})
    with pytest.raises(ValueError):
        controller.dispatch("recovery", root)
    assert state["posted"] == 0
    assert (
        json.loads((root / "owner-execution-approval.json").read_text())[
            "recovery_dispatches_used"
        ]
        == 0
    )


def test_recovery_without_complete_integration_cleanup_makes_no_post(prepared):
    root, _, state, _ = prepared
    controller.save(
        root / "phase-a" / "active-resources-absent.json",
        {"run_id": "999", "repeated_absence_observation_window_seconds": 120},
    )
    with pytest.raises(ValueError):
        controller.dispatch("recovery", root)
    assert state["posted"] == 0


def test_main_drift_blocks_before_a_post(prepared, monkeypatch):
    root, _, state, _ = prepared

    def fail():
        raise ValueError("main drift")

    monkeypatch.setattr(controller, "require_main", fail)
    with pytest.raises(ValueError):
        controller.dispatch("integration", root)
    assert state["posted"] == 0


def test_an_unapplied_reader_blocks_any_dispatch(prepared):
    root, _, state, _ = prepared
    (root / "iam-plan-private" / "apply-verified.json").unlink()
    with pytest.raises(FileNotFoundError):
        controller.dispatch("integration", root)
    assert state["posted"] == 0


def test_a_revoked_reader_blocks_any_dispatch(prepared, monkeypatch):
    root, _, state, _ = prepared
    monkeypatch.setattr(
        registry, "binding_readback", lambda: {"expected_membership_present": False}
    )
    with pytest.raises(ValueError):
        controller.dispatch("integration", root)
    assert state["posted"] == 0


def test_a_different_plan_grant_cannot_authorize_a_dispatch(prepared):
    root, value, state, _ = prepared
    value["iam_plan_sha256"] = "c" * 64
    controller.save(root / "owner-execution-approval.json", value)
    with pytest.raises(ValueError):
        controller.dispatch("integration", root)
    assert state["posted"] == 0
