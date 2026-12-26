"""Validate bounded JPR-030 operator evidence; never infer an elapsed pilot.

This checker verifies retained measurements and drill identities. It does not
perform a rollout, manufacture observations, or replace independent review.
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Subject(Record):
    source_sha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    lock_sha256: Hash
    image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    configuration_sha256: Hash
    host_image: Annotated[str, Field(pattern=r"^projects/[a-z0-9-]+/global/images/[a-z0-9-]+$")]
    fixture_sha256: Hash


class Sample(Record):
    elapsed_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    rss_mib: Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Observation(Record):
    subject: Subject
    observed_at: datetime
    reviewer: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,62}$")]
    host_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    baseline_host_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    baseline_image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    readiness_seconds: Positive
    idle_samples: Annotated[list[Sample], Field(min_length=31, max_length=3601)]
    cpu_limit: Literal[2]
    memory_limit_mib: Literal[4096]
    baseline_jupyter_seconds: Annotated[list[Positive], Field(min_length=5, max_length=5)]
    candidate_jupyter_seconds: Annotated[list[Positive], Field(min_length=5, max_length=5)]
    baseline_image_bytes: Annotated[int, Field(gt=0)]
    candidate_image_bytes: Annotated[int, Field(gt=0)]
    jupyter_result_sha256: Hash
    marimo_result_sha256: Hash
    expected_result_sha256: Hash
    checks: dict[str, bool]


class Drill(Record):
    subject: Subject
    kind: Literal["restart", "replacement", "restore", "rollback"]
    observed_at: datetime
    reviewer: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,62}$")]
    before_host_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    after_host_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    before_files_sha256: dict[Literal["jupyter", "marimo"], Hash]
    after_files_sha256: dict[Literal["jupyter", "marimo"], Hash]
    accepted_image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    observed_image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    accepted_configuration_sha256: Hash
    observed_configuration_sha256: Hash
    snapshot_id: Annotated[str, Field(max_length=300)] = ""
    checks: dict[str, bool]


class Evidence(Record):
    schema_version: Literal[1]
    project: Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]+-stage$")]
    subject: Subject
    baseline_image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    baseline_configuration_sha256: Hash
    rollback_image_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    rollback_configuration_sha256: Hash
    expected_result_sha256: Hash
    files_sha256: dict[Literal["jupyter", "marimo"], Hash]
    # These are the operator-approved working dates, including holiday decisions.
    working_dates: Annotated[list[date], Field(min_length=5, max_length=5)]
    excluded_working_dates: Annotated[list[date], Field(max_length=10)] = []
    observations: Annotated[list[Observation], Field(max_length=30)]
    drills: Annotated[list[Drill], Field(max_length=4)]


DAILY_CHECKS = {
    "both_editors_ready",
    "loopback_only",
    "anonymous_denied",
    "authenticated_websocket",
    "verified_durable_mount",
    "identical_release_identity",
    "save_reopen",
    "no_secret_leak",
}
DRILL_CHECKS = {
    "both_editors_reconnected",
    "verified_durable_mount",
    "fixture_results_match",
    "no_secret_leak",
}
RESTORE_CHECKS = {
    "verified_durable_mount",
    "fixture_results_match",
    "restored_source_hashes_match",
    "isolated_without_identity",
    "no_secret_leak",
}


def passed(checks: dict[str, bool], expected: set[str]) -> bool:
    return set(checks) == expected and all(value is True for value in checks.values())


def evaluate(evidence: Evidence, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    blockers: set[str] = set()
    dates = evidence.working_dates
    if dates != sorted(set(dates)) or any(day.weekday() >= 5 for day in dates):
        blockers.add("working_calendar_invalid")
    span = (max(dates) - min(dates)).days
    if span > 20 or set(dates) != {
        min(dates) + timedelta(days=index)
        for index in range(min(span, 21) + 1)
        if (min(dates) + timedelta(days=index)).weekday() < 5
        and min(dates) + timedelta(days=index) not in evidence.excluded_working_dates
    }:
        blockers.add("working_calendar_has_unreviewed_gaps")
    observed: set[date] = set()
    for item in evidence.observations:
        if item.observed_at.tzinfo is None or item.observed_at > now:
            blockers.add("observation_time_invalid")
            continue
        day = item.observed_at.astimezone(UTC).date()
        if day in observed or day not in dates:
            blockers.add("observation_day_invalid")
        observed.add(day)
        if item.subject != evidence.subject:
            blockers.add("release_subject_changed")
        if item.host_id != item.baseline_host_id:
            blockers.add("benchmark_host_changed")
        if item.baseline_image_digest != evidence.baseline_image_digest:
            blockers.add("baseline_image_changed")
        samples = item.idle_samples
        elapsed = [sample.elapsed_seconds for sample in samples]
        if (
            elapsed != sorted(set(elapsed))
            or elapsed[0] != 0
            or elapsed[-1] < 1800
            or any(right - left > 61 for left, right in zip(elapsed, elapsed[1:], strict=False))
        ):
            blockers.add("idle_window_incomplete")
        if max(sample.rss_mib for sample in samples) >= 1024:
            blockers.add("idle_memory_budget_exceeded")
        if item.readiness_seconds > 120:
            blockers.add("readiness_budget_exceeded")
        if statistics.median(item.candidate_jupyter_seconds) > (
            statistics.median(item.baseline_jupyter_seconds) * 1.10
        ):
            blockers.add("jupyter_regression_budget_exceeded")
        if item.candidate_image_bytes > item.baseline_image_bytes * 1.15:
            blockers.add("image_growth_budget_exceeded")
        if not (
            item.jupyter_result_sha256
            == item.marimo_result_sha256
            == item.expected_result_sha256
            == evidence.expected_result_sha256
        ):
            blockers.add("fixture_result_mismatch")
        if not passed(item.checks, DAILY_CHECKS):
            blockers.add("daily_safety_check_failed")
    if observed != set(dates):
        blockers.add("five_working_days_incomplete")

    kinds: set[str] = set()
    for drill in evidence.drills:
        if drill.kind in kinds:
            blockers.add("duplicate_drill")
        kinds.add(drill.kind)
        if drill.observed_at.tzinfo is None or drill.observed_at > now:
            blockers.add("drill_time_invalid")
        if drill.subject != evidence.subject:
            blockers.add("drill_subject_changed")
        if set(drill.before_files_sha256) != {"jupyter", "marimo"} or (
            drill.before_files_sha256 != drill.after_files_sha256
            or drill.before_files_sha256 != evidence.files_sha256
        ):
            blockers.add("saved_source_lost")
        if drill.kind in {"replacement", "restore"} and drill.before_host_id == drill.after_host_id:
            blockers.add("replacement_host_not_distinct")
        if drill.kind == "restore" and not drill.snapshot_id.startswith("projects/"):
            blockers.add("restore_snapshot_missing")
        if (
            drill.accepted_image_digest != drill.observed_image_digest
            or drill.accepted_configuration_sha256 != drill.observed_configuration_sha256
            or drill.accepted_image_digest
            != (
                evidence.rollback_image_digest
                if drill.kind == "rollback"
                else evidence.subject.image_digest
            )
            or drill.accepted_configuration_sha256
            != (
                evidence.rollback_configuration_sha256
                if drill.kind == "rollback"
                else evidence.subject.configuration_sha256
            )
        ):
            blockers.add("drill_release_configuration_drift")
        checks = (RESTORE_CHECKS if drill.kind == "restore" else DRILL_CHECKS) | (
            {"forced_unhealthy_candidate", "previous_service_set_restored"}
            if drill.kind == "rollback"
            else set()
        )
        if not passed(drill.checks, checks):
            blockers.add("drill_safety_check_failed")
    if kinds != {"restart", "replacement", "restore", "rollback"}:
        blockers.add("recovery_drills_incomplete")
    return {"schema_version": 1, "qualified": not blockers, "blockers": sorted(blockers)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    try:
        if args.evidence.stat().st_size > 2_000_000:
            raise ValueError
        result = evaluate(Evidence.model_validate_json(args.evidence.read_text()))
    except (ValueError, OSError):
        print("notebook pilot evidence is incomplete or invalid")
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["qualified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
