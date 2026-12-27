"""Strict research request, build and publication contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from jobs.common.data_access.models import DataAccessError, Model, Name
from jobs.common.point_in_time.models import TemporalEvidence, TemporalPlan
from jobs.common.profiles import ProfileIdentity
from jobs.common.resources import resource_class

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
ImageDigest = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
Commit = Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]
RunId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class ResearchError(DataAccessError):
    pass


class CatalogEntry(Model):
    description: str = Field(min_length=1, max_length=500)
    owner: Name
    license: str = Field(min_length=1, max_length=200)
    quality: Literal["validated", "provisional", "quarantined"]
    calendar: Name
    adjustments: Literal["unadjusted", "point_in_time_adjusted", "not_applicable"]
    classification: Literal["public", "internal", "restricted", "unknown"] = "unknown"
    license_restrictions: tuple[Name, ...] = ()
    freshness_sla_seconds: Annotated[int, Field(ge=1, le=31536000)] | None = None


class InputPin(Model):
    role: Name
    universe_role: Name | None = None
    dataset: Name
    partition: date
    known_at: datetime
    snapshot_id: str = Field(min_length=1, max_length=200)
    checksum: Digest
    contract_hash: Digest
    mapping_hash: Digest
    source_revision: str = Field(min_length=1, max_length=200)
    published_at: datetime
    documentation: CatalogEntry

    @field_validator("known_at", "published_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("research times must be timezone aware")
        return value.astimezone(UTC)


class ResearchRequest(Model):
    schema_version: Literal[1] = 1
    run_id: RunId
    project: Name
    actor: Name
    environment: Literal["dev", "stage", "prod"]
    run_date: date
    known_at: datetime
    mode: Literal["as_known", "restatement"]
    resource_class: str
    code_commit: Commit
    code_tree_hash: Digest
    dependency_lock_hash: Digest
    image_digest: ImageDigest
    image_reference: str
    expected_runtime_hash: Digest | None = None
    cache_mode: Literal["off", "use", "refresh", "bypass"] = "off"
    runtime_profile: ProfileIdentity | None = None
    entrypoint: str = Field(
        pattern=r"^rp_[a-z0-9_]+\.[a-zA-Z_][a-zA-Z0-9_.]*:[a-zA-Z_][a-zA-Z0-9_]*$"
    )
    parameters: dict[str, Any]
    seed: int = Field(ge=0, le=2**32 - 1)
    universe_role: Name
    corporate_actions_role: Name | None = None
    inputs: tuple[InputPin, ...] = Field(min_length=2, max_length=3662)
    point_in_time: TemporalPlan | None = None

    @model_serializer(mode="wrap")
    def wire(self, handler: SerializerFunctionWrapHandler) -> dict:
        value = handler(self)
        if self.cache_mode == "off":
            value.pop("cache_mode", None)
        return value

    @field_validator("known_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return InputPin.utc(value)

    @model_validator(mode="after")
    def safeguards(self) -> ResearchRequest:
        resource_class(self.resource_class)
        if self.runtime_profile is not None:
            self.runtime_profile.allows(self.resource_class)
            if self.runtime_profile.lock_hash != self.dependency_lock_hash:
                raise ValueError("research lock differs from runtime profile")
        elif self.resource_class == "gpu-l4":
            raise ValueError("accelerator requests require a pinned runtime profile")
        if self.image_reference.rsplit("@", 1)[-1] != self.image_digest:
            raise ValueError("image reference must resolve to the recorded digest")
        if self.known_at > datetime.now(UTC):
            raise ValueError("future research knowledge cutoff")
        if (
            self.point_in_time is None
            and self.mode == "as_known"
            and self.known_at.date() > self.run_date
        ):
            raise ValueError("later knowledge requires explicit restatement")
        roles = [item.role for item in self.inputs]
        if len(set(roles)) != len(roles) or self.universe_role not in roles:
            raise ValueError("research needs unique roles and an explicit universe input")
        calendars = {item.documentation.calendar for item in self.inputs}
        if self.point_in_time is None and calendars != {"UTC_calendar"}:
            raise ValueError("research v1 needs explicitly harmonized UTC_calendar sources")
        universe_roles = {self.universe_role} | {
            item.universe_role for item in self.inputs if item.universe_role is not None
        }
        if not universe_roles <= set(roles):
            raise ValueError("every data input needs its referenced historical universe")
        by_role = {item.role: item for item in self.inputs}
        for item in self.inputs if self.point_in_time is None else ():
            if item.role in universe_roles or item.role == self.corporate_actions_role:
                continue
            universe = by_role[item.universe_role or self.universe_role]
            if universe.known_at > datetime.combine(item.partition, datetime.min.time(), UTC) or (
                universe.partition not in {item.partition, item.partition - timedelta(days=1)}
            ):
                raise ValueError("historical data cannot use a later or stale universe")
        if any(
            item.documentation.adjustments == "point_in_time_adjusted" for item in self.inputs
        ) and (self.corporate_actions_role not in roles):
            raise ValueError("adjusted prices require a pinned corporate-action input")
        for item in self.inputs:
            if (
                item.partition > self.run_date
                or item.known_at > self.known_at
                or item.published_at > item.known_at
                or item.documentation.quality != "validated"
                or item.documentation.calendar == "unspecified"
            ):
                raise ValueError("future, unqualified or undocumented research input")
            if (
                self.point_in_time is None
                and item.role == self.universe_role
                and item.known_at > datetime.combine(self.run_date, datetime.min.time(), UTC)
            ):
                raise ValueError("universe must be known by the logical day open")
        if self.point_in_time is not None:
            decision = self.point_in_time.session(
                self.point_in_time.decision_calendar, self.run_date
            )
            if self.mode == "as_known" and self.known_at > decision.closes_at:
                raise ValueError("later knowledge requires explicit restatement")
        raw = json.dumps(self.parameters, allow_nan=False)
        if len(raw) > 16384 or any(
            key.lower() in raw.lower()
            for key in ("password", "credential", "secret_value", "access_token", "private_key")
        ):
            raise ValueError("parameters must be bounded non-secret JSON")
        return self


class BuildContract(Model):
    schema_version: Literal[1] = 1
    project: Name
    entrypoint: str
    code_commit: Commit
    code_tree_hash: Digest
    dependency_lock_hash: Digest
    source_files: dict[str, Digest]


class OutputReference(Model):
    uri: str = Field(min_length=1, max_length=2048)
    sha256: Digest
    bytes: int = Field(ge=1)


class CacheEvidence(Model):
    state: Literal["hit", "miss", "refresh", "bypass", "nondeterministic", "disabled"]
    key: Digest | None = None
    record_id: RunId | None = None
    producer_run_id: RunId | None = None

    @model_validator(mode="after")
    def complete(self) -> CacheEvidence:
        populated = self.state in {"hit", "miss", "refresh"}
        if populated != all(
            x is not None for x in (self.key, self.record_id, self.producer_run_id)
        ):
            raise ValueError("cache evidence lacks a complete immutable identity")
        if not populated and any(
            x is not None for x in (self.key, self.record_id, self.producer_run_id)
        ):
            raise ValueError("disabled cache evidence cannot claim a reused record")
        return self


class RunManifest(Model):
    schema_version: Literal[1] = 1
    request: ResearchRequest
    code: BuildContract
    started_at: datetime
    completed_at: datetime
    runtime: dict[str, str]
    runtime_hash: Digest
    inputs: tuple[InputPin, ...]
    metrics: dict[str, float]
    outputs: tuple[OutputReference, ...] = Field(min_length=1)
    point_in_time: TemporalEvidence | None = None
    result_cache: CacheEvidence | None = None

    @model_serializer(mode="wrap")
    def wire(self, handler: SerializerFunctionWrapHandler) -> dict:
        value = handler(self)
        if self.result_cache is None:
            value.pop("result_cache", None)
        return value

    @field_validator("started_at", "completed_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return InputPin.utc(value)

    @model_validator(mode="after")
    def complete(self) -> RunManifest:
        from jobs.common.data_access.contracts import canonical_json

        allowed = {
            "off": {"disabled"},
            "bypass": {"bypass"},
            "use": {"hit", "miss", "nondeterministic"},
            "refresh": {"refresh", "nondeterministic"},
        }
        if self.result_cache is None:
            if self.request.cache_mode != "off":
                raise ValueError("run lacks its requested cache execution evidence")
        elif self.result_cache.state not in allowed[self.request.cache_mode]:
            raise ValueError("cache evidence differs from the run request")

        if hashlib.sha256(canonical_json(self.runtime)).hexdigest() != self.runtime_hash:
            raise ValueError("runtime inventory hash mismatch")
        if any(
            getattr(self.code, field) != getattr(self.request, field)
            for field in (
                "project",
                "entrypoint",
                "code_commit",
                "code_tree_hash",
                "dependency_lock_hash",
            )
        ):
            raise ValueError("manifest code differs from request")
        if self.inputs != self.request.inputs or self.completed_at < self.started_at:
            raise ValueError("incomplete research lineage or invalid completion time")
        if self.request.point_in_time is not None:
            if (
                self.point_in_time is None
                or self.point_in_time.policy_hash != self.request.point_in_time.policy_hash
                or self.point_in_time.tzdata_version != self.request.point_in_time.tzdata_version
            ):
                raise ValueError("manifest lacks matching temporal validation evidence")
            universe_roles = {self.request.universe_role} | {
                p.universe_role for p in self.inputs if p.universe_role
            }
            if {m.role for m in self.point_in_time.memberships} != universe_roles or len(
                self.point_in_time.memberships
            ) != len(universe_roles):
                raise ValueError("manifest membership evidence differs from input roles")
            for member in self.point_in_time.memberships:
                sessions = [
                    self.request.point_in_time.session(p.documentation.calendar, p.partition)
                    for p in self.inputs
                    if p.role not in universe_roles
                    and p.role not in self.request.point_in_time.calendar_inputs.values()
                    and (p.universe_role or self.request.universe_role) == member.role
                ]
                if not sessions or member.as_of != min(s.opens_at for s in sessions):
                    raise ValueError("manifest historical-membership cutoff differs from request")
        elif self.point_in_time is not None:
            raise ValueError("temporal evidence has no corresponding request plan")
        if any(value != value or abs(value) == float("inf") for value in self.metrics.values()):
            raise ValueError("metrics must be finite")
        return self
