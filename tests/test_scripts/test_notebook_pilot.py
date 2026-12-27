"""Evidence cannot collapse a live pilot into repeated samples on one day."""

import copy
import json
from datetime import UTC, datetime

import pytest

from scripts.notebook_pilot import DAILY_CHECKS, DRILL_CHECKS, RESTORE_CHECKS, Evidence, evaluate

NOW = datetime(2026, 12, 24, 20, tzinfo=UTC)


def fixture():
    subject = {
        "source_sha": "a" * 40,
        "lock_sha256": "b" * 64,
        "image_digest": "sha256:" + "c" * 64,
        "configuration_sha256": "d" * 64,
        "host_image": "projects/synthetic-stage/global/images/jarvis-host-synthetic",
        "fixture_sha256": "e" * 64,
    }
    dates = ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]
    files = {"jupyter": "f" * 64, "marimo": "a" * 64}
    observation = {
        "subject": subject,
        "observed_at": dates[0] + "T20:00:00Z",
        "reviewer": "operator",
        "host_id": "123",
        "baseline_host_id": "123",
        "readiness_seconds": 30.0,
        "baseline_image_digest": "sha256:" + "1" * 64,
        "idle_samples": [{"elapsed_seconds": float(i * 60), "rss_mib": 200.0} for i in range(31)],
        "cpu_limit": 2,
        "memory_limit_mib": 4096,
        "baseline_jupyter_seconds": [1.0] * 5,
        "candidate_jupyter_seconds": [1.05] * 5,
        "baseline_image_bytes": 1000,
        "candidate_image_bytes": 1100,
        "jupyter_result_sha256": "2" * 64,
        "marimo_result_sha256": "2" * 64,
        "expected_result_sha256": "2" * 64,
        "checks": dict.fromkeys(DAILY_CHECKS, True),
    }
    evidence = {
        "schema_version": 1,
        "project": "synthetic-stage",
        "subject": subject,
        "baseline_image_digest": observation["baseline_image_digest"],
        "baseline_configuration_sha256": "3" * 64,
        "rollback_image_digest": subject["image_digest"],
        "rollback_configuration_sha256": subject["configuration_sha256"],
        "expected_result_sha256": "2" * 64,
        "files_sha256": files,
        "working_dates": dates,
        "observations": [],
        "drills": [],
    }
    for day in dates:
        item = copy.deepcopy(observation)
        item["observed_at"] = day + "T20:00:00Z"
        evidence["observations"].append(item)
    for kind in ("restart", "replacement", "restore", "rollback"):
        image = evidence["rollback_image_digest"] if kind == "rollback" else subject["image_digest"]
        config = (
            evidence["rollback_configuration_sha256"]
            if kind == "rollback"
            else subject["configuration_sha256"]
        )
        checks = (RESTORE_CHECKS if kind == "restore" else DRILL_CHECKS) | (
            {"forced_unhealthy_candidate", "previous_service_set_restored"}
            if kind == "rollback"
            else set()
        )
        evidence["drills"].append(
            {
                "subject": subject,
                "kind": kind,
                "observed_at": dates[-1] + "T20:00:00Z",
                "reviewer": "operator",
                "before_host_id": "123",
                "after_host_id": "456",
                "before_files_sha256": dict(files),
                "after_files_sha256": dict(files),
                "accepted_image_digest": image,
                "observed_image_digest": image,
                "accepted_configuration_sha256": config,
                "observed_configuration_sha256": config,
                "snapshot_id": "projects/synthetic-stage/global/snapshots/qualification",
                "checks": dict.fromkeys(checks, True),
            }
        )
    return copy.deepcopy(evidence)


def result(raw):
    return evaluate(Evidence.model_validate_json(json.dumps(raw)), now=NOW)


def test_complete_synthetic_evidence_contract_passes():
    # This validates the checker only; these fixtures are never live receipts.
    assert result(fixture()) == {"schema_version": 1, "qualified": True, "blockers": []}


def test_rollback_cannot_substitute_the_performance_baseline():
    raw = fixture()
    rollback = next(row for row in raw["drills"] if row["kind"] == "rollback")
    rollback["accepted_image_digest"] = rollback["observed_image_digest"] = raw[
        "baseline_image_digest"
    ]
    rollback["accepted_configuration_sha256"] = rollback["observed_configuration_sha256"] = raw[
        "baseline_configuration_sha256"
    ]
    assert "drill_release_configuration_drift" in result(raw)["blockers"]


def test_rollback_subject_is_required_without_inference():
    raw = fixture()
    del raw["rollback_image_digest"]
    with pytest.raises(ValueError):
        result(raw)


def test_isolated_restore_requires_identity_and_saved_source_checks():
    raw = fixture()
    restore = next(row for row in raw["drills"] if row["kind"] == "restore")
    restore["checks"] = dict.fromkeys(DRILL_CHECKS, True)
    assert "drill_safety_check_failed" in result(raw)["blockers"]


@pytest.mark.parametrize(
    "fault,blocker",
    [
        ("missing_day", "five_working_days_incomplete"),
        ("same_day", "observation_day_invalid"),
        ("future", "observation_time_invalid"),
        ("short_window", "idle_window_incomplete"),
        ("memory", "idle_memory_budget_exceeded"),
        ("readiness", "readiness_budget_exceeded"),
        ("regression", "jupyter_regression_budget_exceeded"),
        ("growth", "image_growth_budget_exceeded"),
        ("fixture", "fixture_result_mismatch"),
        ("host", "benchmark_host_changed"),
        ("subject", "release_subject_changed"),
        ("source_lost", "saved_source_lost"),
        ("replacement", "replacement_host_not_distinct"),
        ("restore", "restore_snapshot_missing"),
        ("rollback", "drill_release_configuration_drift"),
    ],
)
def test_incomplete_or_failed_pilot_never_qualifies(fault, blocker):
    raw = fixture()
    item = raw["observations"][0]
    if fault == "missing_day":
        raw["observations"].pop()
    elif fault == "same_day":
        raw["observations"][1]["observed_at"] = item["observed_at"]
    elif fault == "future":
        item["observed_at"] = "2027-01-01T20:00:00Z"
    elif fault == "short_window":
        item["idle_samples"][-1]["elapsed_seconds"] = 1799.0
    elif fault == "memory":
        item["idle_samples"][0]["rss_mib"] = 1024.0
    elif fault == "readiness":
        item["readiness_seconds"] = 121.0
    elif fault == "regression":
        item["candidate_jupyter_seconds"] = [1.11] * 5
    elif fault == "growth":
        item["candidate_image_bytes"] = 1151
    elif fault == "fixture":
        item["marimo_result_sha256"] = "9" * 64
    elif fault == "host":
        item["baseline_host_id"] = "789"
    elif fault == "subject":
        item["subject"]["source_sha"] = "9" * 40
    elif fault == "source_lost":
        raw["drills"][0]["after_files_sha256"]["marimo"] = "9" * 64
    elif fault == "replacement":
        raw["drills"][1]["after_host_id"] = "123"
    elif fault == "restore":
        raw["drills"][2]["snapshot_id"] = ""
    elif fault == "rollback":
        raw["drills"][3]["observed_configuration_sha256"] = "9" * 64
    report = result(raw)
    assert not report["qualified"] and blocker in report["blockers"]
