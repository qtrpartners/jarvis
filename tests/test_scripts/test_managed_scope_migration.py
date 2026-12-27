"""Native PostgreSQL migration preserves the enforced environment and all charges."""

import os
import uuid

import psycopg
import pytest
from psycopg import sql

from jobs.common.data_access.models import Source
from jobs.common.resources import Admission, AdmissionConfig, ResourceError, cost_labels
from scripts.migrate_managed_scope import migrate


@pytest.fixture
def database():
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires an owned disposable PostgreSQL server")
    database, writer = "scope_" + uuid.uuid4().hex, "writer_" + uuid.uuid4().hex
    options = dict(host="127.0.0.1", port=int(port), user="postgres", password="jarvis-test-only")
    with psycopg.connect(**options, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        admin.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD 'test-only'").format(sql.Identifier(writer))
        )
        try:
            with psycopg.connect(**options, dbname=database) as owner:
                source = Source(
                    plugin="postgresql",
                    host="127.0.0.1",
                    port=int(port),
                    database=database,
                    user="postgres",
                    sslmode="disable",
                    credential_env="TEST_AUTH",
                )
                env = {"RP_ENV": "stage", "TEST_AUTH": '{"password":"jarvis-test-only"}'}
                ledger = Admission(AdmissionConfig(state=source, initialize=True), env)
                ledger.close()
                for table in ("resource_scope", "resource_attempt"):
                    owner.execute(
                        sql.SQL("ALTER TABLE {} ADD CHECK (scope='stage')").format(
                            sql.Identifier(table)
                        )
                    )
                owner.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(writer))
                )
                owner.execute(
                    sql.SQL("GRANT SELECT,INSERT,UPDATE ON resource_scope TO {}").format(
                        sql.Identifier(writer)
                    )
                )
                owner.execute(
                    sql.SQL("GRANT SELECT,INSERT,UPDATE(status) ON resource_attempt TO {}").format(
                        sql.Identifier(writer)
                    )
                )
                owner.commit()
                config = AdmissionConfig(state=source.model_copy(update={"user": writer}))
                yield owner, config, env | {"TEST_AUTH": '{"password":"test-only"}'}
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
            admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(writer)))


def test_strict_scope_migration_keeps_worker_permissions_charges_and_environment(database):
    owner, config, env = database
    ledger = Admission(config, env)
    try:
        old = ledger.acquire("small", cost_labels("small", env))
        ledger.finish(old, "failed")
        ledger.config = config.model_copy(update={"managed": True})
        with pytest.raises(ResourceError, match="unavailable"):
            ledger.acquire("gpu-l4", cost_labels("gpu-l4", env))
        result = migrate(owner, "stage")
        assert result["changed"] and result["attempt_constraint_and_charges_unchanged"]
        owner.commit()
        assert not migrate(owner, "stage")["changed"]
        owner.commit()
        attempt = ledger.acquire("gpu-l4", cost_labels("gpu-l4", env))
        ledger.finish(attempt, "cancelled")
        assert ledger.store.execute(
            "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt WHERE id=?", (old,)
        ).fetchone() == (1830, 3660, "failed")
        assert ledger.store.execute(
            "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt WHERE id=?", (attempt,)
        ).fetchone() == (3720, 14880, "cancelled")
        ledger.store.connection.commit()
        for statement in (
            "INSERT INTO resource_scope VALUES ('dev','not-permitted')",
            "UPDATE resource_attempt SET scope='stage:managed'",
            "ALTER TABLE resource_scope ADD COLUMN must_be_denied TEXT",
            "DELETE FROM resource_attempt",
            "UPDATE resource_attempt SET cpu_seconds=0",
        ):
            with pytest.raises(
                (psycopg.errors.CheckViolation, psycopg.errors.InsufficientPrivilege)
            ):
                ledger.store.execute(statement)
            ledger.store.connection.rollback()
    finally:
        ledger.close()


def test_unknown_scope_constraint_is_not_rewritten(database):
    owner, _, _ = database
    owner.execute("ALTER TABLE resource_scope DROP CONSTRAINT resource_scope_scope_check")
    owner.execute("ALTER TABLE resource_scope ADD CHECK (length(scope)<64)")
    owner.commit()
    with pytest.raises(ValueError, match="unrecognized"):
        migrate(owner, "stage")
    assert owner.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid='resource_scope'::regclass AND contype='c'"
    ).fetchone() == ("CHECK ((length(scope) < 64))",)


def test_migration_rejects_another_environment(database):
    owner, _, _ = database
    with pytest.raises(ValueError, match="unrecognized"):
        migrate(owner, "dev")


def test_existing_broad_updates_are_narrowed_without_breaking_legacy_workers(database):
    from scripts.migrate_managed_scope import harden_runtime

    owner, config, env = database
    role = config.state.user
    owner.execute(sql.SQL("GRANT UPDATE ON resource_attempt TO {}").format(sql.Identifier(role)))
    owner.commit()
    ledger = Admission(config, env)
    try:
        old = ledger.acquire("small", cost_labels("small", env))
        ledger.finish(old, "failed")
        for _ in range(2):
            assert harden_runtime(owner, role)["charges_unchanged"]
            owner.commit()
        legacy = ledger.acquire("small", cost_labels("small", env))
        ledger.finish(legacy, "complete")
        for column in ("cpu_seconds", "memory_seconds", "labels", "expires", "cpu", "scope"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                ledger.store.execute(f"UPDATE resource_attempt SET {column}={column}")
            ledger.store.connection.rollback()
        assert ledger.store.execute(
            "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt WHERE id=?", (old,)
        ).fetchone() == (1830, 3660, "failed")
    finally:
        ledger.close()


def test_administrative_runtime_role_is_not_silently_reconfigured(database):
    from scripts.migrate_managed_scope import harden_runtime

    owner, config, _ = database
    owner.execute(sql.SQL("ALTER ROLE {} CREATEDB").format(sql.Identifier(config.state.user)))
    owner.commit()
    with pytest.raises(ValueError, match="administrative runtime role"):
        harden_runtime(owner, config.state.user)
