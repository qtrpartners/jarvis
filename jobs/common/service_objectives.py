"""Offline service-objective policy and conservative error-budget review.

Consumes reviewed aggregate operational measurements. Does not collect telemetry,
change deployments, query market data, or infer missing observations.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Count = Annotated[int, Field(strict=True, ge=0)]
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Schedule(Contract):
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    weekdays: tuple[int, ...] = Field(min_length=1, max_length=7)
    freshness_grace_seconds: int = Field(gt=0)

    @field_validator("weekdays")
    @classmethod
    def valid_days(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(value)) != len(value) or not set(value) <= set(range(7)):
            raise ValueError("weekdays must be unique Monday=0 through Sunday=6")
        return value

    def expected(self, start: datetime, end: datetime) -> int:
        day = start.replace(hour=0, minute=0, second=0, microsecond=0)
        count = 0
        while day < end:
            release = day.replace(hour=self.hour, minute=self.minute)
            if start <= release < end and release.weekday() in self.weekdays:
                count += 1
            day += timedelta(days=1)
        return count


class Objective(Contract):
    target_bps: int = Field(strict=True, ge=1, le=10000)
    unit: Literal[
        "scheduled_partition",
        "minute",
        "success_claim",
        "incident",
        "gap",
        "recovery",
        "rollback",
        "page",
        "allocation",
    ]
    streams: tuple[Name, ...] = Field(min_length=1)
    owner: Name
    runbook: str = Field(pattern=r"^docs/[a-z0-9-]+\.md$")
    measurement_mode: Literal["continuous", "event"]
    threshold_seconds: int | None = Field(default=None, gt=0)

    @field_validator("streams")
    @classmethod
    def unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("objective streams cannot be duplicated")
        return value


class Policy(Contract):
    schema_version: Literal[1]
    policy_id: Literal["service-objectives-v1"]
    status: Literal["engineering_targets_live_measurement_pending"]
    window_days: Literal[30]
    timezone: Literal["UTC"]
    environments: tuple[Literal["prod"], ...]
    review_owner: Name
    review_interval_days: int = Field(gt=0, le=30)
    freeze_consumed_bps: int = Field(gt=0, le=10000)
    resume_minimum_healthy_hours: int = Field(ge=24)
    schedules: dict[Name, Schedule]
    objectives: dict[Name, Objective] = Field(min_length=1)

    @model_validator(mode="after")
    def schedule_coverage(self) -> Policy:
        for objective in self.objectives.values():
            if (
                objective.unit == "scheduled_partition"
                and not set(objective.streams) <= self.schedules.keys()
            ):
                raise ValueError("scheduled objectives must resolve a release timetable")
        return self


class Observation(Contract):
    objective: Name
    stream: Name
    eligible: Count
    good: Count
    unknown: Count
    evidence_reference: str = Field(min_length=1, max_length=500, pattern=r"^[^\r\n]+$")

    @model_validator(mode="after")
    def accounting(self) -> Observation:
        if self.good + self.unknown > self.eligible:
            raise ValueError("good and unknown observations must fit the eligible population")
        return self


class Measurements(Contract):
    schema_version: Literal[1]
    policy_id: Literal["service-objectives-v1"]
    environment: Literal["dev", "stage", "prod"]
    window_start: datetime
    window_end: datetime
    generated_at: datetime
    observations: tuple[Observation, ...]

    @field_validator("window_start", "window_end", "generated_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("measurement times require explicit timezones")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def interval(self) -> Measurements:
        if self.window_end - self.window_start != timedelta(days=30):
            raise ValueError("review requires a complete half-open 30-day window")
        if self.generated_at < self.window_end:
            raise ValueError("cannot report an unfinished measurement window")
        keys = [(item.objective, item.stream) for item in self.observations]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate objective/stream measurement")
        return self


def load_policy(path: Path) -> Policy:
    return Policy.model_validate_json(path.read_text())


def review(policy: Policy, measurements: Measurements, *, now: datetime | None = None) -> dict:
    """Return review guidance, never an automatic deployment authorization."""
    now = now or datetime.now(UTC)
    if measurements.generated_at > now or measurements.window_end > now:
        raise ValueError("future operational evidence is invalid")
    if measurements.generated_at - measurements.window_end > timedelta(days=1):
        raise ValueError("measurement generation must follow window close within one day")
    stale = now - measurements.window_end > timedelta(days=policy.review_interval_days)
    configured = {
        (name, stream): objective
        for name, objective in policy.objectives.items()
        for stream in objective.streams
    }
    observed = {(item.objective, item.stream): item for item in measurements.observations}
    if not observed.keys() <= configured.keys():
        raise ValueError("measurement names an undeclared objective or stream")
    rows = []
    for key, objective in configured.items():
        item = observed.get(key)
        row: dict = {
            "objective": key[0],
            "stream": key[1],
            "owner": objective.owner,
            "runbook": objective.runbook,
            "target_bps": objective.target_bps,
        }
        if item is None:
            rows.append(row | {"state": "unknown", "reason": "missing_measurement"})
            continue
        if objective.unit == "minute":
            expected = policy.window_days * 24 * 60
        elif objective.unit == "scheduled_partition":
            expected = policy.schedules[key[1]].expected(
                measurements.window_start, measurements.window_end
            )
        else:
            expected = item.eligible
        if item.eligible != expected:
            raise ValueError("eligible population differs from the complete declared timetable")
        bad = item.eligible - item.good - item.unknown
        allowed = Decimal(item.eligible) * Decimal(10000 - objective.target_bps) / 10000
        consumed = Decimal(bad + item.unknown)
        fraction = consumed / allowed if allowed else None
        if objective.target_bps == 10000 and bad:
            state = "invariant_breach"
        elif item.unknown or (not item.eligible and objective.measurement_mode == "continuous"):
            state = "unknown"
        elif not item.eligible:
            state = "no_events"
        elif consumed > 0 and consumed >= allowed:
            state = "exhausted"
        elif fraction is not None and fraction * 10000 >= policy.freeze_consumed_bps:
            state = "reliability_only"
        else:
            state = "within_budget"
        rows.append(
            row
            | {
                "state": state,
                "eligible": item.eligible,
                "good": item.good,
                "bad": bad,
                "unknown": item.unknown,
                "allowed_bad": str(allowed),
                "remaining_budget": str(allowed - consumed),
                "consumed_fraction": str(fraction) if fraction is not None else None,
                "evidence_reference": item.evidence_reference,
            }
        )
    blockers = {"unknown", "invariant_breach", "exhausted", "reliability_only"}
    restricted = stale or any(row["state"] in blockers for row in rows)
    return {
        "schema_version": 1,
        "policy_id": policy.policy_id,
        "environment": measurements.environment,
        "window_start": measurements.window_start.isoformat(),
        "window_end": measurements.window_end.isoformat(),
        "reviewed_at": now.isoformat(),
        "stale": stale,
        "scope": "production_review"
        if measurements.environment in policy.environments
        else "non_production_exercise",
        "release_guidance": "reliability_only" if restricted else "normal_review",
        "production_authorization": False,
        "objectives": rows,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--measurements", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = review(
            load_policy(args.policy),
            Measurements.model_validate_json(args.measurements.read_text()),
        )
    except (OSError, ValueError):
        parser.exit(2, "invalid service-objective policy or measurement evidence\n")
    print(json.dumps(output, indent=2))
    return 0 if output["release_guidance"] == "normal_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())
