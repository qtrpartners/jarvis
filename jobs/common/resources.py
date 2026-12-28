"""Versioned batch sizing, transactional admission and bounded process supervision."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import Field, ValidationError, model_validator

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import ConfigurationError, DataAccessError, Model, Source
from jobs.common.metrics import bounded, emit

CATALOG = json.loads(Path(__file__).with_name("resource-classes.v1.json").read_text())
CATALOG_DIGEST = hashlib.sha256(json.dumps(CATALOG, sort_keys=True).encode()).hexdigest()
GRACE_SECONDS = 30
MANAGED_POLICY = json.loads(Path(__file__).with_name("managed-compute.v1.json").read_text())
GPU_CLASS = MANAGED_POLICY["classes"]["gpu-l4"]
MANAGED_DIGEST = hashlib.sha256(json.dumps(MANAGED_POLICY, sort_keys=True).encode()).hexdigest()


class ResourceError(RuntimeError):
    """Safe admission failure without database/credential details."""


class Capacity(Model):
    """Optional schema-owner allocation of the same shared environment pool."""

    catalogue_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    max_cpu: int = Field(ge=1, le=32)
    max_memory_gib: int = Field(ge=2, le=128)
    small_concurrency: int = Field(ge=1, le=16)
    approved_by: str = Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")

    @model_validator(mode="after")
    def bounds(self):
        if self.catalogue_digest != CATALOG_DIGEST:
            raise ValueError("capacity allocation belongs to another resource catalogue")
        if (
            self.small_concurrency > self.max_cpu
            or self.small_concurrency * 2 > self.max_memory_gib
        ):
            raise ValueError("capacity allocation cannot admit its declared small workloads")
        return self


def resource_class(name: str) -> dict[str, int]:
    if name == "gpu-l4":
        return dict(GPU_CLASS)
    if name not in CATALOG["classes"]:
        raise ResourceError(
            "unapproved resource class; accelerators require separate qualification"
        )
    return dict(CATALOG["classes"][name])


def select_class(module: str, requested: str | None = None) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module):
        raise ResourceError("invalid job module")
    name = requested or CATALOG["jobs"].get(module)
    if not name:
        raise ResourceError("job needs an explicit resource class")
    resource_class(name)
    return name


def cost_labels(name: str, env: Mapping[str, str] | None = None) -> dict[str, str]:
    environment = os.environ if env is None else env
    labels = {
        "resource_class": name,
        "resource_policy": CATALOG["revision"],
        "environment": environment.get("RP_ENV") or "dev",
        "cost_project": environment.get("RP_COST_PROJECT") or "jarvis",
        "cost_owner": environment.get("RP_COST_OWNER") or "research",
    }
    resource_class(name)
    if labels["environment"] not in {"dev", "stage", "prod"} or any(
        not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", value) for value in labels.values()
    ):
        raise ResourceError("invalid cost attribution labels")
    return labels


def cloud_job_name(base: str, name: str) -> str:
    resource_class(name)
    # Retain the existing medium job address/name during migration.
    return base if name == "medium" else f"{base}-{name}"


class AdmissionConfig(Model):
    state: Source
    initialize: bool = False
    managed: bool = False

    @model_validator(mode="after")
    def database(self) -> AdmissionConfig:
        if self.state.plugin not in {"sqlite", "postgresql"}:
            raise ValueError("admission requires a database")
        return self

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AdmissionConfig:
        environment = os.environ if env is None else env
        try:
            raw = environment.get("RP_RESOURCE_CONFIG", "")
            if not raw or len(raw) > 65536:
                raise ValueError
            result = cls.model_validate_json(raw)
            if (
                environment.get("RP_CLOUD") in {"gcp", "aws", "azure"}
                or environment.get("RP_ENV") == "prod"
            ) and result.state.plugin != "postgresql":
                raise ValueError
            return result
        except (ValueError, ValidationError):
            raise ConfigurationError("invalid or missing shared RP_RESOURCE_CONFIG") from None


class Admission:
    """One ledger per environment; policy drift and database outages fail closed.

    Reservations charge the entire maximum envelope, including termination grace.
    A completed/failed attempt releases concurrency but never refunds daily quota.
    """

    def __init__(self, config: AdmissionConfig, env: Mapping[str, str] | None = None):
        self.config = config
        self.store = StateStore(config.state, env)
        if config.initialize:
            self.initialize()

    def initialize(self) -> None:
        try:
            self.store._begin()
            self.store.execute(
                "CREATE TABLE IF NOT EXISTS resource_scope (scope TEXT PRIMARY KEY, "
                "revision TEXT NOT NULL)"
            )
            self.store.execute(
                "CREATE TABLE IF NOT EXISTS resource_attempt (id TEXT PRIMARY KEY, scope TEXT "
                "NOT NULL, class TEXT NOT NULL, day TEXT NOT NULL, expires DOUBLE PRECISION NOT "
                "NULL, cpu INTEGER NOT NULL, memory INTEGER NOT NULL, cpu_seconds BIGINT NOT "
                "NULL, memory_seconds BIGINT NOT NULL, status TEXT NOT NULL, labels TEXT NOT NULL)"
            )
            self.store.execute(
                "CREATE INDEX IF NOT EXISTS resource_attempt_scope ON resource_attempt(scope,day)"
            )
            self.store.connection.commit()
        except Exception:
            self.store.connection.rollback()
            raise ResourceError("admission schema initialization failed") from None

    def acquire(self, name: str, labels: dict[str, str]) -> str:
        shape = resource_class(name)
        scope = labels["environment"]
        try:
            self.store._begin()
            self.store.execute(
                "INSERT INTO resource_scope VALUES (?,?) ON CONFLICT(scope) DO NOTHING",
                (scope, CATALOG_DIGEST),
            )
            suffix = " FOR UPDATE" if self.store.postgres else ""
            revision = self.store.execute(
                "SELECT revision FROM resource_scope WHERE scope=?" + suffix, (scope,)
            ).fetchone()[0]
            if revision != CATALOG_DIGEST:
                raise ResourceError("admission policy revision requires an explicit migration")
            max_cpu, max_memory = CATALOG["max_cpu"], CATALOG["max_memory_gib"]
            concurrency = shape["concurrency"]
            if (
                self.store.postgres
                and self.store.execute(
                    "SELECT to_regprocedure('public.resource_scope_capacity(text)')"
                ).fetchone()[0]
                is not None
            ):
                raw = self.store.execute(
                    "SELECT public.resource_scope_capacity(?)", (scope,)
                ).fetchone()[0]
                if raw is not None:
                    allocation = Capacity.model_validate(raw)
                    max_cpu, max_memory = allocation.max_cpu, allocation.max_memory_gib
                    if name == "small":
                        concurrency = allocation.small_concurrency
            now = (
                float(
                    self.store.execute("SELECT EXTRACT(EPOCH FROM clock_timestamp())").fetchone()[0]
                )
                if self.store.postgres
                else time.time()
            )
            day = datetime.fromtimestamp(now, UTC).date().isoformat()
            active = self.store.execute(
                "SELECT class,cpu,memory FROM resource_attempt "
                "WHERE scope=? AND status='running' AND expires>?",
                (scope, now),
            ).fetchall()
            if (
                sum(row[0] == name for row in active) >= concurrency
                or sum(row[1] for row in active) + shape["cpu"] > max_cpu
                or sum(row[2] for row in active) + shape["memory_gib"] > max_memory
            ):
                raise ResourceError("resource concurrency or aggregate capacity exhausted")
            if name == "gpu-l4" and not self.config.managed:
                raise ResourceError("accelerator admission requires the managed schema and policy")
            if self.config.managed:
                self.store.execute(
                    "INSERT INTO resource_scope VALUES (?,?) ON CONFLICT(scope) DO NOTHING",
                    (scope + ":managed", MANAGED_DIGEST),
                )
                managed = self.store.execute(
                    "SELECT revision FROM resource_scope WHERE scope=?" + suffix,
                    (scope + ":managed",),
                ).fetchone()[0]
                if managed != MANAGED_DIGEST:
                    raise ResourceError("managed admission policy requires an explicit migration")
                rows = self.store.execute(
                    "SELECT class,cpu_seconds,cpu,status,expires,labels,day "
                    "FROM resource_attempt WHERE scope=? "
                    "AND (day=? OR (status='running' AND expires>?))",
                    (scope, day, now),
                ).fetchall()
                owner = labels["cost_owner"]
                running = [r for r in rows if r[3] == "running" and r[4] > now]
                if (
                    name == "gpu-l4"
                    and sum(r[0] == name for r in running) >= MANAGED_POLICY["max_gpu"]
                ):
                    raise ResourceError("accelerator concurrency exhausted")
                if (
                    sum(json.loads(r[5]).get("cost_owner") == owner for r in running)
                    >= MANAGED_POLICY["per_owner_concurrency"]
                ):
                    raise ResourceError("per-owner concurrency exhausted")
                charged_owner = sum(
                    r[1]
                    for r in rows
                    if r[6] == day and json.loads(r[5]).get("cost_owner") == owner
                )
                if (
                    charged_owner + shape["cpu"] * (shape["timeout_seconds"] + GRACE_SECONDS)
                    > MANAGED_POLICY["per_owner_cpu_seconds"]
                ):
                    raise ResourceError("per-owner daily quota exhausted")
                charged_gpu = sum(r[1] // r[2] for r in rows if r[6] == day and r[0] == "gpu-l4")
                if (
                    name == "gpu-l4"
                    and charged_gpu + shape["timeout_seconds"] + GRACE_SECONDS
                    > MANAGED_POLICY["daily_gpu_seconds"]
                ):
                    raise ResourceError("daily accelerator quota exhausted")
            charged = self.store.execute(
                "SELECT COALESCE(SUM(cpu_seconds),0),COALESCE(SUM(memory_seconds),0) "
                "FROM resource_attempt WHERE scope=? AND day=?",
                (scope, day),
            ).fetchone()
            duration = shape["timeout_seconds"] + GRACE_SECONDS
            cpu_seconds, memory_seconds = shape["cpu"] * duration, shape["memory_gib"] * duration
            if (
                charged[0] + cpu_seconds > CATALOG["daily_cpu_seconds"]
                or charged[1] + memory_seconds > CATALOG["daily_memory_gib_seconds"]
            ):
                raise ResourceError("daily resource reservation quota exhausted")
            attempt = uuid.uuid4().hex
            self.store.execute(
                "INSERT INTO resource_attempt VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    attempt,
                    scope,
                    name,
                    day,
                    now + duration,
                    shape["cpu"],
                    shape["memory_gib"],
                    cpu_seconds,
                    memory_seconds,
                    "running",
                    json.dumps(labels, sort_keys=True),
                ),
            )
            self.store.connection.commit()
            return attempt
        except Exception as error:
            self.store.connection.rollback()
            if isinstance(error, ResourceError):
                raise
            raise ResourceError("shared resource admission unavailable") from None

    def finish(self, attempt: str, status: str) -> None:
        try:
            self.store.execute(
                "UPDATE resource_attempt SET status=? WHERE id=? AND status='running'",
                (status, attempt),
            )
            self.store.connection.commit()
        except Exception:
            self.store.connection.rollback()
            raise ResourceError("attempt receipt update failed; reservation retained") from None

    def close(self) -> None:
        self.store.close()


def supervise(command: list[str], timeout: float, *, grace: float = GRACE_SECONDS) -> int:
    """Terminate the whole job process group on deadline, cancellation or parent exit."""
    child = None
    interrupted = False

    def stop(signum: int, frame: Any) -> None:
        nonlocal interrupted
        interrupted = True

    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
    deadline = time.monotonic() + timeout
    result = 1
    try:
        child = subprocess.Popen(command, start_new_session=True)
        while child.poll() is None:
            if interrupted or time.monotonic() >= deadline:
                result = 143 if interrupted else 124
                break
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        else:
            result = child.returncode
    finally:
        if child is not None:
            # Always stop descendants, even if the immediate child exited normally.
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)
            end = time.monotonic() + grace
            while child.poll() is None and time.monotonic() < end:
                time.sleep(0.02)
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "exec"])
    parser.add_argument("module", nargs="?")
    args, remaining = parser.parse_known_args(argv)
    admission = None
    try:
        config = AdmissionConfig.from_env()
        admission = Admission(config)
        if args.action == "init":
            admission.initialize()
            return 0
        name = select_class(args.module or "", os.environ.get("RP_RESOURCE_CLASS"))
        labels = cost_labels(name)
        started = time.monotonic()
        attempt = admission.acquire(name, labels)
        emit(
            "resource_attempts",
            1,
            job=bounded("job", args.module or ""),
            state="admitted",
            resource_class=name,
        )
        os.environ["RP_RESOURCE_CLASS"] = name
        os.environ["RP_RESOURCE_ATTEMPT"] = attempt
        print("RESOURCE_ATTEMPT " + json.dumps({"id": attempt, **labels}), flush=True)
        status = "failed"
        result = None
        try:
            if args.module == "research":
                from jobs.common.research.models import ResearchRequest

                request = ResearchRequest.model_validate_json(
                    os.environ.get("RP_RESEARCH_REQUEST", "")
                )
                os.environ["PYTHONHASHSEED"] = str(request.seed)
                os.environ["OMP_NUM_THREADS"] = str(resource_class(name)["cpu"])
                os.environ["OPENBLAS_NUM_THREADS"] = str(resource_class(name)["cpu"])
            result = supervise(
                [
                    sys.executable,
                    "-m",
                    "jobs.common.runtime_secrets",
                    "exec",
                    "--role",
                    "job",
                    "--",
                    sys.executable,
                    "-m",
                    f"jobs.{args.module}",
                    *remaining,
                ],
                max(0, resource_class(name)["timeout_seconds"] - (time.monotonic() - started)),
            )
            status = "complete" if result == 0 else "timeout" if result == 124 else "failed"
            return result
        finally:
            emit(
                "resource_attempts",
                1,
                job=bounded("job", args.module or ""),
                state="cancelled" if status == "failed" and result in (143, -15) else status,
                resource_class=name,
            )
            admission.finish(attempt, status)
    except (ResourceError, DataAccessError):
        emit(
            "resource_attempts",
            1,
            job=bounded("job", args.module or ""),
            state="rejected",
            resource_class=bounded("resource_class", os.environ.get("RP_RESOURCE_CLASS", "")),
        )
        print(
            "resource policy rejected execution; check admission configuration and quotas",
            file=sys.stderr,
        )
        return 1
    finally:
        if admission:
            admission.close()


if __name__ == "__main__":
    raise SystemExit(main())
