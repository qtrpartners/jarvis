"""Native immutable releases, separate SQL approval, audience and current revocation."""

import os
import uuid

import psycopg
import pytest

from jobs.common.dashboard import admin
from jobs.common.research.models import ResearchError

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def publish(f):
    with f["publisher"]() as author:
        release = author.prepare(f["release"], "dashboard_retention_v1")
        with pytest.raises(ResearchError):
            author.review(release)
    with f["publisher"]("bob") as unapproved, pytest.raises(ResearchError):
        unapproved.review(release)
    with f["publisher"]("ops") as reviewer:
        review = reviewer.review(release)
        assert reviewer.get_release(release) == f["release"]
    return release, review


def activate(f, review, expected=0, request=None):
    """SQL authority setup; the Linux fixture uses the real isolated preflight."""
    request = request or uuid.uuid4().hex
    if os.environ.get("JARVIS_TEST_DASHBOARD_NATIVE") == "1":
        from jobs.common.dashboard.broker import DashboardBroker
        from jobs.common.dashboard.lifecycle import Lifecycle

        return Lifecycle(DashboardBroker(f["config"], f["dashboard_env"])).publish(
            f["app"].owner, f["app"].id, review, expected, request
        )["version"]
    candidate = f["controller"](
        "SELECT dashboard_candidate_start(%s,%s,%s,%s,%s,%s)",
        (f["app"].hub, f["app"].owner, f["app"].id, review, expected, request),
    )[0]
    if candidate["state"] == "checking" and candidate["created"]:
        f["controller"]("SELECT dashboard_candidate_attempt(%s,%s)", (request, "sql-fixture-only"))
        f["controller"](
            "SELECT dashboard_candidate_finish(%s,%s,TRUE)",
            (request, f["release"].readiness_metrics_sha256),
        )
    return f["controller"](
        "SELECT dashboard_activate(%s,%s,%s,%s,%s,%s)",
        (f["app"].hub, f["app"].owner, f["app"].id, review, expected, request),
    )[0]


def allowed(f, actor):
    return f["controller"](
        "SELECT dashboard_allowed(%s,%s,%s)",
        (f["app"].hub, f["workspace_users"][actor].username, f["app"].id),
    )[0]


def test_fallback_recognizes_viewer_without_live_grant_or_session(dashboard):
    from jobs.common.dashboard.store import Registry
    from jobs.common.workspaces.models import WorkspaceError

    f = dashboard
    account = f["accounts"]["alice"].username
    # The app is not published, the audience has no grant and no session exists.
    with Registry(f["config"], f["dashboard_env"]) as registry:
        assert registry.is_viewer_account(account)
        assert not registry.is_viewer_account(f["workspace_users"]["alice"].username)
        assert not registry.is_viewer_account("unknown_account")
        assert not registry.sessions()
        with pytest.raises(WorkspaceError):
            registry.account(account)
    f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username=%s", (account,))
    f["owner"].commit()
    with Registry(f["config"], f["dashboard_env"]) as registry:
        assert registry.is_viewer_account(account)
        registry.config = registry.config.model_copy(update={"hub": "another_hub"})
        assert not registry.is_viewer_account(account)


def test_native_exact_release_review_and_current_user_group_revocation(dashboard):
    f = dashboard
    release, review = publish(f)
    assert activate(f, review) == 1
    assert not allowed(f, "alice") and not allowed(f, "bob")
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
        with pytest.raises(ResearchError):
            author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["bob"].username)
    assert allowed(f, "alice") and allowed(f, "bob")
    admin.member(
        f["owner"], f["app"].hub, "demo_group", f["workspace_users"]["bob"].username, enabled=False
    )
    f["owner"].commit()
    assert not allowed(f, "bob") and allowed(f, "alice")
    admin.member(f["owner"], f["app"].hub, "demo_group", f["workspace_users"]["bob"].username)
    f["owner"].commit()
    assert allowed(f, "bob")
    with f["publisher"]("ops") as reviewer:
        reviewer.revoke_review(review)
    assert not allowed(f, "alice") and not allowed(f, "bob")


def test_activation_cas_idempotency_and_current_source_policy(dashboard):
    f = dashboard
    _, review = publish(f)
    request = uuid.uuid4().hex
    assert activate(f, review, request=request) == activate(f, review, request=request) == 1
    with pytest.raises(psycopg.Error):
        activate(f, review, expected=1, request=request)
    with pytest.raises(psycopg.Error):
        activate(f, review, expected=0)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    assert allowed(f, "alice") and allowed(f, "bob")
    account = f["accounts"]["bob"]
    f["owner"].execute(
        "DELETE FROM research_dataset_grant WHERE login=%s AND dataset='positions'",
        (account.analysis.governance.authority.user,),
    )
    f["owner"].commit()
    assert not allowed(f, "bob") and allowed(f, "alice")


def test_active_release_cannot_lose_retention_hold_or_mutate(dashboard):
    f = dashboard
    release, review = publish(f)
    activate(f, review)
    publication = f["controller"](
        "SELECT publication_id FROM dashboard_release WHERE id=%s", (release,)
    )[0]
    with f["publisher"]() as author:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            author.connection.execute("UPDATE dashboard_release SET sha256=repeat('a',64)")
        author.connection.rollback()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            author.connection.execute(
                "INSERT INTO dashboard_group VALUES('forged','rex006',1,TRUE)"
            )
        author.connection.rollback()
    with f["publisher"]("ops") as operator, pytest.raises(ResearchError):
        operator.hold(publication, "dashboard_active:" + f["app"].id, release=True)
    request = uuid.uuid4().hex
    values = (f["app"].hub, f["app"].owner, f["app"].id, 1, request)
    assert f["controller"]("SELECT dashboard_unpublish(%s,%s,%s,%s,%s)", values) == (2,)
    assert f["controller"]("SELECT dashboard_unpublish(%s,%s,%s,%s,%s)", values) == (2,)
    assert not allowed(f, "alice")


def test_authority_hash_drift_and_wrong_principal_fail_closed(dashboard):
    f = dashboard
    with f["publisher"]() as author:
        release = author.prepare(f["release"], "dashboard_retention_v1")
    f["owner"].execute(
        "UPDATE workspace_user SET enabled=FALSE WHERE username=%s",
        (f["accounts"]["alice"].username,),
    )
    f["owner"].commit()
    with f["publisher"]("ops") as reviewer, pytest.raises(ResearchError):
        reviewer.review(release)


def test_fresh_session_authority_binds_viewer_app_release_and_running_state(dashboard):
    from jobs.common.dashboard.store import Registry
    from jobs.common.workspaces.models import WorkspaceError

    f = dashboard
    release, review = publish(f)
    activate(f, review)
    username = f["workspace_users"]["alice"].username
    account = f["accounts"]["alice"].username
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", username)
    with Registry(f["config"], f["dashboard_env"]) as registry:
        assert registry.viewer_account(username, f["app"].id) == account
        record = registry.account(account)
        session = registry.claim(account)
        registry.bind_session(session["id"], account, record)
        with pytest.raises(WorkspaceError):
            registry.authorize_session(f["app"].id, session["id"])
        registry.update(session["id"], status="running")
        binding = registry.authorize_session(f["app"].id, session["id"])
        assert binding == record | {"account": account}
        with pytest.raises(WorkspaceError):
            registry.authorize_session("another_app", session["id"])
    f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username=%s", (username,))
    f["owner"].commit()
    with Registry(f["config"], f["dashboard_env"]) as registry, pytest.raises(WorkspaceError):
        registry.authorize_session(f["app"].id, session["id"])


@pytest.mark.parametrize("actor", ["alice", "bob"])
def test_app_query_identity_cannot_publish_or_mutate_native_records(dashboard, actor):
    from jobs.common.data_access.incremental import StateStore

    f = dashboard
    user = f["accounts"][actor]
    source = user.analysis.governance.authority
    state = StateStore(source, f["data_environments"][actor])
    try:
        db = state.connection
        assert db.execute(
            "SELECT has_function_privilege(session_user,"
            "'publication_put(text,text,bytea,text,text[])','EXECUTE'),"
            "has_table_privilege(session_user,'publication_record','INSERT,UPDATE,DELETE')"
        ).fetchone() == (False, False)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(
                "SELECT publication_put('scratch','unused',%s,'app',ARRAY[]::text[])", (b"{}",)
            )
        db.rollback()
    finally:
        state.close()


def test_runtime_cannot_exceed_reviewed_release_lease(dashboard):
    f = dashboard
    shorter = f["release"].model_copy(
        update={"limits": f["release"].limits.model_copy(update={"ttl_seconds": 10})}
    )
    with f["publisher"]() as author, pytest.raises(ResearchError):
        author.prepare(shorter, "dashboard_retention_v1")


def test_registered_ungranted_third_user_has_no_app_or_raw_source_access(dashboard):
    from jobs.common.dashboard.store import Registry
    from jobs.common.workspaces.models import WorkspaceError

    f = dashboard
    _, review = publish(f)
    activate(f, review)
    third = f["workspace_users"]["third"]
    assert f["controller"]("SELECT workspace_live(%s,%s)", (third.username, f["app"].hub)) == (
        True,
    )
    assert not allowed(f, "third")
    with Registry(f["config"], f["dashboard_env"]) as registry, pytest.raises(WorkspaceError):
        registry.viewer_account(third.username, f["app"].id)
    source = next(iter(third.analysis.data.sources.values()))
    assert f["source_admin"].execute(
        "SELECT has_table_privilege(%s,'derived_bars','SELECT')",
        (source.user,),
    ).fetchone() == (False,)
    f["source_admin"].commit()


def test_direct_grant_revoke_preserves_independent_group_viewer(dashboard):
    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
        assert allowed(f, "alice") and allowed(f, "bob")
        author.grant(
            f["app"].hub,
            f["app"].id,
            "user",
            f["workspace_users"]["alice"].username,
            enabled=False,
        )
    assert not allowed(f, "alice") and allowed(f, "bob")


@pytest.mark.parametrize("principal", ["viewer", "app_data", "reviewer", "author"])
def test_disabled_native_identity_denies_affected_live_session(dashboard, principal):
    from jobs.common.dashboard.store import Registry
    from jobs.common.workspaces.models import WorkspaceError

    f = dashboard
    _, review = publish(f)
    activate(f, review)
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    account = f["accounts"]["bob"].username
    with Registry(f["config"], f["dashboard_env"]) as registry:
        record = registry.account(account)
        session = registry.claim(account)
        registry.bind_session(session["id"], account, record)
        registry.update(session["id"], status="running")
        registry.authorize_session(f["app"].id, session["id"])
    if principal == "app_data":
        login = f["accounts"]["bob"].analysis.governance.authority.user
    else:
        login = f["roles"][{"viewer": "bob", "reviewer": "ops", "author": "alice"}[principal]]
    f["owner"].execute("UPDATE research_identity SET enabled=FALSE WHERE login=%s", (login,))
    f["owner"].commit()
    with Registry(f["config"], f["dashboard_env"]) as registry, pytest.raises(WorkspaceError):
        registry.authorize_session(f["app"].id, session["id"])
