"""Audit recovery preserves records, scope, trusted digest and forced row security."""

import hashlib
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access import Query
from jobs.common.data_access.models import Source
from jobs.common.research.governance_admin import backup, restore
from tests.test_governance.test_authority import client

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def admin_source(f, database=None):
    return Source(
        plugin="postgresql",
        host="127.0.0.1",
        port=f["params"]["port"],
        database=database or f["database"],
        user="postgres",
        sslmode="disable",
        credential_env="REX004_ADMIN",
    )


def test_restore_to_isolated_empty_database_keeps_every_record_and_rls(governed_native):
    f = governed_native
    client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    path = f["tmp_path"] / "audit.json"
    evidence = backup(admin_source(f), f["env"], "dev", path)
    assert evidence["rows"] == 2 and path.stat().st_mode & 0o077 == 0
    target = f["database"] + "_restore"
    f["admin"].execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
    try:
        with psycopg.connect(**f["params"], dbname=target) as owner:
            owner.execute(Path("jobs/common/research/governance-schema.sql").read_text())
        actual = restore(admin_source(f, target), f["env"], "dev", path, evidence["sha256"])
        assert actual["rows"] == evidence["rows"] and actual["row_digest"] == evidence["row_digest"]
        assert actual["row_security_restored"]
        with pytest.raises(AnalysisDenied, match="not_empty"):
            restore(admin_source(f, target), f["env"], "dev", path, evidence["sha256"])
        with psycopg.connect(**f["params"], dbname=target) as owner:
            assert owner.execute(
                "SELECT relforcerowsecurity FROM pg_class WHERE relname='research_governance_event'"
            ).fetchone() == (True,)
        assert f["owner"].execute("SELECT COUNT(*) FROM research_governance_event").fetchone() == (
            2,
        )
    finally:
        f["admin"].execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(target)))


def test_restore_tampering_environment_and_runtime_role_denied(governed_native):
    f = governed_native
    client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    path = f["tmp_path"] / "audit.json"
    evidence = backup(admin_source(f), f["env"], "dev", path)
    with pytest.raises(AnalysisDenied, match="checksum"):
        restore(admin_source(f), f["env"], "dev", path, "0" * 64)
    with pytest.raises(AnalysisDenied, match="environment"):
        restore(admin_source(f), f["env"], "stage", path, evidence["sha256"])
    source = f["policies"]["alice"].governance.authority
    with pytest.raises(AnalysisDenied, match="owner"):
        backup(source, f["env"], "dev", f["tmp_path"] / "forbidden.json")
    assert not (f["tmp_path"] / "forbidden.json").exists()
    raw = path.read_bytes().replace(b'"principal": "alice"', b'"principal": "other"')
    path.write_bytes(raw)
    with pytest.raises(AnalysisDenied, match="row_digest"):
        restore(admin_source(f), f["env"], "dev", path, hashlib.sha256(raw).hexdigest())


def test_owner_revocation_stops_native_logins_and_live_source_sessions(governed_native):
    from jobs.common.research.governance_admin import revoke_identity
    from tests.test_governance.conftest import actor_environment

    f = governed_native
    connection = psycopg.connect(
        **(
            f["params"]
            | {"user": f["roles"]["reader_alice"], "password": f["passwords"]["reader_alice"]}
        ),
        dbname="jarvis_test",
    )
    assert connection.execute("SELECT COUNT(*) FROM derived_bars").fetchone()[0] > 0
    owner = admin_source(f)
    admins = {"source": owner.model_copy(update={"database": "jarvis_test"}), "audit": owner}
    result = revoke_identity(owner, f["env"], f["policies"]["alice"], admins)
    assert result["authority_disabled"] and result["sessions_terminated"] >= 1
    assert set(result["native_logins_disabled"]) == {
        f["roles"]["alice"],
        f["roles"]["reader_alice"],
        f["roles"]["auditor_alice"],
    }
    with pytest.raises(psycopg.OperationalError):
        connection.execute("SELECT 1")
    connection.close()
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(
            **(
                f["params"]
                | {"user": f["roles"]["reader_alice"], "password": f["passwords"]["reader_alice"]}
            ),
            dbname="jarvis_test",
        )
    with pytest.raises(AnalysisDenied):
        client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    assert client(f, "bob").read(Query(dataset="ohlcv_hourly", max_rows=10))[0].num_rows == 3
    assert f["owner"].execute(
        "SELECT COUNT(*) FROM research_governance_event WHERE operation='revoke' "
        "AND event='completed'"
    ).fetchone() == (1,)
    assert "REX004_ADMIN" not in actor_environment(f)


def test_nonsuperuser_owner_can_provision_forced_rls_and_restore_safe_aggregates(governed_native):
    from jobs.common.analysis import AnalysisPolicy

    f = governed_native
    target = f["database"] + "_owner"
    owner_role = f["roles"]["maintainer"]
    f["admin"].execute(
        sql.SQL("CREATE DATABASE {} OWNER {}").format(
            sql.Identifier(target), sql.Identifier(owner_role)
        )
    )
    try:
        params = f["params"] | {"user": owner_role, "password": f["passwords"]["maintainer"]}
        with psycopg.connect(**params, dbname=target) as owner:
            owner.execute(Path("jobs/common/research/governance-schema.sql").read_text())
            # The maintenance policy works without superuser/BYPASSRLS.
            for table in ("research_identity", "research_dataset_policy", "research_dataset_grant"):
                records = (
                    f["owner"]
                    .execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table)))
                    .fetchall()
                )
                for row in records:
                    owner.execute(
                        sql.SQL("INSERT INTO {} VALUES ({})").format(
                            sql.Identifier(table), sql.SQL(",").join(sql.Placeholder() for _ in row)
                        ),
                        row,
                    )
            role = sql.Identifier(f["roles"]["alice"])
            owner.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
            owner.execute(
                sql.SQL(
                    "GRANT SELECT ON "
                    "research_identity,research_dataset_policy,research_dataset_grant,"
                    "research_approval,research_observation,research_quality_status TO {}"
                ).format(role)
            )
            owner.execute(
                sql.SQL(
                    "GRANT INSERT ON research_governance_event,research_observation TO {}"
                ).format(role)
            )
        policy = f["policies"]["alice"]
        authority = policy.governance.authority.model_copy(update={"database": target})
        policy = AnalysisPolicy.model_validate(
            policy.model_copy(
                update={"governance": policy.governance.model_copy(update={"authority": authority})}
            ).model_dump()
        )
        assert (
            client(f, policy=policy).read(Query(dataset="ohlcv_hourly", max_rows=10))[0].num_rows
            == 3
        )
        with psycopg.connect(
            **(f["params"] | {"user": f["roles"]["alice"], "password": f["passwords"]["alice"]}),
            dbname=target,
        ) as actor:
            assert (
                actor.execute("SELECT audited_attempts FROM research_quality_status").fetchone()[0]
                > 0
            )
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                actor.execute("SELECT * FROM research_governance_event")
        source = admin_source(f, target).model_copy(
            update={"user": owner_role, "credential_env": "REX004_AUTH_MAINTAINER"}
        )
        evidence = backup(source, f["env"], "dev", f["tmp_path"] / "owner-audit.json")
        assert evidence["rows"] == 2
    finally:
        f["admin"].execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(target)))


def test_partial_native_revocation_stays_blocked_and_can_be_resumed(governed_native):
    from jobs.common.research.governance_admin import revoke_identity

    f = governed_native
    owner = admin_source(f)
    limited = owner.model_copy(
        update={
            "database": "jarvis_test",
            "user": f["roles"]["reader_bob"],
            "credential_env": "REX004_AUTH_READER_BOB",
        }
    )
    with pytest.raises(AnalysisDenied, match="incomplete_authority_remains_disabled"):
        revoke_identity(
            owner, f["env"], f["policies"]["alice"], {"source": limited, "audit": owner}
        )
    assert f["owner"].execute(
        "SELECT enabled FROM research_identity WHERE login=%s", (f["roles"]["alice"],)
    ).fetchone() == (False,)
    with pytest.raises(AnalysisDenied):
        client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    assert f["owner"].execute(
        "SELECT COUNT(*) FROM research_governance_event WHERE operation='revoke' AND event='failed'"
    ).fetchone() == (1,)
    result = revoke_identity(
        owner,
        f["env"],
        f["policies"]["alice"],
        {"source": owner.model_copy(update={"database": "jarvis_test"}), "audit": owner},
    )
    assert result["authority_disabled"]
