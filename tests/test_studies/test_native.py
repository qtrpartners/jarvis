import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from jobs.common.projects import admin as project_admin
from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectUnavailable,
    Search,
)
from jobs.common.studies import admin
from jobs.common.studies.models import Access, Body, FieldSpec, Save, Template, TemplateChange
from jobs.common.studies.store import Registry

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def save(f, content=None, *, identifier=None, actor="alice", prior=None):
    identifier = identifier or uuid.uuid4().hex
    request = Save(
        operation=uuid.uuid4().hex,
        expected_revision=prior.revision if prior else 0,
        expected_etag=prior.etag if prior else None,
        policy=f["study_policy"].id,
        template=f["pin"],
        content=content or Body(title="Synthetic research note"),
    )
    result = f["service"].save(actor, "test_project", identifier, request)
    return identifier, request, result


def test_native_create_read_revision_history_and_optional_fields(studies):
    f = studies
    identifier, request, receipt = save(f)
    record = f["service"].read("alice", "test_project", identifier)
    assert receipt.revision == 1 and record.revision.content == request.content
    assert record.head.owner == "alice" and record.head.visibility == "private"
    assert record.head.can_edit and record.head.can_share
    body = Body(title="Synthetic revised note", hypothesis="Optional synthetic hypothesis")
    _, _, second = save(f, body, identifier=identifier, prior=record.head)
    assert second.revision == 2 and second.sha256 != receipt.sha256
    old = f["service"].read("alice", "test_project", identifier, 1, receipt.sha256)
    assert old.revision.content.title == request.content.title and old.head.revision == 2
    history = f["service"].history("alice", "test_project", identifier)
    assert [r.revision for r in history.revisions] == [2, 1]
    assert f["service"].options("alice", "test_project").templates[0].pin == request.template


def access(f, identifier, *, actor="alice", username=None, mode=None, visibility=None, prior=None):
    head = prior or f["service"].sharing(actor, "test_project", identifier).head
    change = Access(
        operation=uuid.uuid4().hex,
        expected_revision=head.revision,
        expected_etag=head.etag,
        action="visibility" if visibility is not None else "grant",
        username=username,
        mode=mode,
        visibility=visibility,
    )
    return change, f["service"].access(actor, "test_project", identifier, change)


def test_private_default_explicit_view_edit_and_current_revoke(studies):
    f = studies
    identifier, _, _ = save(f)
    assert f["service"].list("bob", "test_project").records == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier)
    access(f, identifier, username="bob", mode="view")
    bob = f["service"].read("bob", "test_project", identifier)
    assert not bob.head.can_edit and not bob.head.can_share
    with pytest.raises(ProjectUnavailable):
        save(f, identifier=identifier, actor="bob", prior=bob.head)
    with pytest.raises(ProjectUnavailable):
        f["service"].sharing("bob", "test_project", identifier)
    access(f, identifier, username="bob", mode="edit")
    bob = f["service"].read("bob", "test_project", identifier)
    _, _, result = save(
        f, Body(title="Joint revision"), identifier=identifier, actor="bob", prior=bob.head
    )
    assert result.revision == 2
    access(f, identifier, username="bob", mode="revoke")
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier, 2, result.sha256)


def test_project_visibility_is_explicit_read_only_and_can_be_withdrawn(studies):
    f = studies
    identifier, _, _ = save(f)
    access(f, identifier, visibility="project")
    viewed = f["service"].read("bob", "test_project", identifier)
    assert not viewed.head.can_edit and viewed.revision is not None
    access(f, identifier, visibility="private")
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier)


@pytest.mark.parametrize("scope", ["project", "identity", "policy"])
def test_current_native_project_identity_and_policy_deny_read_and_write(studies, scope):
    f = studies
    identifier, request, _ = save(f)
    access(f, identifier, username="bob", mode="edit")
    bob = f["service"].read("bob", "test_project", identifier)
    if scope == "project":
        version = f["owner"].execute("SELECT version FROM team_project").fetchone()[0]
        project_admin.grant(f["owner"], f["config"].hub, "test_project", "bob", False, version)
    elif scope == "identity":
        f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username='bob'")
    else:
        admin.enable(f["owner"], f["config"].hub, "test_project", "policy", request.policy, False)
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].read("bob", "test_project", identifier)
    with pytest.raises(ProjectError):
        save(f, identifier=identifier, actor="bob", prior=bob.head)


def test_two_editors_conflict_without_losing_the_original(studies):
    f = studies
    identifier, _, first = save(f)
    head = f["service"].read("alice", "test_project", identifier).head

    def edit(title):
        try:
            return save(f, Body(title=title), identifier=identifier, prior=head)[2]
        except ProjectConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        values = list(pool.map(edit, ("Concurrent one", "Concurrent two")))
    assert sum(v is not None for v in values) == 1
    assert (
        f["service"].read("alice", "test_project", identifier, 1, first.sha256).selected.revision
        == 1
    )
    assert len(f["service"].history("alice", "test_project", identifier).revisions) == 2


def test_identical_concurrent_retry_is_idempotent_but_changed_request_conflicts(studies):
    f = studies
    identifier = uuid.uuid4().hex
    request = Save(
        operation=uuid.uuid4().hex,
        expected_revision=0,
        policy=f["study_policy"].id,
        template=f["pin"],
        content=Body(title="Idempotent synthetic record"),
    )

    def submit(_):
        return f["service"].save("alice", "test_project", identifier, request)

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(submit, range(2)))
    assert sorted(r.replayed for r in replies) == [False, True]
    assert len({r.sha256 for r in replies}) == 1
    changed = request.model_copy(update={"content": Body(title="Different retry")})
    with pytest.raises(ProjectConflict):
        f["service"].save("alice", "test_project", identifier, changed)
    assert f["owner"].execute("SELECT count(*) FROM study_operation").fetchone()[0] == 1


def test_sharing_changes_invalidate_old_edit_tokens_and_retry_does_not_regrant(studies):
    f = studies
    identifier, _, _ = save(f)
    before = f["service"].read("alice", "test_project", identifier).head
    change, result = access(f, identifier, username="bob", mode="edit")
    assert f["service"].access("alice", "test_project", identifier, change).replayed
    with pytest.raises(ProjectConflict):
        save(f, identifier=identifier, prior=before)
    access(f, identifier, username="bob", mode="revoke")
    assert f["service"].access("alice", "test_project", identifier, change).replayed
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier)
    assert result.revision == 1


def test_epoch_rotation_invalidates_edits_but_preserves_exact_revision(studies):
    f = studies
    identifier, _, first = save(f)
    old = f["service"].read("alice", "test_project", identifier)
    admin.rotate_epoch(f["owner"], f["config"].hub, "test_project", f["epoch"])
    f["owner"].commit()
    current = f["service"].read("alice", "test_project", identifier, 1, first.sha256)
    assert current.head.etag != old.head.etag and current.selected.sha256 == old.selected.sha256
    with pytest.raises(ProjectConflict):
        save(f, identifier=identifier, prior=old.head)


def test_owner_template_evolution_preserves_pinned_history_and_conflicts(studies):
    f = studies
    identifier, _, _ = save(f)
    definition = Template(
        id="research",
        title="Configured note",
        fields=(FieldSpec(key="method", label="Method", required=True),),
        statuses=("open", "closed"),
    )
    change = TemplateChange(operation=uuid.uuid4().hex, expected_revision=1, definition=definition)
    with pytest.raises(ProjectUnavailable):
        f["service"].publish_template("bob", "test_project", "research", change)
    result = f["service"].publish_template("alice", "test_project", "research", change)
    assert result.pin.revision == 2
    assert f["service"].publish_template("alice", "test_project", "research", change).replayed
    assert f["service"].read("alice", "test_project", identifier).revision.template.revision == 1
    request = Save(
        operation=uuid.uuid4().hex,
        expected_revision=0,
        policy=f["study_policy"].id,
        template=result.pin,
        content=Body(title="Configured research record"),
    )
    with pytest.raises(ValueError):
        f["service"].save("alice", "test_project", uuid.uuid4().hex, request)
    request = request.model_copy(
        update={"content": Body(title="Configured research record", custom={"method": "synthetic"})}
    )
    assert f["service"].save("alice", "test_project", uuid.uuid4().hex, request).revision == 1
    with pytest.raises(ProjectConflict):
        f["service"].publish_template(
            "alice",
            "test_project",
            "research",
            change.model_copy(update={"operation": uuid.uuid4().hex}),
        )


def test_configured_transitions_are_checked_natively_and_text_fields_remain_optional(studies):
    f = studies
    identifier, _, first = save(f, Body(title="Optional workflow", status="draft"))
    head = f["service"].read("alice", "test_project", identifier).head
    for status in ("complete", None):
        with pytest.raises(ValueError):
            save(
                f,
                Body(title="Invalid transition", status=status),
                identifier=identifier,
                prior=head,
            )
    _, _, second = save(
        f, Body(title="Optional workflow", status="review"), identifier=identifier, prior=head
    )
    assert second.revision == first.revision + 1


@pytest.mark.parametrize("limit", ["records", "revisions", "bytes"])
def test_owner_approved_storage_bounds_are_atomic(studies, limit):
    f = studies
    updates = {"id": "limited_" + limit}
    updates.update(
        {"max_records": 1}
        if limit == "records"
        else {"max_revisions": 1}
        if limit == "revisions"
        else {"max_retained_bytes": 128000}
    )
    policy = f["study_policy"].model_copy(update=updates)
    admin.define_policy(f["owner"], policy)
    f["owner"].commit()
    f = f | {"study_policy": policy}
    large = Body(
        title="Bounded record",
        **{k: "x" * 12000 for k in ("question", "hypothesis", "protocol", "findings", "decisions")},
    )
    identifier, _, _ = save(f, large if limit == "bytes" else None)
    head = f["service"].read("alice", "test_project", identifier).head
    if limit == "bytes":
        _, _, _ = save(f, large, identifier=identifier, prior=head)
        head = f["service"].read("alice", "test_project", identifier).head
    with pytest.raises(ProjectCapacity):
        save(
            f,
            large if limit == "bytes" else None,
            identifier=None if limit == "records" else identifier,
            prior=None if limit == "records" else head,
        )
    assert f["owner"].execute("SELECT count(*) FROM study_record").fetchone()[0] == 1


@pytest.mark.parametrize("change", ["expired", "purged"])
def test_retained_tombstones_do_not_substitute_body_and_identical_retry_cannot_restore(
    studies, change
):
    f = studies
    identifier, request, receipt = save(f)
    statement = (
        "expires_at=clock_timestamp()-interval '1 second'"
        if change == "expired"
        else "payload=NULL,purged_at=clock_timestamp()"
    )
    f["owner"].execute("UPDATE publication_record SET " + statement + " WHERE kind='study'")
    f["owner"].commit()
    current = f["service"].read("alice", "test_project", identifier)
    assert current.revision is None and current.availability == "unavailable"
    assert current.selected.sha256 == receipt.sha256
    with pytest.raises(ProjectUnavailable):
        f["service"].save("alice", "test_project", identifier, request)
    assert f["service"].list("alice", "test_project", Search(q="Synthetic")).records == ()


def test_native_controller_has_no_table_mutation_and_individual_cannot_read_private_payload(
    studies,
):
    from jobs.common.analysis import AnalysisDenied
    from tests.test_publication.test_native import store

    f = studies
    _, _, _ = save(f)
    with Registry(f["config"], f["controller_env"]) as native:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            native.db.execute("UPDATE study_record SET visibility='project'")
        native.db.rollback()
    publication = f["owner"].execute("SELECT publication_id FROM study_revision").fetchone()[0]
    with store(f) as native, pytest.raises(AnalysisDenied):
        native.get(publication)
    assert f["owner"].execute(
        "SELECT has_function_privilege(%s,'study_head(text,text,text,text)','EXECUTE')",
        (f["roles"]["alice"],),
    ).fetchone() == (False,)


def test_disabled_missing_and_unsafe_authority_fail_closed(studies):
    from jobs.common.projects.service import Service as Projects
    from jobs.common.studies.service import Service

    f = studies
    disabled = Service(
        Projects(f["config"].model_copy(update={"research_records": False}), f["controller_env"])
    )
    with pytest.raises(ProjectUnavailable):
        disabled.list("alice", "test_project")
    f["owner"].execute("ALTER TABLE study_record DISABLE ROW LEVEL SECURITY")
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].list("alice", "test_project")


def test_audit_has_ids_and_digests_without_research_content(studies):
    f = studies
    identifier, _, _ = save(
        f, Body(title="private_title_canary", findings="private_findings_canary")
    )
    access(f, identifier, username="bob", mode="view")
    rows = f["owner"].execute("SELECT row_to_json(o)::text FROM study_operation o").fetchall()
    text = "\n".join(r[0] for r in rows)
    assert (
        identifier in text
        and "private_title_canary" not in text
        and "private_findings_canary" not in text
    )
    assert all(len(r[0]) < 2000 for r in rows)


def test_corrupt_template_bytes_cannot_reinterpret_a_retained_revision(studies):
    f = studies
    identifier, _, _ = save(f)
    raw = (
        b'{"schema_version":1,"id":"research","title":"changed","fields":[],'
        b'"statuses":[],"transitions":{},"require_status":false,"description":""}'
    )
    f["owner"].execute(
        "UPDATE study_template_revision SET body=%s,sha256=%s",
        (raw, hashlib.sha256(raw).hexdigest()),
    )
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].read("alice", "test_project", identifier)
