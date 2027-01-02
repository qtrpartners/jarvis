"""Governed research policy and append-only, row-free database query receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError, model_validator

from jobs.common.data_access import deadline
from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import (
    AccessConfig,
    ConfigurationError,
    DataAccessError,
    Model,
    Name,
    Query,
    Source,
)
from jobs.common.point_in_time.models import TemporalPolicy
from jobs.common.research.governance import GovernanceConfig


class AnalysisDenied(DataAccessError):
    """The approved analysis policy cannot authorize this operation."""


class Grant(Model):
    max_rows: int = Field(default=100_000, ge=1, le=1_000_000)
    timeout_seconds: float = Field(default=30, gt=0, le=300, allow_inf_nan=False)


class AnalysisPolicy(Model):
    schema_version: Literal[1] = 1
    policy_id: Name
    environment: Literal["dev", "stage", "prod"]
    principal: Name
    project: Name
    data: AccessConfig
    grants: dict[Name, Grant]
    audit: Source
    catalog: dict[Name, dict[str, Any]] = Field(default_factory=dict)
    temporal_policy: TemporalPolicy | None = None
    governance: GovernanceConfig | None = None

    @model_validator(mode="after")
    def approved(self) -> AnalysisPolicy:
        if not self.grants or not set(self.grants) <= self.data.datasets.keys():
            raise ValueError("grants must name configured datasets")
        for name in self.grants:
            mapping = self.data.datasets[name]
            if mapping.kind not in {"raw", "derived"} or not mapping.contract:
                raise ValueError("analysis grants require raw/derived publication contracts")
        if any(
            source.plugin not in {"sqlite", "postgresql"} for source in self.data.sources.values()
        ):
            raise ValueError("analysis supports approved database adapters only")
        if self.audit.plugin not in {"sqlite", "postgresql"}:
            raise ValueError("audit receipts require a database")
        if self.environment == "prod" and self.audit.plugin != "postgresql":
            raise ValueError("production analysis requires centralized PostgreSQL auditing")

        if any(
            source.plugin == "sqlite" and not Path(source.path or "").is_absolute()
            for source in (*self.data.sources.values(), self.audit)
        ):
            raise ValueError("approved SQLite paths must be absolute")

        # PostgreSQL roles belong to a cluster, not to an individual database.
        def identity(source: Source) -> tuple:
            if source.plugin == "sqlite":
                return (source.plugin, str(Path(source.path or "").resolve()))
            return (
                source.plugin,
                (source.host or "").lower(),
                source.port,
                source.user,
            )

        if any(identity(self.audit) == identity(source) for source in self.data.sources.values()):
            raise ValueError("audit writer cannot be a market-data source")
        if self.temporal_policy is not None:
            from jobs.common.point_in_time.engine import validate_policy

            validate_policy(self, self.temporal_policy)
        return self

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AnalysisPolicy:
        environment = os.environ if env is None else env
        try:
            raw = environment.get("RP_ANALYSIS_CONFIG", "")
            if not raw or len(raw) > 524288:
                raise ValueError
            result = cls.model_validate_json(raw)
            if result.environment != environment.get("RP_ENV"):
                raise ValueError
            if environment.get("RP_CLOUD") in {"gcp", "aws", "azure"} and (
                result.audit.plugin != "postgresql"
            ):
                raise ValueError
            return result
        except (ValueError, ValidationError):
            raise ConfigurationError(
                "missing, invalid or wrong-environment analysis policy"
            ) from None

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def authorize(self, query: Query) -> None:
        grant = self.grants.get(query.dataset)
        if grant is None:
            raise AnalysisDenied("dataset is not granted by analysis policy")
        if query.max_rows > grant.max_rows or query.timeout_seconds > grant.timeout_seconds:
            raise AnalysisDenied("query exceeds its approved analysis limits")


def active(env: Mapping[str, str] | None = None) -> bool:
    # A supplied adapter environment cannot accidentally turn off notebook mode.
    return os.environ.get("RP_ANALYSIS_MODE") == "governed" or (
        env is not None and env.get("RP_ANALYSIS_MODE") == "governed"
    )


class QueryAudit:
    def __init__(self, source: Source, env: Mapping[str, str]):
        self.store = StateStore(source, env)

    def initialize(self) -> None:
        try:
            self.store._begin()
            self.store.execute(
                "CREATE TABLE IF NOT EXISTS analysis_query_event (event_id TEXT PRIMARY KEY, "
                "attempt_id TEXT NOT NULL, event TEXT NOT NULL, recorded_at TEXT NOT NULL, "
                "policy_hash TEXT NOT NULL, environment TEXT NOT NULL, principal TEXT NOT NULL, "
                "project TEXT NOT NULL, dataset TEXT NOT NULL, query_hash TEXT NOT NULL, "
                "receipt TEXT NOT NULL)"
            )
            self.store.connection.commit()
        except Exception:
            self.store.connection.rollback()
            raise AnalysisDenied("analysis audit initialization failed") from None

    def append(
        self,
        policy: AnalysisPolicy,
        attempt: str,
        query: Query,
        event: str,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        # Allowlist provenance fields: no query values, returned rows or driver errors.
        evidence = evidence or {}
        receipt: dict[str, Any] = {
            key: evidence[key]
            for key in (
                "source",
                "configuration_fingerprint",
                "database_identity",
                "plugin",
                "mapping_revision",
                "mapping_hash",
                "query_hash",
                "completed",
                "rows",
                "replayable_snapshot",
                "manifest_mapping_revision",
            )
            if key in evidence
        }
        validation = evidence.get("contract_validation", {})
        receipt["contract_verified"] = validation.get("verified", False)
        publication = validation.get("publication", {})
        receipt["publication"] = {
            key: publication[key]
            for key in (
                "snapshot_id",
                "checksum",
                "contract_hash",
                "contract_id",
                "contract_version",
                "source_revision",
                "published_at",
                "partition",
            )
            if key in publication
        }
        try:
            self.store.execute(
                "INSERT INTO analysis_query_event VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    attempt,
                    event,
                    datetime.now(UTC).isoformat(),
                    policy.digest,
                    policy.environment,
                    policy.principal,
                    policy.project,
                    query.dataset,
                    hashlib.sha256(query.model_dump_json().encode()).hexdigest(),
                    json.dumps(receipt, sort_keys=True, default=str),
                ),
            )
            self.store.connection.commit()
        except Exception:
            self.store.connection.rollback()
            raise AnalysisDenied("analysis audit unavailable; query cannot complete") from None

    def close(self) -> None:
        self.store.close()


class Governance:
    def __init__(self, policy: AnalysisPolicy, env: Mapping[str, str]):
        self.policy, self.env = policy, env

    @contextmanager
    def query(
        self,
        query: Query,
        *,
        metadata: bool = False,
        export_scope: dict[str, str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        from contextlib import ExitStack

        from jobs.common.research.governance import Controls

        with ExitStack() as stack:
            controlled = {}
            if export_scope is not None and self.policy.governance is None:
                raise AnalysisDenied("research exports require individual governance")
            if self.policy.governance is not None:
                controls = stack.enter_context(Controls(self.policy, self.env))
                controlled = stack.enter_context(
                    controls.access(
                        query,
                        "export" if export_scope else "metadata" if metadata else "query",
                        **(export_scope or {}),
                    )
                )
            evidence = stack.enter_context(self._query(query))
            evidence.update(controlled)
            yield evidence
            controlled.update(evidence)

    def verify_source(self, source: Source, connection: Any) -> None:
        if self.policy.governance is None:
            return
        from jobs.common.research.governance import Controls

        names = [name for name, profile in self.policy.data.sources.items() if profile == source]
        if len(names) != 1:
            raise AnalysisDenied("research governance denied: ambiguous_source")
        with Controls(self.policy, self.env) as controls:
            controls.source(names[0], source, connection)

    def approve_source(self, source: Source) -> None:
        if self.policy.governance is None:
            return
        from jobs.common.research.governance import Controls

        names = [name for name, profile in self.policy.data.sources.items() if profile == source]
        if len(names) != 1:
            raise AnalysisDenied("research governance denied: ambiguous_source")
        with Controls(self.policy, self.env) as controls:
            controls.preflight_source(names[0], source)

    @contextmanager
    def _query(self, query: Query) -> Iterator[dict[str, Any]]:
        if self.policy.governance is not None:
            from jobs.common.research.governance import Controls

            with Controls(self.policy, self.env) as controls:
                controls.preflight_source("audit", self.policy.audit)
        audit = QueryAudit(self.policy.audit, self.env)
        attempt = uuid.uuid4().hex
        evidence: dict[str, Any] = {"analysis_attempt_id": attempt}
        try:
            if self.policy.governance is not None:
                with Controls(self.policy, self.env) as controls:
                    controls.source("audit", self.policy.audit, audit.store.connection)
            try:
                self.policy.authorize(query)
            except AnalysisDenied:
                audit.append(self.policy, attempt, query, "denied")
                raise
            audit.append(self.policy, attempt, query, "started")
            try:
                yield evidence
            except Exception:
                with deadline.cleanup():
                    audit.append(self.policy, attempt, query, "failed", evidence)
                raise
            else:
                audit.append(
                    self.policy,
                    attempt,
                    query,
                    "completed" if evidence.get("completed") else "abandoned",
                    evidence,
                )
        finally:
            with deadline.cleanup():
                audit.close()


def client(env: Mapping[str, str] | None = None):
    """One entry point for notebooks and research scripts; same P5.1 Query API."""
    from jobs.common.data_access import DataClient

    environment = dict(os.environ if env is None else env) | {"RP_ANALYSIS_MODE": "governed"}
    return DataClient.from_env(environment)


def catalog(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    from jobs.common.research.models import CatalogEntry

    approved = client() if env is None else client(env)
    policy = AnalysisPolicy.from_env(env)
    entries = {}
    for name in approved.datasets():
        mapping = approved.describe(name)
        documentation = policy.catalog.get(name)
        if documentation:
            entry = CatalogEntry.model_validate(documentation)
            if (
                not mapping.contract
                or entry.owner != mapping.contract.owner
                or entry.calendar != mapping.calendar
            ):
                raise AnalysisDenied("catalog ownership/calendar differs from the approved source")
            entries[name] = entry.model_dump(mode="json")
    return {
        name: {
            "columns": {
                column: {"dtype": field.dtype, "unit": field.unit, "nullable": field.nullable}
                for column, field in approved.describe(name).columns.items()
            },
            "calendar": approved.describe(name).calendar,
            "capabilities": sorted(approved.capabilities(name)),
            "source": approved.describe(name).source,
            "documentation": entries.get(name, {}),
            "metadata_status": "declared" if name in entries else "missing",
            "freshness": {
                "state": "unknown",
                "sla_seconds": entries.get(name, {}).get("freshness_sla_seconds"),
            },
        }
        for name in approved.datasets()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init-audit", "validate", "catalog"])
    args = parser.parse_args()
    try:
        policy = AnalysisPolicy.from_env()
        if args.action == "init-audit":
            audit = QueryAudit(policy.audit, os.environ)
            try:
                audit.initialize()
            finally:
                audit.close()
        elif args.action == "catalog":
            print(json.dumps(catalog(), sort_keys=True))
        else:
            client()
        return 0
    except DataAccessError:
        print("analysis configuration or audit bootstrap rejected", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
