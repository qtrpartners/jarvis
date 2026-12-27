"""Real authentication, owner policy, RLS, native privileges and revocation."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access import DataClient, Filter, Query
from jobs.common.research.governance import Controls, request_hash
from tests.test_governance.conftest import actor_environment

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def client(fixture, actor="alice", policy=None):
    policy = policy or fixture["policies"][actor]
    env = actor_environment(fixture, actor) | {"RP_ANALYSIS_CONFIG": policy.model_dump_json()}
    return DataClient.from_env(env)


def test_real_individual_query_and_row_free_receipts(governed_native):
    f = governed_native
    result, metadata = client(f).read(
        Query(dataset="ohlcv_hourly", max_rows=10, timeout_seconds=10)
    )
    assert result.num_rows == 3
    assert metadata["analysis"]["principal"] == "alice"
    rows = (
        f["owner"]
        .execute(
            "SELECT principal,event,request_hash FROM research_governance_event "
            "ORDER BY recorded_at"
        )
        .fetchall()
    )
    assert [r[:2] for r in rows] == [("alice", "started"), ("alice", "completed")]
    assert all(len(r[2]) == 64 for r in rows)
    assert client(f).datasets() == ("ohlcv_hourly",)


def test_claimed_identity_environment_and_source_drift_fail_closed(governed_native):
    f = governed_native
    p = f["policies"]["alice"]
    for change in ({"principal": "bob"}, {"environment": "stage"}, {"project": "another_project"}):
        wrong = p.model_copy(update=change)
        with (
            pytest.raises(AnalysisDenied),
            Controls(wrong, f["env"]) as controls,
            controls.access(Query(dataset="ohlcv_hourly", max_rows=10)),
        ):
            pytest.fail("identity changed")
    wrong_source = p.data.model_copy(
        update={
            "sources": {
                "source": p.data.sources["source"].model_copy(
                    update={"user": f["roles"]["reader_bob"]}
                )
            }
        }
    )
    with pytest.raises(Exception, match="governance|database connection failed"):
        client(f, policy=p.model_copy(update={"data": wrong_source})).read(
            Query(dataset="ohlcv_hourly", max_rows=10)
        )
    assert (
        f["owner"]
        .execute("SELECT COUNT(*) FROM research_governance_event WHERE event='denied'")
        .fetchone()[0]
        == 3
    )


def test_unknown_and_restricted_classifications_are_not_inferred(governed_native):
    f = governed_native
    for classification in ("unknown", "restricted"):
        f["owner"].execute(
            "UPDATE research_dataset_policy SET classification=%s", (classification,)
        )
        f["owner"].commit()
        with pytest.raises(AnalysisDenied):
            client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
        assert client(f).datasets() == ()


def test_bulk_approval_is_exact_expiring_and_owner_controlled(governed_native):
    f = governed_native
    query = Query(dataset="ohlcv_hourly", max_rows=100, approval_id="approval_one")
    p = f["policies"]["alice"]
    with Controls(p, f["env"]) as controls:
        rule = controls.rule(query.dataset)
    with pytest.raises(AnalysisDenied):
        client(f).read(query)
    f["owner"].execute(
        "INSERT INTO research_approval VALUES (%s,%s,%s,%s,%s,%s,FALSE,%s)",
        (
            "approval_one",
            f["roles"]["alice"],
            request_hash(query),
            rule.digest,
            100,
            datetime.now(UTC) + timedelta(minutes=5),
            "source_owner",
        ),
    )
    f["owner"].commit()
    assert client(f).read(query)[0].num_rows == 3
    for q in (
        query.model_copy(update={"max_rows": 99}),
        query.model_copy(
            update={"filters": (Filter(column="symbol", value="PRIVATE_QUERY_VALUE"),)}
        ),
    ):
        with pytest.raises(AnalysisDenied):
            client(f).read(q)
    f["owner"].execute("UPDATE research_approval SET revoked=TRUE")
    f["owner"].commit()
    with pytest.raises(AnalysisDenied):
        client(f).read(query)
    receipts = (
        f["owner"].execute("SELECT request_hash,reason FROM research_governance_event").fetchall()
    )
    assert "PRIVATE_QUERY_VALUE" not in json.dumps(receipts)


def test_revocation_during_stream_prevents_success(governed_native):
    f = governed_native
    with (
        pytest.raises(AnalysisDenied, match="revoked"),
        client(f).scan(Query(dataset="ohlcv_hourly", max_rows=10)) as stream,
    ):
        assert list(stream)
        f["owner"].execute(
            "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["alice"],)
        )
        f["owner"].commit()
    assert (
        f["owner"]
        .execute("SELECT event FROM research_governance_event ORDER BY recorded_at DESC LIMIT 1")
        .fetchone()[0]
        == "failed"
    )


def test_native_authority_source_and_audit_privileges(governed_native):
    f = governed_native
    role = f["roles"]["alice"]
    params = f["params"] | {
        "user": role,
        "password": f["passwords"]["alice"],
        "dbname": f["database"],
    }
    with psycopg.connect(**params, autocommit=True) as connection:
        assert connection.execute("SELECT principal FROM research_identity").fetchall() == [
            ("alice",)
        ]
        for statement in (
            "UPDATE research_dataset_grant SET max_rows=1000000",
            "DELETE FROM research_governance_event",
            "SELECT * FROM research_governance_event",
            "TRUNCATE research_governance_event",
            "INSERT INTO research_approval VALUES ('self','x','x','x',1,now(),FALSE,'x')",
            "CREATE TABLE public.forbidden(x INTEGER)",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute(statement)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(
                "INSERT INTO research_observation VALUES "
                "('bad','dev','bob','test_project','usage','bad',now(),now(),'{}')"
            )
    reader = f["params"] | {
        "user": f["roles"]["reader_alice"],
        "password": f["passwords"]["reader_alice"],
        "dbname": "jarvis_test",
    }
    with psycopg.connect(**reader, autocommit=True) as connection:
        for statement in (
            "DELETE FROM derived_bars",
            "SELECT * FROM derived_positions",
            "ALTER TABLE derived_bars ADD COLUMN bad TEXT",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute(statement)


def test_distinct_secrets_and_restricted_source_cannot_be_impersonated(governed_native):
    from psycopg import sql

    from jobs.common.analysis import Grant

    f = governed_native
    assert "REX004_ADMIN" not in actor_environment(f)
    assert "REX004_AUTH_BOB" not in actor_environment(f)
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(
            **(f["params"] | {"user": f["roles"]["bob"], "password": f["passwords"]["alice"]}),
            dbname=f["database"],
        )
    f["source_admin"].execute(
        sql.SQL("GRANT SELECT ON derived_positions TO {}").format(
            sql.Identifier(f["roles"]["reader_bob"])
        )
    )
    f["source_admin"].commit()
    policy = f["policies"]["bob"]
    mapping = policy.data.datasets["positions"]
    f["policies"]["bob"] = policy.model_copy(
        update={"grants": policy.grants | {"positions": Grant(max_rows=100)}}
    )
    f["owner"].execute(
        "UPDATE research_identity SET purpose=%s WHERE login=%s", ("restricted", f["roles"]["bob"])
    )
    f["owner"].execute(
        "INSERT INTO research_dataset_policy VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            "dev",
            "positions",
            "restricted_v1",
            hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
            "restricted",
            json.dumps(dict.fromkeys(mapping.columns, "restricted")),
            '["no_export"]',
            "{}",
        ),
    )
    f["owner"].execute(
        "INSERT INTO research_dataset_grant VALUES (%s,%s,%s,%s,%s,%s)",
        (f["roles"]["bob"], "positions", '["query"]', json.dumps(list(mapping.columns)), 100, 50),
    )
    f["owner"].commit()
    assert client(f, "bob").read(Query(dataset="positions", max_rows=10))[0].num_rows > 0
    with pytest.raises(AnalysisDenied):
        client(f, "alice").read(Query(dataset="positions", max_rows=10))


def test_column_grants_expired_approvals_and_inherited_admin_roles_are_rejected(governed_native):
    from psycopg import sql

    f = governed_native
    original = list(f["policies"]["alice"].data.datasets["ohlcv_hourly"].columns)
    f["owner"].execute(
        "UPDATE research_dataset_grant SET columns_json=%s WHERE login=%s",
        (json.dumps([column for column in original if column != "close"]), f["roles"]["alice"]),
    )
    f["owner"].commit()
    with pytest.raises(AnalysisDenied, match="column"):
        client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    f["owner"].execute(
        "UPDATE research_dataset_grant SET columns_json=%s WHERE login=%s",
        (json.dumps(original), f["roles"]["alice"]),
    )
    f["owner"].commit()
    query = Query(dataset="ohlcv_hourly", max_rows=100, approval_id="expired")
    with Controls(f["policies"]["alice"], f["env"]) as controls:
        rule = controls.rule(query.dataset)
    f["owner"].execute(
        "INSERT INTO research_approval VALUES (%s,%s,%s,%s,%s,%s,FALSE,%s)",
        (
            "expired",
            f["roles"]["alice"],
            request_hash(query),
            rule.digest,
            100,
            datetime.now(UTC) - timedelta(minutes=1),
            "source_owner",
        ),
    )
    f["owner"].commit()
    with pytest.raises(AnalysisDenied, match="expired"):
        client(f).read(query)
    f["owner"].execute(
        sql.SQL("GRANT pg_read_all_data TO {}").format(sql.Identifier(f["roles"]["alice"]))
    )
    f["owner"].commit()
    with pytest.raises(AnalysisDenied, match="unsafe"):
        client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))


def test_changed_source_profile_is_rejected_before_connecting(governed_native, monkeypatch):
    from jobs.common.data_access.adapters import PostgreSQLAdapter

    f = governed_native
    policy = f["policies"]["alice"]
    changed = policy.data.model_copy(
        update={
            "sources": {
                "source": policy.data.sources["source"].model_copy(
                    update={"database": "unapproved_database"}
                )
            }
        }
    )

    def forbidden(*args, **kwargs):
        pytest.fail("unapproved source connection attempted")

    original = PostgreSQLAdapter.connect

    def connect(self, source, env):
        if source.database == "unapproved_database":
            return forbidden()
        return original(self, source, env)

    monkeypatch.setattr(PostgreSQLAdapter, "connect", connect)
    with pytest.raises(AnalysisDenied, match="source_profile_not_bound"):
        client(f, policy=policy.model_copy(update={"data": changed})).read(
            Query(dataset="ohlcv_hourly", max_rows=10)
        )
