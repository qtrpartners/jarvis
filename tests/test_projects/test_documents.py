"""Native shared source snapshots and retained research commit references."""

import hashlib

import pytest

from jobs.common.collaboration.store import CollaborationRegistry
from jobs.common.projects.models import ProjectError, ProjectUnavailable, Search
from jobs.common.projects.service import Service
from tests.test_collaboration.conftest import collaboration as collaboration
from tests.test_projects.test_publications import published as published
from tests.test_projects.test_registry import member

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


@pytest.fixture
def project_document(project, collaboration):
    f = project | collaboration
    member(f)
    with CollaborationRegistry(f["config"], f["controller_env"]) as native:
        native.grant("alice", f["document"].id, "bob", "view")
    return f | {"service": Service(f["config"], f["controller_env"])}


def document_refs(f, actor="alice"):
    return f["service"].page(actor, "test_project", Search(kind="document")).objects


def test_native_view_only_snapshot_source_does_not_start_an_editor(project_document):
    f = project_document
    reference = document_refs(f, "bob")[0]
    assert document_refs(f)[0] == reference
    value = f["service"].object("bob", "test_project", "document", reference.id, reference.version)
    assert value.document.document == f["document"].id
    assert value.document.mode == "view" and value.document.epoch == 1
    source = f["service"].document_source("bob", "test_project", reference.id, reference.version)
    assert source.body == f["source"] and source.sha256 == hashlib.sha256(source.body).hexdigest()
    assert source.media_type.startswith("text/plain")
    assert f["owner"].execute("SELECT count(*) FROM collaboration_session").fetchone()[0] == 0
    assert all(
        key not in value.model_dump_json()
        for key in ("secret_refs", "analysis", "source_profile", "session_id")
    )


@pytest.mark.parametrize("change", ["grant", "owner", "project", "disabled", "restore"])
def test_native_or_project_revocation_hides_document_and_denies_copied_link(
    project_document, change
):
    f = project_document
    reference = document_refs(f, "bob")[0]
    if change == "grant":
        f["owner"].execute("DELETE FROM collaboration_grant")
    elif change == "owner":
        f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username='alice'")
    elif change == "project":
        f["owner"].execute("UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')")
    else:
        f["owner"].execute(
            "UPDATE collaboration_document SET state=%s",
            ("restoring" if change == "restore" else "disabled",),
        )
    f["owner"].commit()
    if change != "project":
        assert document_refs(f, "bob") == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].document_source("bob", "test_project", reference.id, reference.version)


def test_restore_epoch_invalidates_old_context_and_old_snapshot_never_selects_newer(
    project_document,
):
    f = project_document
    old = document_refs(f)[0]
    with CollaborationRegistry(f["config"], f["controller_env"]) as native:
        new = native.snapshot("alice", f["document"], None, f["source"])
        assert new != old.id
    assert document_refs(f)[0].id == new
    assert (
        f["service"].document_source("alice", "test_project", old.id, old.version).body
        == f["source"]
    )
    f["owner"].execute("UPDATE collaboration_document SET epoch=epoch+1")
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        f["service"].document_source("alice", "test_project", old.id, old.version)
    current = document_refs(f)[0]
    assert (
        f["service"]
        .object("alice", "test_project", "document", current.id, current.version)
        .document.epoch
        == 2
    )


@pytest.mark.parametrize("change", ["purged", "corrupt"])
def test_missing_or_corrupt_snapshot_has_no_replacement(project_document, change):
    f = project_document
    reference = document_refs(f)[0]
    f["owner"].execute(
        "UPDATE publication_record SET "
        + (
            "payload=NULL,purged_at=clock_timestamp()"
            if change == "purged"
            else "payload='corrupt'::bytea,sha256=encode(sha256('corrupt'::bytea),'hex')"
        )
        + " WHERE id="
        "(SELECT publication_id FROM collaboration_snapshot WHERE id=%s)",
        (reference.id,),
    )
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        f["service"].document_source("alice", "test_project", reference.id, reference.version)


def test_disabled_adapter_and_missing_native_authority(project_document):
    f = project_document
    reference = document_refs(f)[0]
    disabled = Service(f["config"].model_copy(update={"collaboration": False}), f["controller_env"])
    assert disabled.page("alice", "test_project", Search(kind="document")).objects == ()
    with pytest.raises(ProjectUnavailable):
        disabled.document_source("alice", "test_project", reference.id, reference.version)
    # Same database, so exercise the authority failure by removing controller reads.
    f["owner"].execute("ALTER TABLE collaboration_document DISABLE ROW LEVEL SECURITY")
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].page("alice", "test_project", Search(kind="document"))


@pytest.mark.parametrize("scope", ["document", "project"])
def test_revoke_after_source_verification_prevents_delivery(project_document, monkeypatch, scope):
    from jobs.common.projects.documents import Documents

    f = project_document
    reference = document_refs(f, "bob")[0]
    original = Documents.verified

    def verified(self, selected):
        result = original(self, selected)
        f["owner"].execute(
            "DELETE FROM collaboration_grant"
            if scope == "document"
            else "UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')"
        )
        f["owner"].commit()
        return result

    monkeypatch.setattr(Documents, "verified", verified)
    with pytest.raises(ProjectUnavailable):
        f["service"].document_source("bob", "test_project", reference.id, reference.version)


def test_exact_source_commit_native_report_rights_and_related_references(published):
    f = published
    member(f)
    search = Search(kind="repository", q=f["manifest"].code.code_commit)
    reference = f["service"].page("alice", "test_project", search).objects[0]
    assert f["service"].page("bob", "test_project", search).objects == ()
    value = f["service"].object(
        "alice", "test_project", "repository", reference.id, reference.version
    )
    assert value.repository.commit == f["manifest"].code.code_commit
    assert value.repository.code_tree_hash == f["manifest"].code.code_tree_hash
    assert value.repository.repository == "qtrpartners/jarvis"
    assert {(r.kind, r.id) for r in value.related} == {
        ("run", f["run_id"]),
        ("report", f["report_id"]),
    }
    assert "source_files" not in value.model_dump_json()
    f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
    f["owner"].commit()
    assert f["service"].page("alice", "test_project", search).objects == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].object("alice", "test_project", "repository", reference.id, reference.version)


def test_retained_commit_metadata_must_match_verified_source_closure(published):
    f = published
    reference = f["service"].page("alice", "test_project", Search(kind="repository")).objects[0]
    f["owner"].execute(
        "UPDATE publication_record SET metadata=jsonb_set(metadata,'{manifest,code,code_commit}',"
        "'\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\"') WHERE id=%s",
        (reference.id,),
    )
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].object("alice", "test_project", "repository", reference.id, reference.version)
