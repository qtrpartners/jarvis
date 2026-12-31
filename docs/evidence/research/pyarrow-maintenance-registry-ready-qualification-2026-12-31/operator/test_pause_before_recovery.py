import json
from datetime import UTC, datetime, timedelta

import pytest

import pause_before_recovery as supervisor
from qualification_controller import APPROVED_HEAD, MERGE, save


def setup(root, monkeypatch):
    now = datetime.now(UTC)
    value = {
        "owner": "joshuamyers22",
        "new_execution_lease_authorized": True,
        "approved_source_head": APPROVED_HEAD,
        "actual_harness_merge_sha": MERGE,
        "lease_review": "https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/review.md",
        "total_incremental_cap_usd": "5.00",
        "phase_start_cutoff": (now + timedelta(hours=1)).isoformat(),
        "staging_pause_approved": True,
        "staging_pause_used": 0,
        "source_notebook_identity": "123",
        "recovery_dispatches_used": 0,
    }
    save(root / "owner-execution-approval.json", value)
    folder = root / "phase-b"
    folder.mkdir()
    save(
        folder / "baseline.json",
        {"instances": [{"name": "research-stage-notebook", "identity": "123"}]},
    )
    events = []
    marker = {
        "project": "qtr-jarvis-stage",
        "name": "research-stage-notebook",
        "identity": "123",
        "prior_status": "RUNNING",
        "stop_requested": True,
        "pause_requested_at": (now - timedelta(seconds=30)).isoformat(),
        "paused_verified_at": (now - timedelta(seconds=2)).isoformat(),
    }

    def pause(baseline, path, authorized):
        assert authorized is True
        events.append("pause")
        save(path, marker)
        return marker

    def restore(value, path):
        events.append("restore")
        save(path, {"restored_status": "RUNNING"})
        return {"restored_status": "RUNNING"}

    monkeypatch.setattr(supervisor, "require_main", lambda: None)
    monkeypatch.setattr(supervisor, "require_registry", lambda *args: None)
    monkeypatch.setattr(supervisor, "require_integration", lambda *args: None)
    monkeypatch.setattr(supervisor, "pause", pause)
    monkeypatch.setattr(supervisor, "restore", restore)
    monkeypatch.setattr(
        supervisor, "metadata", lambda: {"id": "123", "status": "TERMINATED"}
    )
    monkeypatch.setattr(supervisor, "cancel", lambda run: events.append("cancel"))
    monkeypatch.setattr(
        supervisor,
        "run_proof",
        lambda *args: {"id": 1234, "status": "completed", "conclusion": "failure"},
    )
    return folder, marker, events


def test_immediate_external_review_cannot_precede_the_verified_source_pause(
    tmp_path, monkeypatch
):
    folder, marker, events = setup(tmp_path, monkeypatch)
    original = supervisor.save

    def write(path, value):
        original(path, value)
        if path.name == "pause-ready.json":
            events.append("dispatch_after_ready")
            save(folder / "run.json", {"id": 1234})
            save(
                folder / "dispatch-intent.json",
                {
                    "source_pause_verified_at": marker["paused_verified_at"],
                    "requested_at": datetime.now(UTC).isoformat(),
                },
            )
            save(folder / "active-resources-absent.json", {"run_id": "1234"})

    monkeypatch.setattr(supervisor, "save", write)
    supervisor.supervise(tmp_path)
    assert events == ["pause", "dispatch_after_ready", "restore"]
    assert (
        json.loads((tmp_path / "owner-execution-approval.json").read_text())[
            "staging_pause_used"
        ]
        == 1
    )


def test_post_pause_read_failure_restores_the_source_without_a_dispatch(
    tmp_path, monkeypatch
):
    _, _, events = setup(tmp_path, monkeypatch)

    def fail():
        raise RuntimeError("source status unavailable")

    monkeypatch.setattr(supervisor, "metadata", fail)
    with pytest.raises(RuntimeError):
        supervisor.supervise(tmp_path)
    assert events == ["pause", "restore"]


def test_an_existing_dispatch_blocks_the_pause_before_any_source_action(
    tmp_path, monkeypatch
):
    folder, _, events = setup(tmp_path, monkeypatch)
    save(folder / "dispatch-intent.json", {})
    with pytest.raises(ValueError):
        supervisor.supervise(tmp_path)
    assert events == []


def test_reversed_dispatch_time_is_rejected():
    with pytest.raises(ValueError):
        supervisor.validate_intent(
            {"paused_verified_at": "2026-12-31T03:01:00+00:00"},
            {
                "source_pause_verified_at": "2026-12-31T03:01:00+00:00",
                "requested_at": "2026-12-31T03:00:59+00:00",
            },
        )
