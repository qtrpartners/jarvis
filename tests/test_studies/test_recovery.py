import json

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.projects import admin as projects_admin
from jobs.common.projects.models import ProjectConflict, ProjectUnavailable
from jobs.common.projects.service import Service as Projects
from jobs.common.research import publication_admin
from jobs.common.research.models import ResearchError
from jobs.common.studies import admin
from jobs.common.studies.service import Service
from jobs.common.workspaces import admin as workspaces_admin
from tests.test_publication.test_native import store
from tests.test_publication.test_retention import owner_source, target_database
from tests.test_studies.test_native import access, save

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def copy_table(source, target, table):
    _, types = publication_admin._columns(source, table)
    rows = source.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table))).fetchall()
    for row in rows:
        values = [Jsonb(v) if kind == "jsonb" else v for kind, v in zip(types, row, strict=True)]
        target.execute(
            sql.SQL("INSERT INTO {} VALUES ({})").format(
                sql.Identifier(table), sql.SQL(",").join(sql.Placeholder() for _ in row)
            ),
            values,
        )


def test_complete_study_metadata_restore_preserves_history_and_reconciles_access(
    studies, tmp_path, monkeypatch
):
    from jobs.common.studies import privacy

    checked_logging = []
    configure = privacy.configure

    def private_database(db):
        configure(db)
        checked_logging.append(True)

    monkeypatch.setattr(privacy, "configure", private_database)
    f = studies
    identifier, _, first = save(f)
    head = f["service"].read("alice", "test_project", identifier).head
    _, _, second = save(f, identifier=identifier, prior=head)
    access(f, identifier, username="bob", mode="edit")
    observed = f["service"].read("alice", "test_project", identifier).head
    backup_path = tmp_path / "study-backup.json"
    receipt = publication_admin.backup(
        owner_source(f), f["env"], "dev", "test_project", backup_path
    )
    value = json.loads(backup_path.read_bytes())
    assert value["schema_version"] == 2
    assert set(publication_admin.STUDY_TABLES) <= set(value["tables"])
    assert receipt["rows"]["study_revision"] == 2
    with target_database(f) as target_source:
        with psycopg.connect(**f["params"], dbname=target_source.database) as target:
            workspaces_admin.install(target)
            projects_admin.install(target)
            admin.install(target)
            for table in (
                "workspace_controller",
                "workspace_policy",
                "workspace_user",
                "workspace_operator",
                "workspace_session",
                "workspace_event",
                "team_project",
                "team_project_grant",
                "team_project_event",
            ):
                copy_table(f["owner"], target, table)
            workspaces_admin.grant_controller(target, f["controller_login"])
            projects_admin.grant_controller(target, f["controller_login"])
            admin.grant_controller(target, f["controller_login"])
            target.commit()
        restored = publication_admin.restore(
            target_source, f["env"], "dev", "test_project", backup_path, receipt["sha256"]
        )
        assert restored["restored_digest"] == receipt["sha256"]
        assert checked_logging == [True]
        proof = publication_admin.certify_recovery(
            owner_source(f),
            target_source,
            f["env"],
            "dev",
            "test_project",
            backup_path,
            receipt["sha256"],
        )
        assert proof["restored_digest"] == receipt["sha256"]
        # Complete the mandatory current-authority reconciliation while isolated,
        # before any restored Hub is enabled.
        with publication_admin.owner(target_source, f["env"]) as target:
            admin.rotate_epoch(target, f["config"].hub, "test_project", f["epoch"])
            version = target.execute("SELECT version FROM team_project").fetchone()[0]
            projects_admin.grant(target, f["config"].hub, "test_project", "bob", False, version)
            target.execute("DELETE FROM study_grant WHERE username='bob'")
        config = f["config"].model_copy(
            update={
                "authority": f["config"].authority.model_copy(
                    update={"database": target_source.database}
                )
            }
        )
        service = Service(Projects(config, f["controller_env"]))
        record = service.read("alice", "test_project", identifier, 1, first.sha256)
        assert record.selected.sha256 == first.sha256 and record.head.sha256 == second.sha256
        assert record.head.etag != observed.etag
        with pytest.raises(ProjectUnavailable):
            service.read("bob", "test_project", identifier)
        request = f["service"].read("alice", "test_project", identifier)
        import uuid

        from jobs.common.studies.models import Save

        stale = Save(
            operation=uuid.uuid4().hex,
            expected_revision=observed.revision,
            expected_etag=observed.etag,
            policy=f["study_policy"].id,
            template=f["pin"],
            content=request.revision.content,
        )
        with pytest.raises(ProjectConflict):
            service.save("alice", "test_project", identifier, stale)


def test_publication_only_backup_cannot_claim_study_recovery(studies, tmp_path):
    import hashlib

    from jobs.common.data_access.contracts import canonical_json

    f = studies
    save(f)
    value = publication_admin.snapshot(f["owner"], "dev", "test_project")
    value["schema_version"] = 1
    for table in publication_admin.STUDY_TABLES:
        value["tables"].pop(table)
    path = tmp_path / "incomplete-backup.json"
    raw = canonical_json(value)
    path.write_bytes(raw)
    path.chmod(0o600)
    with pytest.raises(ResearchError, match="complete authority"):
        publication_admin._read_backup(path, hashlib.sha256(raw).hexdigest(), "dev", "test_project")


def test_existing_publication_holds_prevent_study_expiry_without_recovery(studies):
    f = studies
    save(f)
    identifier = f["owner"].execute("SELECT publication_id FROM study_revision").fetchone()[0]
    f["owner"].execute(
        "UPDATE publication_record SET expires_at=clock_timestamp()-interval '1 second',"
        "retain_until=clock_timestamp()-interval '1 second' WHERE id=%s",
        (identifier,),
    )
    f["owner"].commit()
    with store(f, "ops") as operator:
        operator.hold(identifier, "synthetic_study_hold")
        assert operator.purge(identifier) == "legal_hold"
        operator.hold(identifier, "synthetic_study_hold", release=True)
        assert operator.purge(identifier) == "recovery_unverified"
    assert f["owner"].execute(
        "SELECT payload IS NOT NULL FROM publication_record WHERE id=%s", (identifier,)
    ).fetchone() == (True,)
