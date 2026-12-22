"""Service budgets preserve low-volume misses, unknowns and calendar boundaries."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from jobs.common.service_objectives import Measurements, load_policy, review

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "config/operations/service-objectives.v1.json"
END = datetime(2026, 12, 21, tzinfo=UTC)


@pytest.fixture
def policy():
    return load_policy(POLICY)


@pytest.fixture
def measurements(policy):
    start = END - timedelta(days=30)
    observations = []
    for name, objective in policy.objectives.items():
        for stream in objective.streams:
            eligible = (
                43200
                if objective.unit == "minute"
                else policy.schedules[stream].expected(start, END)
                if objective.unit == "scheduled_partition"
                else 1
            )
            observations.append(
                {
                    "objective": name,
                    "stream": stream,
                    "eligible": eligible,
                    "good": eligible,
                    "unknown": 0,
                    "evidence_reference": "synthetic-policy-test-only",
                }
            )
    return {
        "schema_version": 1,
        "policy_id": policy.policy_id,
        "environment": "stage",
        "window_start": start.isoformat(),
        "window_end": END.isoformat(),
        "generated_at": END.isoformat(),
        "observations": observations,
    }


def score(policy, measurements):
    return review(policy, Measurements.model_validate(measurements), now=END)


def item(measurements, objective, stream=None):
    return next(
        row
        for row in measurements["observations"]
        if row["objective"] == objective and (stream is None or row["stream"] == stream)
    )


def result(report, objective, stream=None):
    return next(
        row
        for row in report["objectives"]
        if row["objective"] == objective and (stream is None or row["stream"] == stream)
    )


def test_policy_runbooks_and_dag_schedules_resolve(policy):
    assert len(policy.objectives) == 14
    for objective in policy.objectives.values():
        assert (ROOT / objective.runbook).is_file()
    for name, schedule in policy.schedules.items():
        tree = ast.parse((ROOT / "dags" / (name + ".py")).read_text())
        cron = next(
            keyword.value.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            for keyword in node.keywords
            if keyword.arg == "schedule"
        )
        assert cron.split()[:2] == [str(schedule.minute), str(schedule.hour)]
        assert schedule.weekdays == tuple(range(5 if cron.endswith("1-5") else 7))


def test_complete_review_never_authorizes_production(policy, measurements):
    report = score(policy, measurements)
    assert report["release_guidance"] == "normal_review"
    assert report["production_authorization"] is False
    assert report["scope"] == "non_production_exercise"


def test_one_daily_miss_exhausts_fractional_budget(policy, measurements):
    item(measurements, "scheduled_freshness")["good"] -= 1
    report = score(policy, measurements)
    row = result(report, "scheduled_freshness")
    assert row["allowed_bad"] == "0.3"
    assert row["state"] == "exhausted"
    assert report["release_guidance"] == "reliability_only"
    # Other streams cannot dilute the failed stream's denominator.
    assert result(report, "scheduled_freshness", "daily_pnl")["state"] == "within_budget"


@pytest.mark.parametrize(
    "misses,state",
    [(107, "within_budget"), (108, "reliability_only"), (216, "exhausted"), (217, "exhausted")],
)
def test_control_budget_boundaries(policy, measurements, misses, state):
    item(measurements, "control_availability")["good"] -= misses
    assert result(score(policy, measurements), "control_availability")["state"] == state


@pytest.mark.parametrize(
    "objective",
    [
        "publication_integrity",
        "feed_detection",
        "metadata_recovery",
        "metadata_rpo",
        "published_data_recovery",
        "rollback_recovery",
        "critical_alert_acknowledgement",
        "research_provenance",
        "remote_compute_attribution",
    ],
)
def test_zero_tolerance_guards(policy, measurements, objective):
    item(measurements, objective)["good"] -= 1
    row = result(score(policy, measurements), objective)
    assert row["state"] == "invariant_breach"


def test_unknown_and_missing_evidence_cannot_be_green(policy, measurements):
    row = item(measurements, "control_availability")
    row["unknown"] = 1
    row["good"] -= 1
    measurements["observations"].remove(item(measurements, "feed_freshness"))
    report = score(policy, measurements)
    assert result(report, "control_availability")["state"] == "unknown"
    assert result(report, "feed_freshness")["state"] == "unknown"
    assert report["release_guidance"] == "reliability_only"


def test_no_incidents_is_not_recovery_evidence(policy, measurements):
    row = item(measurements, "metadata_recovery")
    row.update(eligible=0, good=0)
    assert result(score(policy, measurements), "metadata_recovery")["state"] == "no_events"
    assert score(policy, measurements)["production_authorization"] is False


def test_known_integrity_breach_is_not_hidden_by_unknown_coverage(policy, measurements):
    item(measurements, "publication_integrity").update(eligible=2, good=0, unknown=1)
    row = result(score(policy, measurements), "publication_integrity")
    assert row["state"] == "invariant_breach"
    assert row["bad"] == 1 and row["unknown"] == 1


@pytest.mark.parametrize(
    "fault",
    [
        "dropped_slot",
        "unknown_stream",
        "duplicate",
        "bool_count",
        "negative",
        "overcount",
        "short_window",
        "naive_time",
        "future",
        "late_generation",
    ],
)
def test_invalid_measurements_fail(policy, measurements, fault):
    row = item(measurements, "scheduled_completion")
    if fault == "dropped_slot":
        row.update(eligible=row["eligible"] - 1, good=row["good"] - 1)
    elif fault == "unknown_stream":
        row["stream"] = "unregistered"
    elif fault == "duplicate":
        measurements["observations"].append(dict(row))
    elif fault == "bool_count":
        row["eligible"] = True
    elif fault == "negative":
        row["unknown"] = -1
    elif fault == "overcount":
        row["good"] += 1
    elif fault == "short_window":
        measurements["window_start"] = (END - timedelta(days=29)).isoformat()
    elif fault == "naive_time":
        measurements["window_end"] = "2026-12-21T00:00:00"
    elif fault == "future":
        measurements["generated_at"] = (END + timedelta(seconds=1)).isoformat()
    else:
        measurements["generated_at"] = (END + timedelta(days=2)).isoformat()
    with pytest.raises((ValueError, ValidationError)):
        score(policy, measurements)


def test_stale_report_restricts_releases(policy, measurements):
    report = review(policy, Measurements.model_validate(measurements), now=END + timedelta(days=8))
    assert report["stale"]
    assert report["release_guidance"] == "reliability_only"


def test_risk_release_calendar_keeps_monday_and_excludes_weekend(policy):
    schedule = policy.schedules["nightly_risk"]
    friday = datetime(2026, 12, 18, 5, tzinfo=UTC)
    monday = friday + timedelta(days=3)
    assert schedule.expected(friday, monday) == 1
    assert schedule.expected(friday + timedelta(seconds=1), monday) == 0
    assert schedule.expected(monday, monday + timedelta(seconds=1)) == 1


def test_cli_emits_unknown_scorecard_and_fails_closed(tmp_path, measurements):
    measurements["observations"] = []
    # Use a just-closed window, independent of the wall clock running this test.
    current = datetime.now(UTC)
    measurements.update(
        window_start=(current - timedelta(days=30)).isoformat(),
        window_end=current.isoformat(),
        generated_at=current.isoformat(),
    )
    path = tmp_path / "operational-measurements.json"
    path.write_text(json.dumps(measurements))
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.service_objectives",
            "--policy",
            str(POLICY),
            "--measurements",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["release_guidance"] == "reliability_only"
