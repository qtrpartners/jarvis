"""Shared native capacity and fail-closed owner recovery; no cloud acceptance."""

import uuid
from types import SimpleNamespace

import psycopg
import pytest

from jobs.common.dashboard import admin
from jobs.common.dashboard.broker import DashboardBroker
from jobs.common.dashboard.store import Registry
from jobs.common.resources import Admission, ResourceError, cost_labels
from jobs.common.workspaces.models import WorkspaceError
from tests.test_dashboard.test_lifecycle import start
from tests.test_dashboard.test_registry import activate, allowed, publish

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_explicit_owner_capacity_shares_global_pool_and_retains_all_charges(dashboard):
    f = dashboard
    admin.capacity(
        f["owner"],
        "dev",
        max_cpu=10,
        max_memory_gib=20,
        small_concurrency=10,
        approved_by="synthetic_owner",
    )
    f["owner"].commit()
    ledger = Admission(f["config"].admission, f["dashboard_env"])
    try:
        attempts = [
            ledger.acquire(
                "small",
                cost_labels(
                    "small",
                    {
                        "RP_ENV": "dev",
                        "RP_COST_PROJECT": "test_project",
                        "RP_COST_OWNER": f"viewer_{i}",
                    },
                ),
            )
            for i in range(10)
        ]
        with pytest.raises(ResourceError, match="capacity"):
            ledger.acquire("small", cost_labels("small", {"RP_COST_OWNER": "eleventh"}))
        with pytest.raises(ResourceError, match="capacity"):
            ledger.acquire("medium", cost_labels("medium", {"RP_COST_OWNER": "batch"}))
        before = (
            f["owner"]
            .execute("SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt")
            .fetchone()
        )
        for attempt in attempts:
            ledger.finish(attempt, "cancelled")
        assert (
            f["owner"]
            .execute("SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt")
            .fetchone()
            == before
        )
        assert f["owner"].execute(
            "SELECT count(*) FROM resource_attempt WHERE status='running'"
        ).fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            f["controller"]("DELETE FROM resource_capacity RETURNING scope")
    finally:
        ledger.close()


def test_viewer_ledger_attribution_uses_the_real_human_without_changing_data_identity(dashboard):
    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    broker = SimpleNamespace(registry=lambda: Registry(f["config"], f["dashboard_env"]))
    for actor, user in f["accounts"].items():
        assert (
            DashboardBroker.cost_owner(broker, user)
            == f["workspace_users"][actor].analysis.principal
        )
        assert user.analysis.principal == "dashboard_demo"


def test_restored_registry_stays_blocked_until_owner_reconciliation_and_fresh_readiness(dashboard):
    f = dashboard
    release, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    assert allowed(f, "bob")
    assert admin.recovery_block(f["owner"], f["app"].hub, f["app"].id) == release
    f["owner"].commit()
    assert not allowed(f, "bob")
    with pytest.raises(psycopg.Error):
        start(f, review, expected=2)
    with pytest.raises(psycopg.Error, match="recovering"):
        f["owner"].execute(
            "UPDATE publication_hold SET released_at=clock_timestamp() WHERE ticket=%s",
            ("dashboard_active:" + f["app"].id,),
        )
    f["owner"].rollback()
    admin.member(
        f["owner"], f["app"].hub, "demo_group", f["workspace_users"]["bob"].username, enabled=False
    )
    assert admin.recovery_reconcile(f["owner"], f["app"].hub, f["app"].id) == 2
    f["owner"].commit()
    assert not allowed(f, "bob")
    assert activate(f, review, expected=2, request=uuid.uuid4().hex) == 3
    assert not allowed(f, "bob")


def test_ten_viewer_fixture_provisions_distinct_native_identities_and_sealed_bindings(dashboard):
    from tests.test_dashboard.load_fixture import provision

    f = dashboard
    provision(f)
    assert len(f["accounts"]) == 10
    assert len({u.uid for u in f["accounts"].values()}) == 10
    assert len({u.analysis.governance.authority.user for u in f["accounts"].values()}) == 10
    _, review = publish(f)
    assert activate(f, review) == 1
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    for actor in ["bob", *("load_" + str(i) for i in range(2, 10))]:
        assert allowed(f, actor)


def test_cold_start_quota_is_serialized_until_a_governed_query_finishes(dashboard):
    from tests.test_dashboard.load_fixture import provision

    f = dashboard
    provision(f)
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
    with Registry(f["config"], f["dashboard_env"]) as registry:
        first = registry.claim(f["accounts"]["alice"].username)
        registry.claim(f["accounts"]["bob"].username)
        assert not registry.cold_capacity(f["app"].id)
        with pytest.raises(WorkspaceError, match="cold-start"):
            registry.claim(f["accounts"]["load_2"].username)
        # SQL fixture for the trusted SDK's completion event; actual queries
        # and the browser-forgery denial remain in the Linux lane.
        registry.event(
            f["workspace_users"]["alice"].username,
            f["app"].id,
            "dashboard_query_finished:" + uuid.uuid4().hex,
            first["id"],
        )
        registry.db.commit()
        assert registry.cold_capacity(f["app"].id)
        registry.claim(f["accounts"]["load_2"].username)
