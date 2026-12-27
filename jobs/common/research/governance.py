"""Database-owned individual grants, exact export approvals and row-free receipts."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, NoReturn, TypedDict, cast
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Model, Name, Query, Source

if TYPE_CHECKING:
    from jobs.common.analysis import AnalysisPolicy

Classification = Literal["public", "internal", "restricted", "unknown"]
Operation = Literal["query", "metadata", "export"]
Environment = Literal["dev", "stage", "prod"]


class AccessScope(TypedDict):
    destination: str | None
    destination_environment: str | None


TABLES = (
    "research_identity",
    "research_dataset_policy",
    "research_dataset_grant",
    "research_approval",
    "research_governance_event",
    "research_observation",
)
ELEVATED = (
    "SELECT EXISTS(SELECT 1 FROM pg_roles r WHERE "
    "(r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolbypassrls OR r.rolname IN "
    "('pg_read_all_data','pg_write_all_data','pg_read_server_files','pg_write_server_files',"
    "'pg_execute_server_program','cloudsqlsuperuser','rds_superuser','azure_pg_admin')) "
    "AND pg_has_role(session_user,r.oid,'MEMBER'))"
)
SEARCH_PATH = "SET search_path=pg_catalog,public,pg_temp"


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def reject(reason: str) -> NoReturn:
    from jobs.common.analysis import AnalysisDenied

    raise AnalysisDenied("research governance denied: " + reason)


class GovernanceConfig(Model):
    authority: Source

    @model_validator(mode="after")
    def database_authority(self) -> GovernanceConfig:
        if self.authority.plugin != "postgresql":
            raise ValueError("individual governance requires a PostgreSQL authority")
        return self


class Binding(Model):
    login: Name
    profile_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class Identity(Model):
    login: Name
    principal: Name
    project: Name
    environment: Literal["dev", "stage", "prod"]
    purpose: Literal["research", "production", "restricted", "operations"]
    enabled: bool
    source_logins: dict[Name, Binding]


class Rule(Model):
    revision: Name
    mapping_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    classification: Classification
    fields: dict[Name, Classification]
    restrictions: tuple[Literal["no_export", "no_cross_environment", "approval_required"], ...]
    destinations: dict[Literal["dev", "stage", "prod"], tuple[str, ...]]
    operations: tuple[Literal["query", "export"], ...]
    columns: tuple[Name, ...] = Field(min_length=1)
    max_rows: int = Field(ge=1, le=1_000_000)
    bulk_rows: int = Field(ge=1)

    @model_validator(mode="after")
    def limits(self) -> Rule:
        if self.bulk_rows > self.max_rows or len(set(self.columns)) != len(self.columns):
            raise ValueError("invalid grant limits or columns")
        return self

    @property
    def digest(self) -> str:
        return digest(self.model_dump(mode="json"))


def request_hash(
    query: Query,
    operation: Operation = "query",
    destination: str | None = None,
    destination_environment: str | None = None,
) -> str:
    return digest(
        {
            "query": query.model_dump(mode="json", exclude={"approval_id"}),
            "operation": operation,
            "destination": destination,
            "destination_environment": destination_environment,
        }
    )


class Controls:
    """Each operation re-reads owner facts using the authenticated individual LOGIN.

    No identity, grant, classification or approval table is writable by this role.
    Native source grants and egress remain the boundary against arbitrary Python.
    """

    def __init__(self, policy: AnalysisPolicy, env: Mapping[str, str]):
        if policy.governance is None:
            reject("individual_authority_required")
        self.policy, self.env = policy, env
        self.store: StateStore | None = None
        self.identity: Identity | None = None

    def __enter__(self) -> Controls:
        try:
            assert self.policy.governance is not None
            self.store = StateStore(self.policy.governance.authority, self.env)
            connection = self.store.connection
            connection.execute(SEARCH_PATH)
            login, current = connection.execute("SELECT session_user,current_user").fetchone()
            if login != current:
                reject("role_assumption")
            elevated = connection.execute(ELEVATED).fetchone()[0]
            if (
                elevated
                or connection.execute(
                    "SELECT has_schema_privilege(session_user,'public','CREATE')"
                ).fetchone()[0]
            ):
                reject("privileged_authority_role")
            safe = connection.execute(
                "SELECT COUNT(*)=%s AND COALESCE(bool_and("
                "c.relrowsecurity AND c.relforcerowsecurity "
                "AND NOT pg_has_role(session_user,c.relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,c.oid,"
                "'UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') "
                "AND NOT has_any_column_privilege(session_user,c.oid,'UPDATE,REFERENCES') "
                "AND (c.relname IN ('research_governance_event','research_observation') "
                "OR NOT has_any_column_privilege(session_user,c.oid,'INSERT'))),FALSE) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                reject("unsafe_or_mutable_authority_tables")
            maintenance = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM pg_policy p "
                "CROSS JOIN LATERAL unnest(p.polroles) r(role_id) "
                "WHERE p.polname='owner_maintenance' AND r.role_id<>0 "
                "AND pg_has_role(session_user,r.role_id,'MEMBER'))"
            ).fetchone()[0]
            if maintenance:
                reject("authority_maintenance_role_cannot_be_a_research_identity")
            self.identity = self._identity()
            connection.commit()
            return self
        except Exception:
            self.close()
            reject("authority_unavailable_or_unsafe")
        raise AssertionError("unreachable")

    def __exit__(self, *args) -> None:
        self.close()

    def close(self) -> None:
        if self.store is not None:
            self.store.close()
            self.store = None

    def _identity(self) -> Identity:
        assert self.store is not None
        row = self.store.execute(
            "SELECT login,principal,project,environment,purpose,enabled,source_logins "
            "FROM research_identity WHERE login=session_user"
        ).fetchone()
        if row is None:
            reject("unregistered_identity")
        return Identity(
            **dict(
                zip(
                    ("login", "principal", "project", "environment", "purpose", "enabled"),
                    row[:6],
                    strict=True,
                )
            ),
            source_logins=json.loads(row[6]),
        )

    def check_identity(self) -> Identity:
        identity = self._identity()
        if not identity.enabled:
            reject("revoked_identity")
        if (identity.principal, identity.project, identity.environment) != (
            self.policy.principal,
            self.policy.project,
            self.policy.environment,
        ):
            reject("identity_mismatch")
        self.identity = identity
        return identity

    def rule(self, dataset: str) -> Rule:
        assert self.store is not None
        identity = self.check_identity()
        if identity.purpose == "operations":
            reject("operations_identity_has_no_market_access")
        row = self.store.execute(
            "SELECT p.revision,p.mapping_hash,p.classification,p.fields,p.restrictions,"
            "g.operations,g.columns_json,g.max_rows,g.bulk_rows,p.destinations "
            "FROM research_dataset_policy p JOIN research_dataset_grant g "
            "ON p.dataset=g.dataset WHERE p.environment=? AND p.dataset=? AND g.login=?",
            (identity.environment, dataset, identity.login),
        ).fetchone()
        if row is None or dataset not in self.policy.grants:
            reject("dataset_not_granted")
        rule = Rule(
            revision=row[0],
            mapping_hash=row[1],
            classification=row[2],
            fields=json.loads(row[3]),
            restrictions=json.loads(row[4]),
            operations=json.loads(row[5]),
            columns=json.loads(row[6]),
            max_rows=row[7],
            bulk_rows=row[8],
            destinations=json.loads(row[9]),
        )
        mapping = self.policy.data.datasets[dataset]
        if hashlib.sha256(
            mapping.model_dump_json().encode()
        ).hexdigest() != rule.mapping_hash or set(rule.fields) != set(mapping.columns):
            reject("mapping_or_classification_drift")
        if rule.classification == "unknown" or "unknown" in rule.fields.values():
            reject("unclassified_dataset")
        if (
            rule.classification == "restricted" or "restricted" in rule.fields.values()
        ) and identity.purpose != "restricted":
            reject("restricted_identity_required")
        if not set(rule.columns) <= set(mapping.columns):
            reject("invalid_column_grant")
        return rule

    def visible_datasets(self) -> tuple[str, ...]:
        from jobs.common.analysis import AnalysisDenied

        self.check_identity()
        visible = []
        for name in sorted(self.policy.grants):
            try:
                self.rule(name)
            except AnalysisDenied:
                continue
            visible.append(name)
        return tuple(visible)

    def authorize(
        self,
        query: Query,
        operation: Operation = "query",
        *,
        destination: str | None = None,
        destination_environment: str | None = None,
    ) -> Rule:
        rule = self.rule(query.dataset)
        mapping = self.policy.data.datasets[query.dataset]
        selected = set(query.columns or mapping.columns)
        referenced = selected | set(query.order_by) | {f.column for f in query.filters}
        # The contract validator sees the full mapped contract, not only projection.
        referenced |= set(mapping.order_by)
        if mapping.contract:
            referenced |= set(mapping.contract.columns)
        if query.symbols and mapping.symbol_column:
            referenced.add(mapping.symbol_column)
        if (query.start is not None or query.end is not None) and mapping.time_column:
            referenced.add(mapping.time_column)
        if not referenced <= set(rule.columns):
            reject("column_not_granted")
        if ("query" if operation == "metadata" else operation) not in rule.operations:
            reject("operation_not_granted")
        if query.max_rows > min(rule.max_rows, self.policy.grants[query.dataset].max_rows):
            reject("row_ceiling")
        needs_approval = operation != "metadata" and query.max_rows > rule.bulk_rows
        if operation == "export":
            if "no_export" in rule.restrictions:
                reject("license_prohibits_export")
            if destination_environment not in {"dev", "stage", "prod"} or not destination:
                reject("invalid_export_destination")
            validate_destination(destination)
            if not any(
                destination.startswith(root.rstrip("/") + "/")
                for root in rule.destinations.get(cast(Environment, destination_environment), ())
            ):
                reject("destination_not_granted")
            cross = destination_environment != self.policy.environment
            if cross and "no_cross_environment" in rule.restrictions:
                reject("license_prohibits_cross_environment")
            needs_approval |= cross or self.policy.environment == "prod"
            needs_approval |= rule.classification == "restricted" or (
                "restricted" in rule.fields.values() or "approval_required" in rule.restrictions
            )
        if needs_approval or query.approval_id is not None:
            assert self.store is not None and self.identity is not None
            approval = self.store.execute(
                "SELECT request_hash,rule_hash,max_rows,expires_at,revoked,approver "
                "FROM research_approval WHERE approval_id=? AND login=?",
                (query.approval_id or "", self.identity.login),
            ).fetchone()
            if (
                approval is None
                or approval[0]
                != request_hash(query, operation, destination, destination_environment)
                or approval[1] != rule.digest
                or approval[2] < query.max_rows
                or approval[3] <= datetime.now(UTC)
                or approval[4]
                or approval[5] in {self.identity.login, self.identity.principal}
            ):
                reject("missing_expired_revoked_or_mismatched_approval")
        return rule

    def append(
        self,
        attempt: str,
        query: Query,
        operation: Operation,
        event: str,
        *,
        rule_hash: str | None = None,
        rows: int | None = None,
        destination: str | None = None,
        destination_environment: str | None = None,
        reason: str = "none",
        artifact_sha256: str | None = None,
        artifact_bytes: int | None = None,
    ) -> None:
        assert self.store is not None and self.identity is not None
        identity = self.identity
        try:
            self.store.execute(
                "INSERT INTO research_governance_event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    attempt,
                    datetime.now(UTC),
                    identity.environment,
                    identity.principal,
                    identity.project,
                    operation,
                    query.dataset,
                    request_hash(query, operation, destination, destination_environment),
                    rule_hash,
                    event,
                    reason,
                    rows,
                    digest(destination) if destination else None,
                    artifact_sha256,
                    artifact_bytes,
                ),
            )
            self.store.connection.commit()
        except Exception:
            self.store.connection.rollback()
            reject("audit_unavailable")

    @contextmanager
    def access(
        self,
        query: Query,
        operation: Operation = "query",
        *,
        destination: str | None = None,
        destination_environment: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        from jobs.common.analysis import AnalysisDenied
        from jobs.common.data_access.contracts import ContractError

        attempt = uuid.uuid4().hex
        scope: AccessScope = {
            "destination": destination,
            "destination_environment": destination_environment,
        }
        try:
            rule = self.authorize(query, operation, **scope)
        except (AnalysisDenied, ValueError):
            self.append(attempt, query, operation, "denied", reason="authorization", **scope)
            raise
        self.append(attempt, query, operation, "started", rule_hash=rule.digest, **scope)
        evidence: dict[str, Any] = {"governance_attempt": attempt}
        try:
            yield evidence
            final = self.authorize(query, operation, **scope)
            if final.digest != rule.digest:
                reject("policy_changed_during_operation")
        except Exception as error:
            self.append(
                attempt,
                query,
                operation,
                "failed",
                rule_hash=rule.digest,
                reason="quality" if isinstance(error, ContractError) else "operation",
                **scope,
            )
            raise
        else:
            self.append(
                attempt,
                query,
                operation,
                (
                    "read_completed"
                    if operation == "export" and not evidence.get("published")
                    else "completed"
                )
                if evidence.get("completed")
                else "abandoned",
                rule_hash=rule.digest,
                rows=evidence.get("rows"),
                artifact_sha256=evidence.get("artifact_sha256"),
                artifact_bytes=evidence.get("artifact_bytes"),
                **scope,
            )

    def preflight_source(self, source_name: str, source: Source) -> Binding:
        identity = self.check_identity()
        binding = identity.source_logins.get(source_name)
        if (
            binding is None
            or source.plugin != "postgresql"
            or binding.profile_hash != hashlib.sha256(source.model_dump_json().encode()).hexdigest()
        ):
            reject("source_profile_not_bound")
        return binding

    def source(self, source_name: str, source: Source, connection: Any) -> None:
        binding = self.preflight_source(source_name, source)
        connection.execute(SEARCH_PATH)
        login, current, database, elevated = connection.execute(
            "SELECT session_user,current_user,current_database(),(" + ELEVATED + ")"
        ).fetchone()
        connection.rollback()
        if login != current or login != binding.login or database != source.database or elevated:
            reject("source_identity_not_bound")
        connection.execute(SEARCH_PATH)
        connection.commit()


def validate_destination(destination: str) -> None:
    parts = urlsplit(destination)
    if (
        len(destination) > 2048
        or parts.scheme not in {"", "gs"}
        or parts.query
        or parts.fragment
        or parts.username
        or parts.password
        or "%" in destination
        or "\\" in destination
        or ".." in PurePosixPath(parts.path).parts
        or "//" in parts.path
        or not parts.path.endswith(".parquet")
        or (parts.scheme == "gs" and (not parts.netloc or not parts.path.startswith("/")))
        or (not parts.scheme and (parts.netloc or not Path(destination).is_absolute()))
    ):
        reject("noncanonical_export_destination")
