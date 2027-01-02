"""Actual approved dashboard releases, current native audiences and disclosure."""

import pytest

from jobs.common.dashboard import admin
from jobs.common.projects import admin as project_admin
from jobs.common.projects.dashboards import Dashboards, viewer_path
from jobs.common.projects.models import Definition, ProjectError, ProjectUnavailable, Search
from jobs.common.projects.service import Service
from tests.test_dashboard.conftest import dashboard as dashboard
from tests.test_dashboard.test_registry import activate, publish

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


@pytest.fixture
def project_dashboard(dashboard):
    f = dashboard
    project_admin.install(f["owner"])
    project_admin.grant_controller(f["owner"], f["controller_login"])
    project_admin.define(
        f["owner"],
        Definition(
            id="test_project",
            hub=f["config"].hub,
            environment="dev",
            title="Synthetic project",
            team="research",
            owner="alice",
        ),
        0,
    )
    project_admin.grant(f["owner"], f["config"].hub, "test_project", "bob", True, 1)
    project_admin.grant(
        f["owner"],
        f["config"].hub,
        "test_project",
        f["workspace_users"]["third"].username,
        True,
        2,
    )
    f["owner"].commit()
    release, review = publish(f)
    activate(f, review)
    with f["publisher"]() as owner:
        owner.grant(f["config"].hub, f["app"].id, "user", "alice")
        owner.grant(f["config"].hub, f["app"].id, "group", "demo_group")
    config = f["config"].model_copy(update={"dashboards": True, "project_hub": True})
    return f | {
        "release_id": release,
        "review_id": review,
        "config": config,
        "service": Service(config, f["dashboard_env"]),
    }


def refs(f, actor="alice"):
    return tuple(
        r
        for r in f["service"]
        .page(actor, "test_project", Search(q="demo", kind="dashboard"))
        .objects
        if r.kind == "dashboard"
    )


def test_native_user_and_group_discovery_exact_metadata_and_handoff(project_dashboard):
    f = project_dashboard
    assert len(refs(f)) == len(refs(f, "bob")) == 1
    assert refs(f, f["workspace_users"]["third"].username) == ()
    reference = refs(f)[0]
    assert reference.id == f["release_id"] and reference.state == "active"
    value = f["service"].object(
        "alice", "test_project", "dashboard", reference.id, reference.version
    )
    assert value.dashboard.release == reference.id and value.dashboard.generation == 1
    assert value.dashboard.viewer_state == "stopped"
    assert value.dashboard.data_disclosure == f["release"].data_disclosure
    opened = f["service"].dashboard_open("alice", "test_project", reference.id, reference.version)
    assert opened.url == viewer_path(value.dashboard)
    assert "release=" + reference.id in opened.url and "generation=1" in opened.url
    assert "sha256=" + value.dashboard.release_sha256 in opened.url
    assert all(
        word not in value.model_dump_json()
        for word in (
            "data_bindings",
            "secret_refs",
            "source_profile",
            "dashboard_env",
            "session_id",
        )
    )


@pytest.mark.parametrize("change", ["group", "review", "data", "binding", "unpublish", "recovery"])
def test_revocation_and_changed_data_disclosure_hide_search_and_deny_open(
    project_dashboard, change
):
    f = project_dashboard
    actor = "bob" if change == "group" else "alice"
    reference = refs(f, actor)[0]
    if change == "group":
        admin.member(f["owner"], f["config"].hub, "demo_group", "bob", enabled=False)
    elif change == "review":
        f["owner"].execute("UPDATE dashboard_review SET revoked_at=clock_timestamp()")
    elif change == "data":
        f["owner"].execute(
            "UPDATE publication_dataset SET allow_report=FALSE WHERE login=%s",
            (f["accounts"][actor].analysis.governance.authority.user,),
        )
    elif change == "binding":
        f["owner"].execute(
            "UPDATE dashboard_release SET authorization_envelope="
            "jsonb_set(authorization_envelope,'{data_bindings}','{}')"
        )
    else:
        f["owner"].execute(
            "UPDATE dashboard_app SET state=%s",
            ("unpublished" if change == "unpublish" else "recovery_blocked",),
        )
    f["owner"].commit()
    assert refs(f, actor) == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].dashboard_open(actor, "test_project", reference.id, reference.version)


def test_same_release_new_deployment_generation_never_reuses_old_reference(project_dashboard):
    f = project_dashboard
    old = refs(f)[0]
    f["owner"].execute("UPDATE dashboard_app SET version=version+1")
    f["owner"].commit()
    current = refs(f)[0]
    assert current.id == old.id and current.version != old.version
    with pytest.raises(ProjectUnavailable):
        f["service"].dashboard_open("alice", "test_project", old.id, old.version)
    assert (
        "generation=2"
        in f["service"]
        .dashboard_open(
            "alice",
            "test_project",
            current.id,
            current.version,
        )
        .url
    )


def test_native_revoke_during_release_verification_denies_handoff(project_dashboard, monkeypatch):
    f = project_dashboard
    reference = refs(f)[0]
    original = Dashboards.verify

    def revoke(self, snapshot):
        original(self, snapshot)
        f["owner"].execute("DELETE FROM dashboard_grant")
        f["owner"].commit()

    monkeypatch.setattr(Dashboards, "verify", revoke)
    with pytest.raises(ProjectUnavailable):
        f["service"].dashboard_open("alice", "test_project", reference.id, reference.version)


def test_project_revoke_disabled_feature_and_missing_authority_fail_closed(project_dashboard):
    f = project_dashboard
    reference = refs(f)[0]
    disabled = Service(f["config"].model_copy(update={"dashboards": False}), f["dashboard_env"])
    assert not any(r.kind == "dashboard" for r in disabled.page("alice", "test_project").objects)
    with pytest.raises(ProjectUnavailable):
        disabled.dashboard_open("alice", "test_project", reference.id, reference.version)
    f["owner"].execute("UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')")
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        f["service"].dashboard_open("alice", "test_project", reference.id, reference.version)


def test_enabled_dashboard_without_native_authority_returns_safe_unavailability(project):
    f = project
    service = Service(f["config"].model_copy(update={"dashboards": True}), f["controller_env"])
    with pytest.raises(ProjectError, match="unavailable"):
        service.page("alice", "test_project")
