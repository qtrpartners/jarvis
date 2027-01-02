"""Own workspace metadata, logical versions, checkpoints and native permission checks."""

import pytest
from psycopg.types.json import Jsonb

from jobs.common.projects import service as project_service
from jobs.common.projects.models import (
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
    Search,
)
from jobs.common.projects.workspaces import version
from jobs.common.resources import resource_class
from jobs.common.workspaces import admin as workspace_admin
from jobs.common.workspaces.store import Registry
from tests.test_projects.test_registry import member
from tests.test_workspaces.test_registry import body_for

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def reference(f, actor="alice"):
    return next(
        r
        for r in f["service"].page(actor, "test_project", Search(q="workspace")).objects
        if r.kind == "workspace"
    )


def inspect(f, actor="alice"):
    current = reference(f, actor)
    return f["service"].object(actor, "test_project", "workspace", actor, current.version)


def claim(f, actor="alice"):
    with Registry(f["config"], f["controller_env"]) as registry:
        return registry.claim(actor)


def checkpoint(f, tmp_path, session):
    with Registry(f["config"], f["controller_env"]) as registry:
        body = body_for(f, tmp_path, "alice", session["id"])
        return registry.checkpoint("alice", session["id"], body)


def test_never_started_workspace_is_discoverable_and_read_only(project):
    f = project
    current = inspect(f)
    assert current.object.id == "alice" and current.object.state == "stopped"
    assert current.workspace.session is None and current.workspace.checkpoint_state == "none"
    assert current.workspace.profile == "core" and current.workspace.resource == "small"
    opened = f["service"].workspace_open("alice", "test_project", "alice", current.object.version)
    assert opened.url == "/hub/user/alice/lab" and opened.workspace.can_open
    assert f["owner"].execute("SELECT count(*) FROM workspace_session").fetchone()[0] == 0
    assert f["owner"].execute("SELECT count(*) FROM workspace_event").fetchone()[0] == 0
    f["owner"].commit()
    assert all(
        word not in current.model_dump_json()
        for word in (
            "container_id",
            "attempt_id",
            "secret_refs",
            "credential",
            "password",
            "source_logins",
        )
    )


@pytest.mark.parametrize(
    "status,state",
    [
        ("starting", "starting"),
        ("running", "running"),
        ("stopping", "stopping"),
        ("stopped", "stopped"),
        ("failed", "stopped"),
        ("ttl", "stopped"),
        ("idle", "stopped"),
    ],
)
def test_native_session_state_refreshes_without_changing_approved_reference(project, status, state):
    f = project
    before = reference(f)
    session = claim(f)
    f["owner"].execute(
        "UPDATE workspace_session SET status=%s WHERE id=%s", (status, session["id"])
    )
    f["owner"].commit()
    current = f["service"].object("alice", "test_project", "workspace", "alice", before.version)
    assert current.object.version == before.version and current.object.state == state
    assert (
        current.workspace.session.id == session["id"] and current.workspace.session.status == status
    )
    assert (
        f["service"].workspace_open("alice", "test_project", "alice", before.version).url
        == "/hub/user/alice/lab"
    )


def test_latest_checkpoint_is_current_retained_and_never_substituted(project, tmp_path):
    f = project
    current = reference(f)
    session = claim(f)
    first = checkpoint(f, tmp_path, session)
    first_reference = inspect(f).workspace.latest_checkpoint
    assert first_reference.id == first
    second = checkpoint(f, tmp_path, session)
    latest = inspect(f)
    assert latest.object.version == current.version
    assert latest.workspace.checkpoint_state == "retained"
    assert latest.workspace.latest_checkpoint.id == second and latest.related[0].id == second
    f["owner"].execute(
        "UPDATE publication_record SET payload=NULL,purged_at=clock_timestamp() WHERE id="
        "(SELECT publication_id FROM workspace_checkpoint WHERE id=%s)",
        (second,),
    )
    f["owner"].commit()
    unavailable = inspect(f)
    assert unavailable.workspace.latest_checkpoint is None
    assert unavailable.workspace.checkpoint_state == "unavailable" and unavailable.related == ()
    assert f["service"].object(
        "alice", "test_project", "checkpoint", first, first_reference.version
    )


def test_project_membership_operator_or_file_share_never_opens_a_peer_workspace(project):
    f = project
    alice = reference(f)
    member(f)
    f["owner"].execute("INSERT INTO workspace_share_grant VALUES ('team_notes','bob','read')")
    f["owner"].commit()
    bob = reference(f, "bob")
    assert bob.id == "bob" and alice.id == "alice"
    # Alice is already a native operator. Neither actor may inspect/open a peer.
    for actor, peer in (("alice", bob), ("bob", alice)):
        with pytest.raises(ProjectUnavailable):
            f["service"].object(actor, "test_project", "workspace", peer.id, peer.version)
        with pytest.raises(ProjectUnavailable):
            f["service"].workspace_open(actor, "test_project", peer.id, peer.version)


@pytest.mark.parametrize("change", ["workspace", "identity", "controller", "project", "issuer"])
def test_revocation_after_discovery_denies_metadata_and_handoff(project, change):
    f = project
    current = reference(f)
    statements = {
        "workspace": "UPDATE workspace_user SET enabled=FALSE WHERE username='alice'",
        "identity": "UPDATE research_identity SET enabled=FALSE WHERE principal='alice'",
        "controller": "UPDATE workspace_controller SET enabled=FALSE",
        "project": "UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')",
        "issuer": "UPDATE workspace_user SET issuer='untrusted' WHERE username='alice'",
    }
    f["owner"].execute(statements[change])
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].object("alice", "test_project", "workspace", "alice", current.version)
    with pytest.raises(ProjectError):
        f["service"].workspace_open("alice", "test_project", "alice", current.version)


def test_member_revocation_during_projection_cannot_return_a_handoff(project, monkeypatch):
    f = project
    member(f)
    current = reference(f, "bob")
    original = project_service.read_workspace

    def revoked(*args):
        result = original(*args)
        f["owner"].execute("UPDATE team_project_grant SET enabled=FALSE WHERE username='bob'")
        f["owner"].commit()
        return result

    monkeypatch.setattr(project_service, "read_workspace", revoked)
    with pytest.raises(ProjectUnavailable):
        f["service"].workspace_open("bob", "test_project", "bob", current.version)


@pytest.mark.parametrize("active", [False, True])
def test_policy_drift_invalidates_old_link_and_blocks_old_active_session(project, active):
    f = project
    previous = reference(f)
    session = claim(f) if active else None
    if session:
        f["owner"].execute(
            "UPDATE workspace_session SET status='running' WHERE id=%s", (session["id"],)
        )
    shape = resource_class("medium")
    updated = f["workspace_policy"].model_copy(
        update={
            "id": "workspace_v2",
            "resource": "medium",
            "max_cpu": max(f["workspace_policy"].max_cpu, shape["cpu"]),
            "max_memory_gib": max(f["workspace_policy"].max_memory_gib, shape["memory_gib"]),
        }
    )
    workspace_admin.policy(f["owner"], updated)
    user = f["workspace_users"]["alice"].model_copy(update={"policy_id": updated.id})
    f["owner"].execute(
        "UPDATE workspace_user SET policy_id=%s,binding=%s,binding_exact=%s WHERE username='alice'",
        (updated.id, Jsonb(user.model_dump(mode="json")), user.model_dump_json()),
    )
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        f["service"].workspace_open("alice", "test_project", "alice", previous.version)
    current = inspect(f)
    assert current.workspace.policy_id == updated.id and current.object.version != previous.version
    assert current.workspace.resource == "medium"
    if session:
        assert current.object.state == "unavailable" and not current.workspace.can_open
        with pytest.raises(ProjectConflict):
            f["service"].workspace_open("alice", "test_project", "alice", current.object.version)
        f["owner"].execute(
            "UPDATE workspace_session SET status='stopped' WHERE id=%s", (session["id"],)
        )
        f["owner"].commit()
        assert f["service"].workspace_open("alice", "test_project", "alice", current.object.version)


def test_expired_active_session_is_unavailable_without_lifecycle_mutation(project):
    f = project
    session = claim(f)
    f["owner"].execute(
        "UPDATE workspace_session SET status='running',"
        "created_at=clock_timestamp()-interval '2 minutes',"
        "deadline=clock_timestamp()-interval '1 minute' WHERE id=%s",
        (session["id"],),
    )
    f["owner"].commit()
    current = inspect(f)
    assert current.object.state == "unavailable" and not current.workspace.can_open
    with pytest.raises(ProjectConflict):
        f["service"].workspace_open("alice", "test_project", "alice", current.object.version)
    assert (
        f["owner"]
        .execute("SELECT status FROM workspace_session WHERE id=%s", (session["id"],))
        .fetchone()[0]
        == "running"
    )
    f["owner"].commit()


def test_workspace_exact_open_is_independent_of_publication_credentials(project):
    f = project
    current = reference(f)
    f["service"].env["RP_WORKSPACE_TEST_SECRETS"] = "{}"
    assert f["service"].workspace_open("alice", "test_project", "alice", current.version)
    with pytest.raises(ProjectError):
        f["service"].page("alice", "test_project")


def test_production_inspection_never_hands_off_to_an_editor(project, monkeypatch):
    f = project
    view = inspect(f)
    monkeypatch.setattr(f["service"], "object", lambda *_: view)
    f["service"].config = f["config"].model_copy(update={"environment": "prod"})
    with pytest.raises(ProjectForbidden):
        f["service"].workspace_open("alice", "test_project", "alice", view.object.version)


def test_workspace_version_covers_identity_and_large_memory_policy(project):
    f = project
    user, policy = f["workspace_users"]["alice"], f["workspace_policy"]
    before = version(user, policy)
    assert before == reference(f).version
    assert before != version(user.model_copy(update={"subject": "different"}), policy)
    assert before != version(user, policy.model_copy(update={"resource": "large-memory"}))
    # A valid profile/resource name with a hyphen must remain representable.
    snapshot = inspect(f).workspace.model_copy(update={"resource": "large-memory"})
    assert snapshot.model_validate_json(snapshot.model_dump_json()).resource == "large-memory"
