"""Owner-only bootstrap and checksum-verified restore of row-free research audit."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Model, Name, Source
from jobs.common.private_files import assert_private, secure_file
from jobs.common.research.governance import digest, reject


class AuditEvent(Model):
    event_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    attempt_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    recorded_at: datetime
    environment: Literal["dev", "stage", "prod"]
    principal: Name
    project: Name
    operation: Literal["query", "metadata", "export", "revoke"]
    dataset: Name
    request_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    rule_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    event: Literal[
        "started", "denied", "failed", "completed", "abandoned", "read_completed", "prepared"
    ]
    reason: Literal["none", "authorization", "quality", "operation"]
    rows_count: int | None = Field(default=None, ge=0, le=1_000_000)
    destination_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    artifact_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    artifact_bytes: int | None = Field(default=None, ge=0, le=16_000_000)

    @field_validator("recorded_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("audit timestamps must be aware")
        return value.astimezone(UTC)


class AuditBackup(Model):
    schema_version: Literal[1] = 1
    environment: Literal["dev", "stage", "prod"]
    events: tuple[AuditEvent, ...] = Field(max_length=10000)
    row_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


@contextmanager
def owner_audit(connection):
    try:
        row = connection.execute(
            "SELECT pg_has_role(session_user,c.relowner,'MEMBER') "
            "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relname='research_governance_event'"
        ).fetchone()
        if row != (True,):
            reject("audit_maintenance_requires_owner")
        # Transactional owner maintenance: runtime never observes RLS disabled.
        # Ordinary runtime INSERT/SELECT remains protected and cannot run DDL.
        connection.execute("ALTER TABLE research_governance_event NO FORCE ROW LEVEL SECURITY")
        yield
        connection.execute("ALTER TABLE research_governance_event FORCE ROW LEVEL SECURITY")
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def bootstrap(source: Source, env: dict[str, str]) -> None:
    store = StateStore(source, env)
    try:
        if not store.postgres:
            reject("governance_bootstrap_requires_postgresql")
        store.connection.execute(Path(__file__).with_name("governance-schema.sql").read_text())
    finally:
        store.close()


def backup(source: Source, env: dict[str, str], environment: str, destination: Path) -> dict:
    store = StateStore(source, env)
    try:
        with owner_audit(store.connection):
            columns = tuple(AuditEvent.model_fields)
            rows = store.execute(
                "SELECT " + ",".join(columns) + " FROM research_governance_event "
                "WHERE environment=? ORDER BY event_id LIMIT 10001",
                (environment,),
            ).fetchall()
            if len(rows) > 10000:
                reject("audit_backup_row_ceiling")
            events = tuple(
                AuditEvent.model_validate(dict(zip(columns, row, strict=True))) for row in rows
            )
            body = [event.model_dump(mode="json") for event in events]
            value = AuditBackup.model_validate(
                {"environment": environment, "events": events, "row_digest": digest(body)}
            )
            raw = value.model_dump_json(indent=2).encode()
            if len(raw) > 16_000_000:
                reject("audit_backup_byte_ceiling")
            descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                secure_file(destination)
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
            except Exception:
                destination.unlink(missing_ok=True)
                raise
            return {
                "rows": len(events),
                "row_digest": value.row_digest,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
            }
    finally:
        store.close()


def restore(
    source: Source, env: dict[str, str], environment: str, snapshot: Path, expected_sha256: str
) -> dict:
    assert_private(snapshot)
    with snapshot.open("rb") as handle:
        raw = handle.read(16_000_001)
    if len(raw) > 16_000_000 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        reject("audit_restore_checksum_mismatch")
    value = AuditBackup.model_validate_json(raw)
    if value.environment != environment or any(
        row.environment != environment for row in value.events
    ):
        reject("audit_restore_environment_mismatch")
    body = [row.model_dump(mode="json") for row in value.events]
    if value.row_digest != digest(body) or len({row.event_id for row in value.events}) != len(body):
        reject("audit_restore_row_digest_mismatch")
    store = StateStore(source, env)
    try:
        with owner_audit(store.connection):
            if store.execute("SELECT COUNT(*) FROM research_governance_event").fetchone() != (0,):
                reject("audit_restore_target_not_empty")
            for event in value.events:
                store.execute(
                    "INSERT INTO research_governance_event VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    tuple(event.model_dump().values()),
                )
            rows = store.execute(
                "SELECT "
                + ",".join(AuditEvent.model_fields)
                + " FROM research_governance_event ORDER BY event_id"
            ).fetchall()
            actual = [
                AuditEvent.model_validate(
                    dict(zip(AuditEvent.model_fields, row, strict=True))
                ).model_dump(mode="json")
                for row in rows
            ]
            if digest(actual) != value.row_digest:
                reject("audit_restore_readback_mismatch")
        return {
            "rows": len(rows),
            "row_digest": value.row_digest,
            "checksum_verified": True,
            "row_security_restored": True,
        }
    finally:
        store.close()


def revoke_identity(
    source: Source, env: dict[str, str], policy, native_admins: dict[str, Source]
) -> dict:
    """Disable the authority first, then native per-user logins and live sessions.

    No grants, source rows, audit rows or resource charges are deleted. A partial
    native failure leaves the authority disabled and requires owner reconciliation.
    Administrative credentials must never be mounted into research kernels.
    """
    from psycopg import sql

    from jobs.common.research.governance import ELEVATED, SEARCH_PATH

    if policy.governance is None:
        reject("individual_authority_required")
    target = policy.governance.authority
    if (source.host, source.port, source.database) != (target.host, target.port, target.database):
        reject("revocation_authority_profile_mismatch")
    store = StateStore(source, env)
    opened = []
    blocked = False
    try:
        store.connection.execute(SEARCH_PATH)
        row = store.execute(
            "SELECT principal,project,environment,source_logins FROM "
            "research_identity WHERE login=?",
            (target.user,),
        ).fetchone()
        if row is None or row[:3] != (policy.principal, policy.project, policy.environment):
            reject("revocation_identity_mismatch")
        bindings = json.loads(row[3])
        profiles = dict(policy.data.sources) | {"audit": policy.audit}
        if "admission" in bindings:
            from jobs.common.research.observability import ObservabilityConfig

            profiles["admission"] = ObservabilityConfig.from_env(env).admission_reader
        others = store.execute(
            "SELECT source_logins FROM research_identity WHERE login<>? AND enabled", (target.user,)
        ).fetchall()
        other_roles = {
            value["login"] for other in others for value in json.loads(other[0]).values()
        }
        for name, binding in bindings.items():
            if binding["login"] in other_roles:
                reject("native_reader_role_is_shared")
            configured = profiles.get(name)
            admin = native_admins.get(name)
            if (
                configured is None
                or admin is None
                or hashlib.sha256(configured.model_dump_json().encode()).hexdigest()
                != binding["profile_hash"]
                or (admin.host, admin.port, admin.database)
                != (configured.host, configured.port, configured.database)
            ):
                reject("native_revocation_requires_exact_source_owner_profiles")
            opened.append((binding["login"], StateStore(admin, env)))
        opened.append((target.user, store))
        for role, native in opened:
            native.connection.execute(SEARCH_PATH)
            if (
                role == native.source.user
                or native.execute(ELEVATED.replace("session_user", "?"), (role,)).fetchone()[0]
            ):
                reject("cannot_revoke_privileged_or_owner_identity")
            native.connection.commit()
        store.execute("UPDATE research_identity SET enabled=FALSE WHERE login=?", (target.user,))
        store.connection.commit()
        blocked = True
        disabled = []
        terminated = 0
        for role, native in opened:
            native.connection.execute(sql.SQL("ALTER ROLE {} NOLOGIN").format(sql.Identifier(role)))
            native.connection.commit()
            closed = native.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE "
                "usename=? AND pid<>pg_backend_pid()",
                (role,),
            ).fetchall()
            if any(not value[0] for value in closed):
                reject("native_session_termination_incomplete")
            native.connection.commit()
            disabled.append(role)
            terminated += len(closed)
        attempt = uuid.uuid4().hex
        store.execute(
            "INSERT INTO research_governance_event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                attempt,
                attempt,
                datetime.now(UTC),
                policy.environment,
                policy.principal,
                policy.project,
                "revoke",
                "_identity",
                digest({"login": target.user, "policy_hash": policy.digest}),
                None,
                "completed",
                "none",
                None,
                None,
                None,
                None,
            ),
        )
        store.connection.commit()
        return {
            "authority_disabled": True,
            "native_logins_disabled": disabled,
            "sessions_terminated": terminated,
            "audit_attempt": attempt,
        }
    except Exception:
        if blocked:
            try:
                store.connection.rollback()
                attempt = uuid.uuid4().hex
                store.execute(
                    "INSERT INTO research_governance_event "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        attempt,
                        attempt,
                        datetime.now(UTC),
                        policy.environment,
                        policy.principal,
                        policy.project,
                        "revoke",
                        "_identity",
                        digest({"login": target.user, "policy_hash": policy.digest}),
                        None,
                        "failed",
                        "operation",
                        None,
                        None,
                        None,
                        None,
                    ),
                )
                store.connection.commit()
            except Exception:
                store.connection.rollback()
            reject("native_revocation_incomplete_authority_remains_disabled")
        raise
    finally:
        for _, native in opened:
            if native is not store:
                native.close()
        store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["bootstrap", "backup", "restore", "revoke"])
    parser.add_argument("--environment", required=True, choices=["dev", "stage", "prod"])
    parser.add_argument("--path", type=Path)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_RESEARCH_GOVERNANCE_ADMIN_CONFIG", ""))
    if env.get("RP_ENV") != args.environment:
        reject("owner_operation_environment_mismatch")
    if args.action == "bootstrap":
        bootstrap(source, env)
        print(json.dumps({"bootstrapped": True}))
    elif args.action == "revoke":
        from jobs.common.analysis import AnalysisPolicy

        policy = AnalysisPolicy.from_env(env)
        raw = env.get("RP_RESEARCH_NATIVE_ADMINS", "")
        if len(raw) > 262144:
            reject("native_admin_profile_ceiling")
        admins = {name: Source.model_validate(value) for name, value in json.loads(raw).items()}
        print(json.dumps(revoke_identity(source, env, policy, admins)))
    elif args.action == "backup" and args.path is not None:
        print(json.dumps(backup(source, env, args.environment, args.path)))
    elif args.action == "restore" and args.path is not None and args.expected_sha256:
        print(json.dumps(restore(source, env, args.environment, args.path, args.expected_sha256)))
    else:
        parser.error("backup requires --path; restore also requires --expected-sha256")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
