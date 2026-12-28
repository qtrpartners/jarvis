"""Native transaction faults; SQL-only attestations are not runtime qualification."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import psycopg
import pytest

from jobs.common.dashboard import admin
from jobs.common.dashboard.lifecycle import Lifecycle
from jobs.common.dashboard.store import Registry
from jobs.common.data_access.incremental import StateStore
from jobs.common.workspaces.models import WorkspaceError
from tests.test_dashboard.test_registry import activate, allowed, publish

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def start(f, review, expected=0, key=None):
    return f["controller"](
        "SELECT dashboard_candidate_start(%s,%s,%s,%s,%s,%s)",
        (f["app"].hub, f["app"].owner, f["app"].id, review, expected, key or uuid.uuid4().hex),
    )[0]


def attest(f, candidate):
    # Explicit native-SQL fixture. Actual authenticated image execution is
    # exercised by the separate Linux/browser lane, never inferred from this.
    f["controller"]("SELECT dashboard_candidate_attempt(%s,%s)", (candidate["id"], "sql-fixture"))
    f["controller"](
        "SELECT dashboard_candidate_finish(%s,%s,TRUE)",
        (candidate["id"], f["release"].readiness_metrics_sha256),
    )


def commit(f, c):
    return f["controller"](
        "SELECT dashboard_activate(%s,%s,%s,%s,%s,%s)",
        (c["hub"], c["actor"], c["app_id"], c["review_id"], c["expected_version"], c["id"]),
    )[0]


def test_direct_activation_and_old_primitive_cannot_bypass_readiness(dashboard):
    f = dashboard
    _, review = publish(f)
    c = start(f, review)
    with pytest.raises(psycopg.Error, match="readiness"):
        commit(f, c)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        f["controller"](
            "SELECT _dashboard_activate_unchecked(%s,%s,%s,%s,0,%s)",
            (c["hub"], c["actor"], c["app_id"], review, c["id"]),
        )
    assert f["owner"].execute("SELECT state,version FROM dashboard_app").fetchone() == (
        "unpublished",
        0,
    )


def test_concurrent_duplicate_request_starts_one_check_and_conflicts_are_denied(dashboard):
    f = dashboard
    _, review = publish(f)
    key = uuid.uuid4().hex
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda _: start(f, review, key=key), range(2)))
    assert sorted(c["created"] for c in result) == [False, True]
    with pytest.raises(psycopg.Error, match="conflict"):
        start(f, review, expected=1, key=key)
    with pytest.raises(psycopg.errors.UniqueViolation):
        start(f, review)
    attest(f, result[0])
    assert commit(f, result[0]) == commit(f, result[0]) == 1


@pytest.mark.parametrize("failure", ["unauthenticated", "result", "cancel", "review", "deadline"])
def test_bad_candidate_cannot_replace_accepted_service(dashboard, failure):
    f = dashboard
    release, review = publish(f)
    assert activate(f, review) == 1
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
    c = start(f, review, expected=1)
    f["controller"]("SELECT dashboard_candidate_attempt(%s,%s)", (c["id"], "sql-fixture"))
    if failure == "cancel":
        f["controller"](
            "SELECT dashboard_candidate_cancel(%s,%s,%s,%s)",
            (c["hub"], c["actor"], c["app_id"], c["id"]),
        )
    elif failure == "review":
        with f["publisher"]("ops") as reviewer:
            reviewer.revoke_review(review)
    elif failure == "deadline":
        f["owner"].execute(
            "UPDATE dashboard_candidate SET deadline=clock_timestamp()-interval '1 second' "
            "WHERE id=%s",
            (c["id"],),
        )
        f["owner"].commit()
    with pytest.raises(psycopg.Error, match="readiness failed"):
        f["controller"](
            "SELECT dashboard_candidate_finish(%s,%s,%s)",
            (
                c["id"],
                "f" * 64 if failure == "result" else f["release"].readiness_metrics_sha256,
                failure != "unauthenticated",
            ),
        )
    assert f["owner"].execute("SELECT active_release,version FROM dashboard_app").fetchone() == (
        release,
        1,
    )
    if failure != "review":
        assert allowed(f, "alice")


@pytest.mark.parametrize("change", ["group", "grant", "data", "capacity", "expiry"])
def test_authority_changes_between_readiness_and_switch_fail_closed(dashboard, change):
    f = dashboard
    release, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    c = start(f, review, expected=1)
    attest(f, c)
    if change == "group":
        admin.member(
            f["owner"], c["hub"], "demo_group", f["workspace_users"]["bob"].username, enabled=False
        )
    elif change == "grant":
        with f["publisher"]() as author:
            author.grant(c["hub"], c["app_id"], "group", "demo_group", enabled=False)
    elif change == "data":
        f["owner"].execute(
            "UPDATE publication_dataset SET allow_report=FALSE WHERE login=%s",
            (f["accounts"]["alice"].analysis.governance.authority.user,),
        )
    elif change == "capacity":
        admin.capacity(
            f["owner"],
            "dev",
            max_cpu=10,
            max_memory_gib=20,
            small_concurrency=10,
            approved_by="synthetic_owner",
        )
    else:
        f["owner"].execute(
            "UPDATE dashboard_candidate SET ready_until=clock_timestamp()-interval '1 second' "
            "WHERE id=%s",
            (c["id"],),
        )
    f["owner"].commit()
    with pytest.raises(psycopg.Error):
        commit(f, c)
    assert f["owner"].execute("SELECT active_release,version FROM dashboard_app").fetchone() == (
        release,
        1,
    )


def test_probe_authority_is_short_lived_and_bound_to_exact_app_login(dashboard):
    f = dashboard
    _, review = publish(f)
    c = start(f, review)
    for actor, user in f["accounts"].items():
        state = StateStore(user.analysis.governance.authority, f["data_environments"][actor])
        try:
            assert state.connection.execute(
                "SELECT dashboard_probe_authorize(%s)", (c["id"],)
            ).fetchone() == (user.username == c["account"],)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                state.connection.execute(
                    "SELECT dashboard_candidate_finish(%s,%s,TRUE)",
                    (c["id"], f["release"].readiness_metrics_sha256),
                )
        finally:
            state.close()
    attest(f, c)
    assert f["controller"]("SELECT dashboard_candidate_live(%s)", (c["id"],)) == (False,)


def test_controller_cleans_before_commit_and_failed_check_preserves_previous(
    dashboard, monkeypatch
):
    f = dashboard
    release, review = publish(f)
    service = Lifecycle(
        SimpleNamespace(
            config=f["config"],
            env=f["dashboard_env"],
            registry=lambda: Registry(f["config"], f["dashboard_env"]),
        )
    )
    order = []

    def probe(c, _):
        order.append("probe")
        f["controller"]("SELECT dashboard_candidate_attempt(%s,%s)", (c["id"], "sql-fixture"))
        return {"metrics_sha256": f["release"].readiness_metrics_sha256, "authenticated": True}

    def clean(c):
        order.append("cleanup")
        assert f["controller"]("SELECT state FROM dashboard_candidate WHERE id=%s", (c["id"],)) == (
            "checking",
        )

    monkeypatch.setattr(service, "probe", probe)
    monkeypatch.setattr(service, "cleanup", clean)
    key = uuid.uuid4().hex
    assert service.publish(f["app"].owner, f["app"].id, review, 0, key)["version"] == 1
    assert service.publish(f["app"].owner, f["app"].id, review, 0, key)["version"] == 1
    assert order == ["probe", "cleanup"]
    monkeypatch.setattr(service, "probe", lambda *_: (_ for _ in ()).throw(WorkspaceError("fault")))
    failed = uuid.uuid4().hex
    with pytest.raises(WorkspaceError, match="previous release retained"):
        service.publish(f["app"].owner, f["app"].id, review, 1, failed)
    status = service.status(f["app"].owner, f["app"].id)
    assert status["active_release"] == release and status["version"] == 1
    assert status["candidates"][0]["state"] == "failed"
    with pytest.raises(psycopg.Error):
        service.status(f["workspace_users"]["bob"].username, f["app"].id)
