"""Observation freshness, tenant scope, immutable charges and honest cost coverage."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access import Query
from jobs.common.research.observability import (
    Dependency,
    RateCard,
    StorageHealth,
    StorageTarget,
    Usage,
    append_observation,
    compare_cost,
    report,
    storage_health,
)
from tests.test_data_access.test_derived_jobs import DAY
from tests.test_governance.test_authority import client
from tests.test_governance.test_cost_evidence import native_billing

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def configuration(f, actor="alice"):
    return f["env"] | {
        "RP_ANALYSIS_CONFIG": f["policies"][actor].model_dump_json(),
        "RP_RESEARCH_OBSERVABILITY_CONFIG": json.dumps(
            {
                "environment": "dev",
                "storage": [{"name": "workspace", "path": str(f["tmp_path"])}],
                "dependencies": ["source_database"],
            }
        ),
    }


def operator(f):
    return f["policies"]["alice"].governance.authority.model_copy(
        update={"user": f["roles"]["ops"], "credential_env": "REX004_AUTH_OPS"}
    )


def price(cloud="gcp"):
    return RateCard(
        version="reviewed_fixture_v1",
        cloud=cloud,
        region="us-central1",
        cpu_second="0.000018",
        memory_gib_second="0.000002",
        gpu_second="0.0001867",
        source_reference="gcp_cloud_run_pricing",
    )


@pytest.mark.parametrize(
    "offset",
    [
        timedelta(days=10, hours=23, minutes=59, seconds=59),
        timedelta(days=11, seconds=1),
        timedelta(days=366),
    ],
    ids=["before-midnight", "after-midnight", "next-year"],
)
def test_complete_scoped_view_preserves_stale_unknown_and_real_quality(governed_native, offset):
    f = governed_native
    env = configuration(f)
    # Publication fixtures use DAY; moving wall-clock windows eventually exclude
    # them. Bind the requested source partition and observation clock explicitly.
    stamp = datetime.combine(DAY, datetime.min.time(), tzinfo=UTC) + offset
    client(f).read(Query(dataset="ohlcv_hourly", max_rows=10))
    append_observation(
        operator(f),
        env,
        "dependency",
        "source_database",
        Dependency(state="incident", code="outage"),
        observed_at=stamp,
    )
    append_observation(
        operator(f),
        env,
        "storage",
        "workspace",
        StorageHealth(state="healthy", mounted=True),
        observed_at=stamp - timedelta(minutes=10),
    )
    value = Usage(
        resource_class="small",
        elapsed_seconds=70,
        cpu_seconds=69.4,
        peak_memory_bytes=27000000,
        cpu_quota=1,
        memory_limit_bytes=2 * 2**30,
        source="cgroup_v2",
        cloud="gcp",
        region="us-central1",
    )
    append_observation(
        f["policies"]["alice"].governance.authority,
        env,
        "usage",
        "alice_attempt",
        value,
        observed_at=stamp,
    )
    append_observation(
        f["policies"]["bob"].governance.authority,
        env,
        "usage",
        "bob_attempt",
        value,
        observed_at=stamp,
    )
    append_observation(
        operator(f), env, "pricing", "gcp_central", price(), ttl_seconds=86400, observed_at=stamp
    )
    observed = report(
        f["policies"]["alice"],
        env,
        DAY,
        DAY + timedelta(days=1),
        now=stamp,
    )
    assert observed["principal"] == "alice" and "bob_attempt" not in observed["usage"]
    assert observed["usage"]["alice_attempt"]["observation"]["cpu_seconds"] == 69.4
    assert observed["usage"]["alice_attempt"]["estimated_allocation_cost_usd"] is not None
    assert observed["storage"]["workspace"]["state"] == "stale"
    assert "observation" not in observed["storage"]["workspace"]
    assert observed["upstream"]["source_database"]["observation"]["state"] == "incident"
    assert observed["datasets"]["ohlcv_hourly"]["freshness"]["state"] == "stale"
    assert observed["quality"]["datasets"]["ohlcv_hourly"]["audited_attempts"] > 0
    assert observed["admission"]["state"] == "unknown"


def test_runtime_cannot_forge_health_pricing_billing_or_other_user(governed_native):
    f = governed_native
    source = f["policies"]["alice"].governance.authority
    for kind, payload in [
        ("storage", StorageHealth(state="healthy", mounted=True)),
        ("dependency", Dependency(state="healthy", code="ok")),
        ("pricing", price()),
    ]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            append_observation(source, configuration(f), kind, "forged", payload)
    with pytest.raises(AnalysisDenied):
        append_observation(
            source, configuration(f), "billing", "forged", native_billing(), subject="alice"
        )
    future = datetime.now(UTC) + timedelta(hours=1)
    append_observation(
        operator(f),
        configuration(f),
        "dependency",
        "source_database",
        Dependency(state="healthy", code="ok"),
        observed_at=future,
    )
    observed = report(
        f["policies"]["alice"],
        configuration(f),
        datetime.now(UTC).date(),
        datetime.now(UTC).date() + timedelta(days=1),
    )
    assert observed["upstream"]["source_database"]["state"] == "unknown"
    assert observed["usage"] == {} and observed["storage"]["workspace"]["state"] == "unknown"


def test_native_admission_projection_exposes_only_owned_charges_and_refuses_writer(governed_native):
    f = governed_native
    owner = f["owner"]
    today = datetime.now(UTC).date()
    owner.execute(
        "CREATE TABLE resource_attempt (id TEXT,scope TEXT,class TEXT,day "
        "TEXT,cpu_seconds BIGINT,memory_seconds BIGINT,status TEXT,labels TEXT)"
    )
    for actor in ("alice", "bob"):
        owner.execute(
            "INSERT INTO resource_attempt VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                actor + "_attempt",
                "dev",
                "small",
                today.isoformat(),
                1830,
                3660,
                "complete",
                json.dumps({"cost_project": "test_project", "cost_owner": actor}),
            ),
        )
    owner.execute(Path("jobs/common/research/admission-view.sql").read_text())
    for actor in ("alice", "bob"):
        role = f["roles"]["observer_" + actor]
        owner.execute(
            "INSERT INTO research_admission_identity VALUES (%s,%s,%s,%s)",
            (role, "dev", "test_project", actor),
        )
        owner.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
        owner.execute(
            sql.SQL("GRANT SELECT ON research_admission_view TO {}").format(sql.Identifier(role))
        )
    source = f["policies"]["alice"].governance.authority.model_copy(
        update={
            "user": f["roles"]["observer_alice"],
            "credential_env": "REX004_AUTH_OBSERVER_ALICE",
        }
    )
    raw = json.loads(
        owner.execute(
            "SELECT source_logins FROM research_identity WHERE login=%s", (f["roles"]["alice"],)
        ).fetchone()[0]
    )
    raw["admission"] = {
        "login": source.user,
        "profile_hash": hashlib.sha256(source.model_dump_json().encode()).hexdigest(),
    }
    owner.execute(
        "UPDATE research_identity SET source_logins=%s WHERE login=%s",
        (json.dumps(raw), f["roles"]["alice"]),
    )
    owner.commit()
    env = configuration(f)
    config = json.loads(env["RP_RESEARCH_OBSERVABILITY_CONFIG"])
    config["admission_reader"] = source.model_dump(mode="json")
    env["RP_RESEARCH_OBSERVABILITY_CONFIG"] = json.dumps(config)
    observed = report(f["policies"]["alice"], env, today, today + timedelta(days=1))
    assert observed["admission"]["state"] == "known"
    assert (
        observed["admission"]["attempts"] == 1
        and observed["admission"]["reserved_cpu_seconds"] == 1830
    )
    with psycopg.connect(
        **(f["params"] | {"user": source.user, "password": f["passwords"]["observer_alice"]}),
        dbname=f["database"],
        autocommit=True,
    ) as observer:
        assert observer.execute("SELECT id FROM research_admission_view").fetchall() == [
            ("alice_attempt",)
        ]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            observer.execute("SELECT * FROM resource_attempt")
    owner.execute(
        sql.SQL("GRANT UPDATE(status) ON resource_attempt TO {}").format(
            sql.Identifier(source.user)
        )
    )
    owner.commit()
    assert (
        report(f["policies"]["alice"], env, today, today + timedelta(days=1))["admission"]["state"]
        == "unknown"
    )
    assert owner.execute("SELECT SUM(cpu_seconds) FROM resource_attempt").fetchone() == (3660,)


def test_cost_agreement_is_scoped_and_out_of_tolerance_visible(governed_native):
    f = governed_native
    value = native_billing(estimated=70.1, observed=70.3)
    assert compare_cost(value, price())["state"] == "within_tolerance"
    assert (
        compare_cost(value.model_copy(update={"estimated_billable_seconds": 60}), price())["state"]
        == "outside_tolerance"
    )
    assert (
        compare_cost(value, price().model_copy(update={"region": "us-east1"}))["state"] == "unknown"
    )
    append_observation(
        operator(f), configuration(f), "billing", "alice_attempt", value, subject="alice"
    )
    append_observation(
        operator(f), configuration(f), "billing", "bob_attempt", value, subject="bob"
    )
    append_observation(
        operator(f), configuration(f), "pricing", "gcp_central", price(), ttl_seconds=86400
    )
    today = datetime.now(UTC).date()
    observed = report(f["policies"]["alice"], configuration(f), today, today + timedelta(days=1))
    assert observed["cost_comparisons"]["alice_attempt"]["state"] == "within_tolerance"
    assert "bob_attempt" not in observed["cost_comparisons"]


def test_missing_mount_is_never_a_healthy_underlying_disk(governed_native):
    target = StorageTarget(name="shared", path=str(governed_native["tmp_path"]), require_mount=True)
    assert storage_health(target).state == "unavailable"
    assert storage_health(target.model_copy(update={"require_mount": False})).capacity_bytes > 0


def test_admission_outage_and_untrusted_payload_do_not_hide_other_signals(
    governed_native, monkeypatch
):
    from types import SimpleNamespace

    from jobs.common.data_access.models import Source
    from jobs.common.research import observability

    f = governed_native
    owner = f["owner"]
    owner.execute(
        "INSERT INTO research_observation VALUES ('bad_payload','dev','_platform','test_project',"
        "'dependency','source_database',now(),now()+interval '5 minutes',%s)",
        ('{"state":"healthy","code":"ok","password":"PRIVATE_UNSAFE_VALUE"}',),
    )
    owner.commit()
    today = datetime.now(UTC).date()
    view = report(f["policies"]["alice"], configuration(f), today, today + timedelta(days=1))
    assert view["upstream"]["source_database"]["state"] == "unknown"
    assert "PRIVATE_UNSAFE_VALUE" not in json.dumps(view)

    def unavailable(*args, **kwargs):
        raise RuntimeError("private connection details")

    monkeypatch.setattr(observability, "StateStore", unavailable)
    value = observability.admission(
        Source(plugin="postgresql", host="127.0.0.1"),
        f["policies"]["alice"],
        configuration(f),
        today,
        today + timedelta(days=1),
        [],
        SimpleNamespace(preflight_source=lambda *args: None),
    )
    assert value["state"] == "unknown" and "private" not in json.dumps(value)
