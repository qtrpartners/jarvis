"""Real PostgreSQL authority, revocation, version integrity and least privilege."""

import hashlib
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from psycopg import sql

from jobs.common.projects import admin
from jobs.common.projects.models import ProjectConflict, ProjectError, ProjectUnavailable, Search
from jobs.common.projects.service import Service
from jobs.common.workspaces.store import Registry
from tests.test_workspaces.test_registry import body_for

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def member(f, enabled=True, expected=1):
    admin.grant(f["owner"], "rex006", "test_project", "bob", enabled, expected)
    f["owner"].commit()


def dataset(f):
    return next(
        r for r in f["service"].page("alice", "test_project").objects if r.kind == "dataset"
    )


def test_list_search_exact_open_and_private_project(project):
    f, service = project, project["service"]
    assert service.list("alice").items[0].version == 1
    assert service.list("bob").items == ()
    for identifier in ("test_project", "absent"):
        with pytest.raises(ProjectUnavailable, match="unavailable"):
            service.page("bob", identifier)
    reference = dataset(f)
    assert reference.id == "ohlcv_hourly" and reference.description == "Owned synthetic source"
    assert service.page("alice", "test_project", Search(q="OWNED SYNTHETIC")).objects == (
        reference,
    )
    assert service.page("alice", "test_project", Search(q="%_")).objects == ()
    opened = service.object("alice", "test_project", "dataset", reference.id, reference.version)
    assert opened.object == reference
    for identifier, version in [(reference.id, "0" * 64), ("absent", reference.version)]:
        with pytest.raises(ProjectUnavailable):
            service.object("alice", "test_project", "dataset", identifier, version)
    assert "password" not in opened.model_dump_json()
    bounded = service.page("alice", "test_project", Search(limit=1))
    assert len(bounded.objects) == 1 and bounded.truncated


def test_membership_revoke_and_native_dataset_revoke_are_independent(project):
    f, service = project, project["service"]
    member(f)
    assert service.list("bob").items[0].version == 2
    reference = dataset(f)
    f["owner"].execute("DELETE FROM research_dataset_grant WHERE login=%s", (f["roles"]["bob"],))
    f["owner"].commit()
    remaining = service.page("bob", "test_project").objects
    assert [r.kind for r in remaining] == ["workspace"] and remaining[0].id == "bob"
    with pytest.raises(ProjectUnavailable):
        service.object("bob", "test_project", "dataset", reference.id, reference.version)
    assert dataset(f) == reference
    member(f, False, 2)
    assert f["owner"].execute(
        "SELECT details FROM team_project_event WHERE version=3"
    ).fetchone() == ({"username": "bob", "enabled": False},)
    f["owner"].commit()
    assert service.list("bob").items == ()
    with pytest.raises(ProjectUnavailable):
        service.page("bob", "test_project")


@pytest.mark.parametrize(
    "change",
    ["mapping", "classification", "fields", "restricted", "purpose", "columns", "operation"],
)
def test_dataset_authority_drift_hides_title_and_exact_open(project, change):
    f, service = project, project["service"]
    reference = dataset(f)
    statements = {
        "mapping": "UPDATE research_dataset_policy SET mapping_hash=repeat('0',64)",
        "classification": "UPDATE research_dataset_policy SET classification='unknown'",
        "fields": "UPDATE research_dataset_policy SET fields='{}'",
        "restricted": "UPDATE research_dataset_policy SET classification='restricted'",
        "purpose": "UPDATE research_identity SET purpose='operations'",
        "columns": "UPDATE research_dataset_grant SET columns_json='[\"symbol\"]'",
        "operation": "UPDATE research_dataset_grant SET operations='[\"export\"]'",
    }
    f["owner"].execute(statements[change])
    f["owner"].commit()
    assert service.page("alice", "test_project", Search(q="synthetic")).objects == ()
    with pytest.raises(ProjectUnavailable):
        service.object("alice", "test_project", "dataset", reference.id, reference.version)


def test_checkpoint_own_retained_exact_version_and_purge(project, tmp_path):
    f, service = project, project["service"]
    member(f)
    with Registry(f["config"], f["controller_env"]) as registry:
        session = registry.claim("alice")
        body = body_for(f, tmp_path, "alice", session["id"])
        identifier = registry.checkpoint("alice", session["id"], body)
    references = service.page("alice", "test_project", Search(q=identifier)).objects
    assert len(references) == 1
    reference = references[0]
    assert reference.kind == "checkpoint" and reference.version == hashlib.sha256(body).hexdigest()
    assert "answer = 42" not in reference.model_dump_json()
    assert service.object("alice", "test_project", "checkpoint", identifier, reference.version)
    assert service.page("bob", "test_project", Search(q=identifier)).objects == ()
    with pytest.raises(ProjectUnavailable):
        service.object("bob", "test_project", "checkpoint", identifier, reference.version)
    f["owner"].execute(
        "UPDATE publication_record SET payload=NULL,purged_at=clock_timestamp() WHERE id="
        "(SELECT publication_id FROM workspace_checkpoint WHERE id=%s)",
        (identifier,),
    )
    f["owner"].commit()
    assert service.page("alice", "test_project", Search(q=identifier)).objects == ()
    with pytest.raises(ProjectUnavailable):
        service.object("alice", "test_project", "checkpoint", identifier, reference.version)


def test_approval_revision_change_invalidates_exact_reference(project):
    f = project
    previous = dataset(f)
    f["owner"].execute("UPDATE research_dataset_policy SET revision='owner_v2'")
    f["owner"].commit()
    assert dataset(f).version != previous.version
    with pytest.raises(ProjectUnavailable):
        f["service"].object("alice", "test_project", "dataset", previous.id, previous.version)


@pytest.mark.parametrize("change", ["user", "identity", "controller", "project", "issuer"])
def test_native_user_scope_and_project_revocation(project, change):
    f = project
    statements = {
        "user": "UPDATE workspace_user SET enabled=FALSE WHERE username='alice'",
        "identity": "UPDATE research_identity SET enabled=FALSE WHERE principal='alice'",
        "controller": "UPDATE workspace_controller SET enabled=FALSE",
        "project": "UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')",
        "issuer": "UPDATE workspace_user SET issuer='untrusted' WHERE username='alice'",
    }
    f["owner"].execute(statements[change])
    f["owner"].commit()
    try:
        assert f["service"].list("alice").items == ()
    except ProjectError as error:
        assert str(error) == "project registry unavailable"
    with pytest.raises(ProjectError):
        f["service"].page("alice", "test_project")


def test_runtime_cannot_write_or_use_unsafe_registry(project):
    f = project
    with Registry(f["config"], f["controller_env"]) as registry:
        for table in admin.TABLES:
            for statement in ("SELECT * FROM {}", "DELETE FROM {}"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    registry.db.execute(sql.SQL(statement).format(sql.Identifier(table)))
                registry.db.rollback()
        with pytest.raises(ProjectError, match="schema owner"):
            admin.grant(registry.db, "rex006", "test_project", "bob", True, 1)
    with (
        psycopg.connect(
            **(
                f["params"]
                | {
                    "dbname": f["database"],
                    "user": f["roles"]["alice"],
                    "password": "test-only-alice",
                }
            )
        ) as connection,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        connection.execute("SELECT team_project_read('rex006','alice','test_project')")
    f["owner"].execute(
        sql.SQL("GRANT UPDATE(body) ON team_project TO {}").format(
            sql.Identifier(f["controller_login"])
        )
    )
    f["owner"].commit()
    with pytest.raises(ProjectError, match="unavailable"):
        f["service"].page("alice", "test_project")


def test_stale_owner_changes_reject_and_audit_in_same_transaction(project):
    f = project

    def edit(title):
        with psycopg.connect(**f["params"], dbname=f["database"]) as db:
            try:
                admin.define(db, f["definition"].model_copy(update={"title": title}), 1)
                return "saved"
            except ProjectConflict:
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(edit, ["first", "second"])) == ["conflict", "saved"]
    assert f["service"].list("alice").items[0].version == 2
    assert f["owner"].execute(
        "SELECT version,operation FROM team_project_event ORDER BY version"
    ).fetchall() == [(1, "metadata_set"), (2, "metadata_set")]
    assert f["owner"].execute(
        "SELECT details->>'title' FROM team_project_event WHERE version=2"
    ).fetchone()[0] in {"first", "second"}
    f["owner"].commit()
    with pytest.raises(ProjectError, match="scope"):
        admin.define(f["owner"], f["definition"].model_copy(update={"environment": "prod"}), 2)
    f["owner"].rollback()


def test_missing_registry_fails_closed_without_changing_workspace_defaults(workspace):
    assert workspace["config"].project_hub is False
    with pytest.raises(ProjectError, match="unavailable"):
        Service(workspace["config"], workspace["controller_env"]).list("alice")


def test_real_http_handlers_use_native_project_authority(project):
    import asyncio

    pytest.importorskip("jupyterhub")
    from tests.test_projects.test_hub import http_journey

    f = project
    admin.define(
        f["owner"],
        f["definition"].model_copy(update={"title": "<script>synthetic</script>"}),
        1,
    )
    f["owner"].commit()
    asyncio.run(http_journey(f["service"]))


def test_hub_adds_project_routes_only_when_enabled(workspace, monkeypatch):
    from types import SimpleNamespace

    pytest.importorskip("dockerspawner")
    from traitlets.config import Config

    from jobs.common.projects import hub as projects
    from jobs.common.workspaces import hub

    monkeypatch.setattr(hub, "BROKER", None)
    monkeypatch.setattr(projects, "PROJECTS", None)
    monkeypatch.setattr(
        hub,
        "Broker",
        lambda *_: SimpleNamespace(
            networks=SimpleNamespace(hub_address=lambda: "127.0.0.1"),
        ),
    )
    c = Config()
    hub.configure(c, workspace["config"], workspace["controller_env"])
    assert not any("projects" in route for route, _ in c.JupyterHub.extra_handlers)
    hub.configure(
        c, workspace["config"].model_copy(update={"project_hub": True}), workspace["controller_env"]
    )
    assert sum("projects" in route for route, _ in c.JupyterHub.extra_handlers) == 14
