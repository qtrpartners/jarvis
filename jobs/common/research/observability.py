"""Scoped research status: stale/unknown evidence and estimated costs stay explicit."""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Model, Name, Source
from jobs.common.research.governance import SEARCH_PATH, Controls, Identity, reject
from jobs.common.research.meter import cgroup_sample
from jobs.common.resources import resource_class


class Usage(Model):
    resource_class: Literal["small", "medium", "large-memory", "gpu-l4"]
    elapsed_seconds: float = Field(gt=0, le=86400, allow_inf_nan=False)
    cpu_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    peak_memory_bytes: int | None = Field(default=None, ge=0)
    cpu_quota: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    memory_limit_bytes: int | None = Field(default=None, gt=0)
    gpu_utilization_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    source: Literal["cgroup_v1", "cgroup_v2", "unavailable"]
    cloud: Literal["gcp", "aws", "azure", "local"]
    region: str = Field(pattern=r"^[a-z0-9-]{1,63}$")


class StorageHealth(Model):
    state: Literal["healthy", "warning", "unavailable"]
    mounted: bool
    capacity_bytes: int | None = Field(default=None, gt=0)
    available_bytes: int | None = Field(default=None, ge=0)
    inode_available: int | None = Field(default=None, ge=0)
    used_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    throughput_bytes_per_second: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    connections: int | None = Field(default=None, ge=0)


class Dependency(Model):
    state: Literal["healthy", "incident", "unavailable"]
    code: Literal["ok", "outage", "degraded", "maintenance", "unknown"]
    reference: Name | None = None


class RateCard(Model):
    version: Name
    cloud: Literal["gcp", "aws", "azure", "local"]
    region: str = Field(pattern=r"^[a-z0-9-]{1,63}$")
    currency: Literal["USD"] = "USD"
    cpu_second: Decimal = Field(ge=0, le=10, allow_inf_nan=False)
    memory_gib_second: Decimal = Field(ge=0, le=10, allow_inf_nan=False)
    gpu_second: Decimal = Field(ge=0, le=10, allow_inf_nan=False)
    minimum_seconds: int = Field(default=60, ge=0, le=3600)
    quantum_seconds: Decimal = Field(default=Decimal("0.1"), gt=0, le=60, allow_inf_nan=False)
    source_reference: Literal[
        "gcp_cloud_run_pricing", "aws_fargate_pricing", "azure_pricing", "local_review"
    ]

    def cost(self, cpu: int, memory: int, gpu: int, elapsed: float | Decimal) -> str:
        duration = max(Decimal(self.minimum_seconds), Decimal(str(elapsed)))
        duration = (duration / self.quantum_seconds).to_integral_value(
            rounding=ROUND_CEILING
        ) * self.quantum_seconds
        return str(
            duration
            * (self.cpu_second * cpu + self.memory_gib_second * memory + self.gpu_second * gpu)
        )


class ContainerLifetime(Model):
    """Complete native container window, distinct from execution provisioning."""

    started_at: AwareDatetime
    meter_emitted_at: AwareDatetime
    exited_at: AwareDatetime
    execution_completed_at: AwareDatetime
    instance_id: str = Field(pattern=r"^[a-f0-9]{16,256}$")
    image: str = Field(pattern=r"^[a-z0-9./_-]+@sha256:[a-f0-9]{64}$")
    source_revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    evidence_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    cpu: int = Field(gt=0, le=8)
    memory_gib: int = Field(gt=0, le=64)

    @model_validator(mode="after")
    def ordered(self) -> ContainerLifetime:
        if not self.started_at < self.meter_emitted_at <= self.exited_at:
            raise ValueError("invalid native container event order")
        if not self.exited_at <= self.execution_completed_at:
            raise ValueError("container exit must precede execution completion")
        if not 0 < self.seconds <= 86400:
            raise ValueError("invalid native container lifetime")
        return self

    @property
    def seconds(self) -> float:
        return (self.exited_at - self.started_at).total_seconds()


class Billing(Model):
    cloud: Literal["gcp"] = "gcp"
    region: str = Field(pattern=r"^[a-z0-9-]{1,63}$")
    resource_class: Literal["small", "medium", "large-memory", "gpu-l4"]
    workload_reference: str = Field(
        pattern=r"^projects/[a-z0-9-]+/locations/[a-z0-9-]+/jobs/[a-z0-9-]+/executions/[a-z0-9-]+$"
    )
    estimated_billable_seconds: float = Field(gt=0, le=86400, allow_inf_nan=False)
    observed_billable_seconds: float = Field(gt=0, le=86400, allow_inf_nan=False)
    source: Literal["gcp_cloud_monitoring", "gcp_run_container_lifecycle"] = "gcp_cloud_monitoring"
    lifetime: ContainerLifetime | None = None

    @model_validator(mode="after")
    def complete_lifetime(self) -> Billing:
        if self.workload_reference.split("/")[3] != self.region:
            raise ValueError("billing execution region mismatch")
        if self.source == "gcp_run_container_lifecycle":
            if self.lifetime is None:
                raise ValueError("native container lifetime evidence required")
            shape = resource_class(self.resource_class)
            if self.resource_class == "gpu-l4" or (self.lifetime.cpu, self.lifetime.memory_gib) != (
                shape["cpu"],
                shape["memory_gib"],
            ):
                raise ValueError("unqualified native allocation")
            if self.observed_billable_seconds != self.lifetime.seconds:
                raise ValueError("native duration must be derived from container events")
            meter_start = self.lifetime.meter_emitted_at - timedelta(
                seconds=self.estimated_billable_seconds
            )
            if meter_start < self.lifetime.started_at:
                raise ValueError("meter is outside the native container lifetime")
        elif self.lifetime is not None:
            raise ValueError("incompatible measurement source")
        return self


def compare_cost(value: Billing, rate: RateCard) -> dict[str, Any]:
    value = Billing.model_validate(value.model_dump())
    if (value.cloud, value.region) != (rate.cloud, rate.region):
        return {"state": "unknown", "reason": "rate_scope_mismatch"}
    if value.source != "gcp_run_container_lifecycle":
        # This request/startup counter is not a complete instance-lifetime meter.
        # Retain old observations, but never qualify them by scaling a duration
        # into CPU and memory units that the provider did not actually report.
        return {"state": "unknown", "reason": "counter_not_full_lifetime_evidence"}
    if (
        rate.source_reference != "gcp_cloud_run_pricing"
        or rate.minimum_seconds != 60
        or rate.quantum_seconds != Decimal("0.1")
    ):
        return {"state": "unknown", "reason": "rate_billing_contract_mismatch"}
    shape = resource_class(value.resource_class)
    gpu = int(value.resource_class == "gpu-l4")
    estimated = Decimal(
        rate.cost(shape["cpu"], shape["memory_gib"], gpu, value.estimated_billable_seconds)
    )
    measured = Decimal(
        rate.cost(shape["cpu"], shape["memory_gib"], gpu, value.observed_billable_seconds)
    )
    if measured == 0:
        return {"state": "unknown", "reason": "zero_price_not_accuracy_evidence"}
    relative = abs(estimated - measured) / measured
    return {
        "state": "within_tolerance" if relative <= Decimal("0.10") else "outside_tolerance",
        "tolerance_relative": "0.10",
        "relative_error": str(relative),
        "estimated_usd": str(estimated),
        "observed_allocation_estimate_usd": str(measured),
        "rate_version": rate.version,
        "measurement_method": "native_container_lifecycle_pricing",
        "estimated_coverage": "instrumented_process",
        "observed_coverage": "native_started_to_container_exit",
        "invoice": False,
    }


class StorageTarget(Model):
    name: Name
    path: str = Field(min_length=1, max_length=2048, repr=False)
    require_mount: bool = True
    warning_percent: float = Field(default=85, gt=0, le=100, allow_inf_nan=False)


class ObservabilityConfig(Model):
    schema_version: Literal[1] = 1
    environment: Literal["dev", "stage", "prod"]
    admission_reader: Source | None = None
    storage: tuple[StorageTarget, ...] = Field(default=(), max_length=16)
    dependencies: tuple[Name, ...] = Field(default=(), max_length=32)

    @classmethod
    def from_env(cls, env: dict[str, str]) -> ObservabilityConfig:
        raw = env.get("RP_RESEARCH_OBSERVABILITY_CONFIG", "")
        try:
            if not raw or len(raw) > 65536:
                raise ValueError
            result = cls.model_validate_json(raw)
            if result.environment != env.get("RP_ENV"):
                raise ValueError
            return result
        except ValueError:
            reject("missing_or_invalid_observability_profile")
        raise AssertionError("unreachable")


PAYLOADS: dict[str, type[Model]] = {
    "usage": Usage,
    "storage": StorageHealth,
    "dependency": Dependency,
    "pricing": RateCard,
    "billing": Billing,
}
MAX_AGE = {"usage": 300, "storage": 300, "dependency": 300, "pricing": 30 * 86400, "billing": 86400}


def append_observation(
    source: Source,
    env: dict[str, str],
    kind: str,
    key: str,
    payload: Model,
    *,
    observed_at: datetime | None = None,
    ttl_seconds: int = 300,
    subject: str | None = None,
) -> str:
    if kind not in PAYLOADS or not 1 <= ttl_seconds <= MAX_AGE[kind]:
        reject("invalid_observation_contract")
    PAYLOADS[kind].model_validate(payload.model_dump())
    state = StateStore(source, env)
    try:
        state.connection.execute(SEARCH_PATH)
        row = state.execute(
            "SELECT login,principal,project,environment,purpose,enabled,source_logins "
            "FROM research_identity WHERE login=session_user"
        ).fetchone()
        if row is None:
            reject("unregistered_observer")
        identity = Identity(
            login=row[0],
            principal=row[1],
            project=row[2],
            environment=row[3],
            purpose=row[4],
            enabled=row[5],
            source_logins=json.loads(row[6]),
        )
        if not identity.enabled or identity.environment != env.get("RP_ENV"):
            reject("wrong_environment_or_revoked_observer")
        if kind == "billing":
            if identity.purpose != "operations" or subject is None:
                reject("billing_requires_operations_and_subject")
            TypeAdapter(Name).validate_python(subject)
        elif subject is not None:
            reject("unexpected_observation_subject")
        stamp = observed_at or datetime.now(UTC)
        if stamp.tzinfo is None:
            reject("naive_observation_time")
        identifier = uuid.uuid4().hex
        state.execute(
            "INSERT INTO research_observation VALUES (?,?,?,?,?,?,?,?,?)",
            (
                identifier,
                identity.environment,
                subject
                if kind == "billing"
                else ("_platform" if identity.purpose == "operations" else identity.principal),
                identity.project,
                kind,
                key,
                stamp,
                stamp + timedelta(seconds=ttl_seconds),
                payload.model_dump_json(),
            ),
        )
        state.connection.commit()
        return identifier
    finally:
        state.close()


def storage_health(target: StorageTarget) -> StorageHealth:
    path = Path(target.path)
    try:
        if path.is_symlink() or not path.is_dir():
            raise ValueError
        mounted = path.is_mount()
        if target.require_mount and not mounted:
            return StorageHealth(state="unavailable", mounted=False)
        value = os.statvfs(path)
        total, free = value.f_blocks * value.f_frsize, value.f_bavail * value.f_frsize
        if total <= 0 or not 0 <= free <= total:
            raise ValueError
        used = 100 * (total - free) / total
        return StorageHealth(
            state="warning" if used >= target.warning_percent else "healthy",
            mounted=mounted,
            capacity_bytes=total,
            available_bytes=free,
            inode_available=value.f_favail if value.f_files else None,
            used_percent=used,
        )
    except (OSError, ValueError):
        return StorageHealth(state="unavailable", mounted=False)


def usage(
    start: dict[str, Any],
    elapsed: float,
    resource: str,
    env: dict[str, str],
    *,
    root: Path = Path("/sys/fs/cgroup"),
) -> Usage:
    end = cgroup_sample(root)
    cpu = None
    if (
        start["source"] == end["source"]
        and start["cpu_seconds"] is not None
        and end["cpu_seconds"] is not None
    ):
        cpu = end["cpu_seconds"] - start["cpu_seconds"]
        if cpu < 0:
            cpu = None
    # Unlimited v1 sentinels do not describe a verified allocation.
    if end["cpu_quota"] is not None and end["cpu_quota"] <= 0:
        end["cpu_quota"] = None
    if end["memory_limit_bytes"] is not None and end["memory_limit_bytes"] >= 2**60:
        end["memory_limit_bytes"] = None
    return Usage.model_validate(
        {
            "resource_class": resource,
            "elapsed_seconds": elapsed,
            "cpu_seconds": cpu,
            "peak_memory_bytes": end["peak_memory_bytes"],
            "cpu_quota": end["cpu_quota"],
            "memory_limit_bytes": end["memory_limit_bytes"],
            "source": end["source"],
            "cloud": env.get("RP_CLOUD", "local"),
            "region": env.get("RP_REGION", "local"),
        }
    )


def observations(controls: Controls, now: datetime) -> dict[str, dict[str, Any]]:
    assert controls.store is not None
    records = controls.store.execute(
        "SELECT DISTINCT ON(kind,observation_key) "
        "kind,observation_key,observed_at,expires_at,payload "
        "FROM research_observation ORDER BY kind,observation_key,observed_at DESC LIMIT 1001"
    ).fetchall()
    if len(records) > 1000:
        return {"coverage": {"state": "unavailable", "reason": "observation_ceiling"}}
    result = {}
    for kind, key, stamp, expiry, raw in records:
        name = kind + ":" + key
        if name in result:
            continue
        if kind not in PAYLOADS:
            continue
        age = (now - stamp).total_seconds()
        state = (
            "current"
            if 0 <= age <= MAX_AGE[kind] and now < expiry
            else "stale"
            if age >= 0
            else "unknown"
        )
        value: dict[str, Any] = {
            "state": state,
            "observed_at": stamp.isoformat(),
            "age_seconds": age,
        }
        try:
            payload = PAYLOADS[kind].model_validate_json(raw)
            if state == "current":
                value["observation"] = payload.model_dump(mode="json")
            else:
                value["reason"] = "expired_or_future_observation"
        except ValueError:
            value.update(state="unknown", reason="invalid_observation")
        result[name] = value
    return result


def quality(controls: Controls) -> dict[str, Any]:
    assert controls.store is not None
    try:
        rows = controls.store.execute(
            "SELECT "
            "dataset,audited_attempts,quality_failures,denied_operations,last_quality_failure "
            "FROM research_quality_status"
        ).fetchall()
        return {
            "state": "known",
            "basis": "retained_audited_operations_not_all_source_rows",
            "datasets": {
                row[0]: {
                    "audited_attempts": row[1],
                    "quality_failures": row[2],
                    "denied_operations": row[3],
                    "last_quality_failure": row[4].isoformat() if row[4] else None,
                }
                for row in rows
            },
        }
    except Exception:
        controls.store.connection.rollback()
        return {"state": "unknown", "reason": "quality_audit_view_unavailable"}


def admission(
    source: Source | None,
    policy: AnalysisPolicy,
    env: dict[str, str],
    start: date,
    end: date,
    rates: list[RateCard],
    controls: Controls,
) -> dict[str, Any]:
    if source is None:
        return {"state": "unknown", "reason": "no_admission_reader"}
    store = None
    try:
        controls.preflight_source("admission", source)
        store = StateStore(source, env)
        if not store.postgres:
            reject("admission_view_requires_postgresql_reader")
        connection = store.connection
        controls.source("admission", source, connection)
        if connection.execute(
            "SELECT has_table_privilege(session_user,'resource_attempt','SELECT')"
        ).fetchone()[0]:
            reject("admission_reader_exposes_unscoped_rows")
        for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
            if connection.execute(
                "SELECT has_table_privilege(session_user,%s,%s)", ("resource_attempt", privilege)
            ).fetchone()[0]:
                reject("admission_observer_is_not_read_only")
        if connection.execute(
            "SELECT has_any_column_privilege(session_user,'resource_attempt','UPDATE')"
        ).fetchone()[0]:
            reject("admission_observer_is_not_read_only")
        connection.commit()
        connection.read_only = True
        rows = store.execute(
            "SELECT id,class,cpu_seconds,memory_seconds,status,labels FROM research_admission_view "
            "WHERE scope=? AND day>=? AND day<? ORDER BY id LIMIT 10001",
            (policy.environment, start.isoformat(), end.isoformat()),
        ).fetchall()
        if len(rows) > 10000:
            return {"state": "unknown", "reason": "admission_row_ceiling"}
        selected = [
            row
            for row in rows
            if json.loads(row[5]).get("cost_project") == policy.project.lower()
            and json.loads(row[5]).get("cost_owner") == policy.principal.lower()
        ]
        known_states = {"running", "complete", "failed", "timeout", "cancelled", "idle", "ttl"}
        if any(row[2] < 0 or row[3] < 0 or row[4] not in known_states for row in selected):
            return {"state": "unknown", "reason": "invalid_admission_observation"}
        cpu = sum(row[2] for row in selected)
        memory = sum(row[3] for row in selected)
        gpu = sum(row[2] // resource_class(row[1])["cpu"] for row in selected if row[1] == "gpu-l4")
        costs = []
        for rate in rates:
            cost = rate.cpu_second * cpu + rate.memory_gib_second * memory + rate.gpu_second * gpu
            costs.append(
                {
                    "rate_version": rate.version,
                    "cloud": rate.cloud,
                    "region": rate.region,
                    "reserved_resource_scenario_usd": str(cost),
                    "invoice": False,
                    "attribution": "pricing_scenario_legacy_reservations_lack_provider_region",
                }
            )
        return {
            "state": "known",
            "attempts": len(selected),
            "reserved_cpu_seconds": cpu,
            "reserved_memory_gib_seconds": memory,
            "reserved_gpu_seconds": gpu,
            "states": {
                state: sum(row[4] == state for row in selected)
                for state in sorted({r[4] for r in selected})
            },
            "cost_estimates": costs,
        }
    except Exception:
        return {"state": "unknown", "reason": "admission_unavailable_or_unsafe"}
    finally:
        if store is not None:
            store.close()


def report(
    policy: AnalysisPolicy,
    env: dict[str, str],
    start: date,
    end: date,
    *,
    receipts: list[Path] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not 1 <= (end - start).days <= 31:
        reject("observation_window_must_be_1_to_31_days")
    config = ObservabilityConfig.from_env(env)
    stamp = now or datetime.now(UTC)
    if stamp.tzinfo is None:
        reject("observation_clock_must_be_aware")
    with Controls(policy, env) as controls:
        identity = controls.check_identity()
        signals = observations(controls, stamp)
        datasets = {}
        from jobs.common.research.catalog import window

        for name in controls.visible_datasets():
            try:
                entry = window(name, start, end, now=stamp, env=env)
                rule = controls.rule(name)
                datasets[name] = {
                    "freshness": entry["freshness"],
                    "declared_quality": entry["documentation"].get("quality", "unknown"),
                    "classification": rule.classification,
                    "fields": rule.fields,
                    "restrictions": rule.restrictions,
                    "policy_revision": rule.revision,
                }
            except Exception:
                datasets[name] = {
                    "freshness": {"state": "unknown"},
                    "declared_quality": "unknown",
                    "reason": "dataset_observation_failed",
                }
        rates = [
            RateCard.model_validate(x["observation"])
            for key, x in signals.items()
            if key.startswith("pricing:") and x["state"] == "current"
        ]
        measured = {}
        billing = {}
        for key, observation in signals.items():
            if not key.startswith("billing:") or observation["state"] != "current":
                continue
            value_billing = Billing.model_validate(observation["observation"])
            matching_rates = [
                r
                for r in rates
                if (r.cloud, r.region) == (value_billing.cloud, value_billing.region)
            ]
            billing[key[8:]] = (
                compare_cost(value_billing, matching_rates[0])
                if len(matching_rates) == 1
                else {"state": "unknown", "reason": "no_unique_current_rate_card"}
            )
        for key, observation in signals.items():
            if not key.startswith("usage:") or observation["state"] != "current":
                continue
            value = Usage.model_validate(observation["observation"])
            shape = resource_class(value.resource_class)
            matching = [r for r in rates if (r.cloud, r.region) == (value.cloud, value.region)]
            measured[key[6:]] = {
                **observation,
                "estimated_allocation_cost_usd": matching[0].cost(
                    shape["cpu"],
                    shape["memory_gib"],
                    int(value.resource_class == "gpu-l4"),
                    value.elapsed_seconds,
                )
                if len(matching) == 1
                else None,
                "invoice": False,
            }
        runs: list[dict[str, Any]] = []
        if len(receipts or []) > 100:
            reject("run_receipt_ceiling")
        from ctl.research import service

        for receipt in receipts or []:
            try:
                record = service.load(receipt)
                request = record["request"]
                if (request["environment"], request["project"], request["actor"]) != (
                    identity.environment,
                    identity.project,
                    identity.principal,
                ):
                    reject("run_receipt_belongs_to_another_identity")
                run_value = service.status(receipt, env)
                run_value.update(service.timing(record, env))
                runs.append(run_value)
            except Exception:
                runs.append({"state": "unknown", "reason": "run_observation_failed"})
        result = {
            "schema_version": 1,
            "environment": identity.environment,
            "project": identity.project,
            "principal": identity.principal,
            "observed_at": stamp.isoformat(),
            "window": {"start": start.isoformat(), "end_exclusive": end.isoformat()},
            "datasets": datasets,
            "runs": runs,
            "usage": measured,
            "cost_comparisons": billing,
            "admission": admission(
                config.admission_reader, policy, env, start, end, rates, controls
            ),
            "storage": {
                target.name: signals.get("storage:" + target.name, {"state": "unknown"})
                for target in config.storage
            },
            "upstream": {
                name: signals.get("dependency:" + name, {"state": "unknown"})
                for name in config.dependencies
            },
            "signals": signals,
            "cost_basis": "estimated_allocated_resources_not_invoice",
            "quality": quality(controls),
        }
        controls.check_identity()
        return result


def record_usage(
    before: dict[str, Any],
    elapsed: float,
    resource: str,
    attempt: str,
    env: dict[str, str] | None = None,
) -> bool:
    """Telemetry failure never changes the workload or its retained reservation."""
    from jobs.common.metrics import emit

    environment = dict(os.environ if env is None else env)
    try:
        value = usage(before, elapsed, resource, environment)
        for measure, observed in (
            ("cpu", value.cpu_seconds),
            ("memory", value.peak_memory_bytes),
            ("gpu", value.gpu_utilization_percent),
        ):
            emit(
                "research_measurement_available",
                int(observed is not None),
                resource_class=resource,
                measure=measure,
            )
        if value.cpu_seconds is not None:
            emit("research_cpu_seconds", value.cpu_seconds, resource_class=resource)
        if value.peak_memory_bytes is not None:
            emit("research_peak_memory_bytes", value.peak_memory_bytes, resource_class=resource)
        policy = AnalysisPolicy.from_env(environment)
        if policy.governance is None:
            return False
        with Controls(policy, environment) as controls:
            controls.check_identity()
        append_observation(policy.governance.authority, environment, "usage", attempt, value)
        return True
    except Exception:
        emit("metric_export_errors", 1)
        return False


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Publish a typed, owner-operated research observation"
    )
    parser.add_argument(
        "--kind", required=True, choices=["storage", "dependency", "pricing", "billing"]
    )
    parser.add_argument("--key", required=True)
    parser.add_argument("--payload", type=Path)
    parser.add_argument("--ttl", type=int, default=300)
    parser.add_argument("--subject")
    args = parser.parse_args()
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_RESEARCH_OBSERVATION_WRITER_CONFIG", ""))
    if args.kind == "storage":
        config = ObservabilityConfig.from_env(env)
        targets = [target for target in config.storage if target.name == args.key]
        if len(targets) != 1:
            reject("storage_target_not_declared")
        payload: Model = storage_health(targets[0])
    else:
        if args.payload is None:
            parser.error("dependency/pricing observations require --payload")
        with args.payload.open("rb") as handle:
            raw = handle.read(16385)
        if len(raw) > 16384:
            reject("observation_payload_ceiling")
        payload = PAYLOADS[args.kind].model_validate_json(raw)
    identifier = append_observation(
        source, env, args.kind, args.key, payload, ttl_seconds=args.ttl, subject=args.subject
    )
    print(json.dumps({"observation_id": identifier, "kind": args.kind, "key": args.key}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
