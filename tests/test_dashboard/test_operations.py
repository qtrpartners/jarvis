"""Shared native capacity and fail-closed owner recovery; no cloud acceptance."""

import json
import time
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


def test_query_connections_reuse_only_idle_matching_logins_and_reset_session_state(dashboard):
    from jobs.common.data_access.adapters import PostgreSQLAdapter
    from jobs.common.data_access.connection_scope import connections

    f = dashboard
    adapter = PostgreSQLAdapter()
    source = f["accounts"]["alice"].analysis.governance.authority
    env = f["data_environments"]["alice"]
    with connections():
        first = adapter.connect(source, env)
        second = adapter.connect(source, env)
        physical = first.execute("SELECT 1").connection
        pid = first.info.backend_pid
        assert second.info.backend_pid != pid
        first.execute("SELECT set_config('application_name','owned_scope_probe',false)")
        first.commit()
        first.close()
        reused = adapter.connect(source, env)
        assert reused.info.backend_pid == pid
        assert reused.execute("SHOW application_name").fetchone() != ("owned_scope_probe",)
        assert reused.read_only is True
        assert first.closed
        reused.close()
        other_source = f["accounts"]["bob"].analysis.governance.authority
        other = adapter.connect(other_source, f["data_environments"]["bob"])
        assert other.info.backend_pid != pid
        assert other.execute("SELECT session_user").fetchone() == (other_source.user,)
        other.close()
        second.close()
    assert physical.closed
    with connections():
        fresh = adapter.connect(source, env)
        assert fresh.info.backend_pid != pid
        fresh.close()


def test_query_connection_reuse_never_accepts_a_changed_invalid_credential(dashboard):
    from jobs.common.data_access.adapters import PostgreSQLAdapter
    from jobs.common.data_access.connection_scope import connections

    f = dashboard
    source = f["accounts"]["alice"].analysis.governance.authority
    env = f["data_environments"]["alice"]
    assert source.credential_env
    bad = env | {source.credential_env: json.dumps({"password": "invalid-owned-fixture-only"})}
    with connections():
        good = PostgreSQLAdapter().connect(source, env)
        good.close()
        with pytest.raises(psycopg.OperationalError):
            PostgreSQLAdapter().connect(source, bad)


@pytest.mark.parametrize("drift", ["grant", "unsafe_role"])
def test_reused_query_authority_still_reads_current_grants_and_role_safety(dashboard, drift):
    from psycopg import sql

    from jobs.common.analysis import AnalysisDenied
    from jobs.common.data_access.connection_scope import connections
    from jobs.common.research.governance import Controls

    f = dashboard
    policy = f["accounts"]["alice"].analysis
    env = f["data_environments"]["alice"]
    with connections():
        with Controls(policy, env) as controls:
            assert controls.rule("positions")
            pid = controls.store.connection.info.backend_pid
        if drift == "grant":
            f["owner"].execute(
                "DELETE FROM research_dataset_grant WHERE login=%s AND dataset='positions'",
                (policy.governance.authority.user,),
            )
        else:
            f["owner"].execute(
                sql.SQL("GRANT UPDATE ON research_identity TO {}").format(
                    sql.Identifier(policy.governance.authority.user)
                )
            )
        f["owner"].commit()
        with pytest.raises(AnalysisDenied), Controls(policy, env) as controls:
            assert controls.store.connection.info.backend_pid == pid
            controls.rule("positions")


def test_query_connection_capacity_and_exception_close_every_physical_connection(dashboard):
    from jobs.common.data_access.adapters import PostgreSQLAdapter
    from jobs.common.data_access.connection_scope import connections
    from jobs.common.data_access.models import ConfigurationError

    f = dashboard
    source = f["accounts"]["alice"].analysis.governance.authority
    env = f["data_environments"]["alice"]
    physical = []
    with pytest.raises(RuntimeError, match="owned failure"), connections():
        for _ in range(8):
            lease = PostgreSQLAdapter().connect(source, env)
            physical.append(lease.execute("SELECT 1").connection)
        with pytest.raises(ConfigurationError, match="capacity"):
            PostgreSQLAdapter().connect(source, env)
        raise RuntimeError("owned failure")
    assert len(physical) == 8 and all(item.closed for item in physical)


def test_scoped_governed_evaluation_keeps_metrics_and_closes_all_connections(
    dashboard, monkeypatch
):
    from jobs.common.data_access import postgres_deadline
    from jobs.common.data_access.connection_scope import connections
    from jobs.common.research.runner import evaluate

    f = dashboard
    manifest = f["release"].manifest
    request = manifest.request.model_copy(update={"actor": "dashboard_demo"})
    env = f["data_environments"]["alice"]
    opened = []
    real_connect = postgres_deadline.open_connection

    def tracked(*args, **kwargs):
        connection = real_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(postgres_deadline, "open_connection", tracked)
    started = time.monotonic()
    baseline = evaluate(request, f["project"], manifest.code, env=env, cache_mode="bypass")
    baseline_seconds = time.monotonic() - started
    baseline_count = len(opened)
    assert all(connection.closed for connection in opened)
    opened.clear()
    started = time.monotonic()
    with connections():
        assert (
            evaluate(request, f["project"], manifest.code, env=env, cache_mode="bypass") == baseline
        )
    scoped_seconds = time.monotonic() - started
    assert 1 <= len(opened) <= 8
    assert all(connection.closed for connection in opened)
    print(
        "SQL_ONLY_QUERY_SCOPE "
        + json.dumps(
            {
                "baseline_connections": baseline_count,
                "scoped_connections": len(opened),
                "baseline_seconds": baseline_seconds,
                "scoped_seconds": scoped_seconds,
                "native_image_or_service_acceptance": False,
            }
        )
    )


def test_backend_event_checks_bound_account_and_current_viewer_before_any_audit(
    dashboard, monkeypatch
):
    from tornado import web

    from jobs.common.dashboard import hub

    f = dashboard
    _, review = publish(f)
    activate(f, review)  # SQL-only session setup; actual SDK audit is a Linux gate.
    with f["publisher"]() as author:
        author.grant(f["app"].hub, "demo", "user", f["workspace_users"]["alice"].username)
    with Registry(f["config"], f["dashboard_env"]) as registry:
        account = f["accounts"]["alice"].username
        record = registry.account(account)
        session = registry.claim(account)
        registry.bind_session(session["id"], account, record)
        registry.update(session["id"], status="running")
        registry.db.commit()
    service = object.__new__(DashboardBroker)
    service.config, service.env = f["config"], f["dashboard_env"]
    monkeypatch.setattr(hub, "DASHBOARDS", service)
    body = {"event": "query_started", "query": "a" * 32}
    for caller in [f["workspace_users"]["alice"].username, f["accounts"]["bob"].username]:
        with pytest.raises(web.HTTPError):
            hub.backend_event("demo", session["id"], caller, body)
    binding = hub.backend_event("demo", session["id"], account, body)
    assert binding["viewer"] == f["workspace_users"]["alice"].username
    assert hub.backend_event("demo", session["id"], account, body) == binding
    f["owner"].execute(
        "UPDATE workspace_user SET enabled=FALSE WHERE username=%s",
        (binding["viewer"],),
    )
    f["owner"].commit()
    with pytest.raises(WorkspaceError):
        hub.backend_event("demo", session["id"], account, body)
    rows = (
        f["owner"]
        .execute(
            "SELECT actor,operation FROM workspace_event WHERE session_id=%s "
            "AND operation LIKE 'dashboard_query_%%'",
            (session["id"],),
        )
        .fetchall()
    )
    assert rows == [(binding["viewer"], "dashboard_query_started:" + "a" * 32)]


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


def test_reconcilers_share_a_native_lock_and_release_it_after_failure(dashboard, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from jobs.common.dashboard.lifecycle import Lifecycle
    from jobs.common.workspaces.broker import Broker

    f = dashboard
    service = object.__new__(DashboardBroker)
    service.config, service.env = f["config"], f["dashboard_env"]
    entered, release = threading.Event(), threading.Event()
    calls = []

    def candidate(_):
        calls.append("candidate")
        entered.set()
        assert release.wait(10)
        raise WorkspaceError("owned fixture failure")

    monkeypatch.setattr(Lifecycle, "reconcile", candidate)
    monkeypatch.setattr(Broker, "reconcile", lambda _: calls.append("viewers"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.reconcile)
        assert entered.wait(10)
        assert service.reconcile() is False
        release.set()
        with pytest.raises(WorkspaceError):
            first.result(timeout=10)
    assert calls == ["candidate", "viewers"]
    monkeypatch.setattr(Lifecycle, "reconcile", lambda _: calls.append("recovered"))
    assert service.reconcile() is True
    assert calls[-2:] == ["recovered", "viewers"]


def test_unpublish_waits_for_inflight_cleanup_and_retry_does_not_change_version(
    dashboard, monkeypatch
):
    from jobs.common.dashboard.lifecycle import Lifecycle

    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    with Registry(f["config"], f["dashboard_env"]) as registry:
        session = registry.claim(f["accounts"]["bob"].username)
    broker = object.__new__(DashboardBroker)
    broker.config, broker.env = f["config"], f["dashboard_env"]
    calls = []

    def reconcile():
        calls.append(True)
        if len(calls) == 1:
            return False  # Another native reconciler still owns cleanup.
        with broker.registry() as registry:
            registry.update(session["id"], status="revoked")
        return True

    monkeypatch.setattr(broker, "reconcile", reconcile)
    service, key = Lifecycle(broker), uuid.uuid4().hex
    assert service.unpublish(f["app"].owner, f["app"].id, 1, key)["version"] == 2
    assert len(calls) == 2
    assert service.unpublish(f["app"].owner, f["app"].id, 1, key)["version"] == 2


def test_failed_resource_cleanup_holds_admission_until_retry_completes(dashboard):
    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    ledger = Admission(f["config"].admission, f["dashboard_env"])
    try:
        attempt = ledger.acquire("small", cost_labels("small", {"RP_COST_OWNER": "cleanup"}))
        with Registry(f["config"], f["dashboard_env"]) as registry:
            session = registry.claim(f["accounts"]["bob"].username)
            registry.update(session["id"], status="running", attempt=attempt)
        calls = []

        class Service(DashboardBroker):
            def cleanup_resources(self, session):
                calls.append("resources")
                if len(calls) == 1:
                    raise WorkspaceError("owned cleanup interruption")

            def clear_bundle(self, sid):
                calls.append("credentials")

        broker = object.__new__(Service)
        broker.config, broker.env = f["config"], f["dashboard_env"]
        with pytest.raises(WorkspaceError, match="interruption"):
            broker.finish(session, "revoked", checkpoint=False)
        assert f["owner"].execute(
            "SELECT status FROM resource_attempt WHERE id=%s", (attempt,)
        ).fetchone() == ("running",)
        assert f["owner"].execute(
            "SELECT status FROM workspace_session WHERE id=%s", (session["id"],)
        ).fetchone() == ("stopping",)
        assert broker.finish(session, "revoked", checkpoint=False)
        assert f["owner"].execute(
            "SELECT status FROM resource_attempt WHERE id=%s", (attempt,)
        ).fetchone() == ("cancelled",)
        assert calls == ["resources", "resources", "credentials"]
        assert broker.finish(session, "failed", checkpoint=False)
        assert calls == ["resources", "resources", "credentials"]
    finally:
        ledger.close()


def test_interrupted_preparation_keeps_cleanup_live_and_admission_held(dashboard):
    from jobs.common.workspaces.models import Endpoint

    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    calls = []

    class Service(DashboardBroker):
        def identity(self, username):
            user, policy = super().identity(username)
            sources = [
                *user.analysis.data.sources.values(),
                user.analysis.audit,
                user.analysis.governance.authority,
            ]
            # SQL fixture only: let prepare reach the injected home failure.
            # No Docker network or service is created by this test.
            egress = tuple(
                Endpoint(hostname=host, address="10.31.0.7", port=port)
                for host, port in {(source.host, source.port) for source in sources}
            )
            return user, policy.model_copy(update={"egress": egress})

        def image(self, policy):
            pass

        def cleanup_resources(self, session):
            calls.append("resources")
            if len(calls) == 1:
                raise WorkspaceError("owned interrupted cleanup")

        def clear_bundle(self, sid):
            pass

    def fail_home(*_):
        raise WorkspaceError("owned preparation failure")

    broker = object.__new__(Service)
    broker.config, broker.env = f["config"], f["dashboard_env"]
    broker.homes = SimpleNamespace(ensure=fail_home)
    broker.networks = SimpleNamespace(remove=lambda _: None)
    with pytest.raises(WorkspaceError, match="interrupted cleanup"):
        broker.prepare(f["accounts"]["bob"].username)
    with broker.registry() as registry:
        (session,) = registry.sessions()
    assert session["status"] == "stopping" and session["attempt_id"]
    assert f["owner"].execute(
        "SELECT status FROM resource_attempt WHERE id=%s", (session["attempt_id"],)
    ).fetchone() == ("running",)
    assert broker.reconcile()
    assert f["owner"].execute(
        "SELECT status FROM resource_attempt WHERE id=%s", (session["attempt_id"],)
    ).fetchone() == ("failed",)
    with broker.registry() as registry:
        assert not registry.sessions()
    assert calls == ["resources", "resources"]
