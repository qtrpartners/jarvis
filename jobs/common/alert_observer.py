"""Export reviewed operational facts; absent/stale evidence is never healthy.

This reads operational evidence, not market data. Source collection and approval
remain explicit; file mtimes and missing fields cannot manufacture review facts.
"""

from __future__ import annotations

import os
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field

from jobs.common.metrics import emit
from jobs.common.service_objectives import Contract, Measurements, Policy, review

POLICY = Policy.model_validate_json(
    Path(__file__).with_name("service-objectives.v1.json").read_text()
)
CHECKS = ("backup", "credentials", "dependencies", "deployment")


class Credential(Contract):
    logical_id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")
    expires_at: AwareDatetime


class Deployment(Contract):
    role: Literal["control", "feed", "notebook"]
    identity_kind: Literal["registry_manifest_digest", "image_config_digest"]
    desired_image: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    observed_image: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    desired_config: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed_config: str = Field(pattern=r"^[0-9a-f]{64}$")


class Guardrails(Contract):
    observed_at: AwareDatetime
    evidence_reference: str = Field(min_length=1, max_length=500)
    backup_last_success: AwareDatetime | None = None
    backup_latest_state: Literal["succeeded", "failed", "running"] | None = None
    keyless_only: bool | None = Field(default=None, strict=True)
    credentials: tuple[Credential, ...] | None = Field(default=None, max_length=64)
    dependency_reviewed_at: AwareDatetime | None = None
    critical_vulnerabilities_overdue: int | None = Field(default=None, strict=True, ge=0)
    deployments: tuple[Deployment, ...] | None = Field(default=None, max_length=3)


class Evidence(Contract):
    schema_version: Literal[1] = 1
    environment: Literal["dev", "stage", "prod"]
    service_objectives: Measurements | None = None
    guardrails: Guardrails | None = None


def elapsed(stamp: datetime, now: datetime) -> float:
    value = (now - stamp).total_seconds()
    if value < 0:
        raise ValueError("future evidence cannot establish coverage")
    return value


def assess_guardrails(facts: Guardrails, now: datetime) -> dict[str, int | None]:
    result: dict[str, int | None] = dict.fromkeys(CHECKS)
    if elapsed(facts.observed_at, now) > 900:
        return result
    if facts.backup_last_success is not None and facts.backup_latest_state is not None:
        age = elapsed(facts.backup_last_success, now)
        emit("ops_backup_age_seconds", age)
        result["backup"] = (
            2 if facts.backup_latest_state == "failed" or age > 172800 else 1 if age > 93600 else 0
        )
    if facts.keyless_only is True and facts.credentials == ():
        result["credentials"] = 0  # Explicitly evidenced keyless inventory, not missing expiry.
    elif facts.keyless_only is False and facts.credentials:
        if len({item.logical_id for item in facts.credentials}) != len(facts.credentials):
            raise ValueError("credential inventory repeats an identity")
        remaining = min((item.expires_at - now).total_seconds() for item in facts.credentials)
        emit("ops_credential_remaining_seconds", max(0, remaining))
        result["credentials"] = 2 if remaining <= 86400 else 1 if remaining <= 604800 else 0
    if (
        facts.dependency_reviewed_at is not None
        and facts.critical_vulnerabilities_overdue is not None
    ):
        age = elapsed(facts.dependency_reviewed_at, now)
        emit("ops_dependency_review_age_seconds", age)
        result["dependencies"] = (
            2
            if facts.critical_vulnerabilities_overdue or age > 3888000
            else 1
            if age > 2678400
            else 0
        )
    if facts.deployments is not None and {item.role for item in facts.deployments} == {
        "control",
        "feed",
        "notebook",
    }:
        result["deployment"] = (
            2
            if any(
                item.desired_image != item.observed_image
                or item.desired_config != item.observed_config
                for item in facts.deployments
            )
            else 0
        )
    return result


def export(evidence: Evidence | None, environment: str, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    report = None
    guards: dict[str, int | None] = dict.fromkeys(CHECKS)
    if evidence is not None and evidence.environment == environment:
        if (
            evidence.service_objectives is not None
            and evidence.service_objectives.environment == environment
        ):
            try:
                candidate = review(POLICY, evidence.service_objectives, now=now)
                if not candidate["stale"]:
                    report = candidate
            except (ValueError, TypeError):
                pass
        if evidence.guardrails is not None:
            with suppress(ValueError, TypeError):
                guards = assess_guardrails(evidence.guardrails, now)
    rows = (
        {(row["objective"], row["stream"]): row for row in report["objectives"]} if report else {}
    )
    known = True
    for objective, definition in POLICY.objectives.items():
        for stream in definition.streams:
            row = rows.get((objective, stream), {})
            observed = row.get("state", "unknown") != "unknown" and not row.get("unknown", 0)
            labels = {"objective": objective, "stream": stream}
            emit("slo_evidence_known", int(observed), **labels)
            known = known and observed
            if observed and row.get("consumed_fraction") is not None:
                emit("slo_budget_consumed_ratio", float(row["consumed_fraction"]), **labels)
            if row.get("state") == "invariant_breach":
                emit("slo_guardrail_breaches", 1, **labels)
    for check, severity in guards.items():
        emit("ops_guardrail_known", int(severity is not None), check=check)
        if severity is not None:
            emit("ops_guardrail_severity", severity, check=check)
        known = known and severity is not None
    emit("collector_up", int(known), component="alerts")
    return known


def observe_file(path: Path | None = None) -> bool:
    selected = path or Path(
        os.environ.get("RP_ALERT_EVIDENCE_FILE", "/data/operations/alert-evidence.json")
    )
    evidence = None
    try:
        if path is None and not selected.resolve().is_relative_to(Path("/data/operations")):
            raise ValueError("operational evidence must stay inside its approved mount")
        if selected.is_symlink() or selected.stat().st_size > 1_000_000:
            raise ValueError("operational evidence exceeds the file contract")
        evidence = Evidence.model_validate_json(selected.read_text())
    except (OSError, ValueError):
        pass
    return export(evidence, os.environ.get("RP_ENV", "dev"))
