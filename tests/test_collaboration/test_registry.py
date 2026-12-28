"""Real PostgreSQL grants, source integrity, races, retention and recovery."""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from jobs.common.collaboration import admin
from jobs.common.collaboration.models import Document
from jobs.common.collaboration.store import CollaborationRegistry
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def store(f):
    return CollaborationRegistry(f["config"], f["controller_env"])


def test_individual_authentication_never_treats_a_room_account_as_a_person(collaboration):
    from jobs.common.collaboration.broker import CollaborationBroker

    f = collaboration
    service = object.__new__(CollaborationBroker)
    service.config, service.env = f["config"], f["controller_env"]
    assert service.individual_allowed("alice")
    assert service.individual_allowed("bob")
    assert not service.individual_allowed(f["document"].username)
    assert not service.individual_allowed("unknown")


def test_native_grants_fresh_revocation_and_protected_facts(collaboration):
    f = collaboration
    doc = f["document"]
    with store(f) as r:
        assert r.document(doc.id)[0] == doc
        assert r.allowed("alice", doc.id, 1, editing=True)
        assert not r.allowed("bob", doc.id, 1)
        assert not r.allowed("alice", "foreign", 1)
        assert not r.allowed("alice", doc.id, 2)
        with pytest.raises(psycopg.Error):
            r.grant("bob", doc.id, "bob", "edit")
    with store(f) as r:
        r.grant("alice", doc.id, "bob", "view")
        assert r.allowed("bob", doc.id, 1)
        assert not r.allowed("bob", doc.id, 1, editing=True)
        assert r.snapshot_body("bob", doc.id, f["initial"]) == f["source"]
        r.grant("alice", doc.id, "bob", "edit")
        assert r.allowed("bob", doc.id, 1, editing=True)
        r.grant("alice", doc.id, "bob", "revoke")
        assert not r.allowed("bob", doc.id, 1)
        with pytest.raises(psycopg.Error):
            r.snapshot_body("bob", doc.id, f["initial"])
    for table in ("collaboration_document", "collaboration_grant", "collaboration_snapshot"):
        with store(f) as r, pytest.raises(psycopg.errors.InsufficientPrivilege):
            r.db.execute(f"DELETE FROM {table}")
    with store(f) as r:
        r.grant("alice", doc.id, "bob", "edit")
    f["owner"].execute("UPDATE workspace_user SET enabled=FALSE WHERE username='bob'")
    f["owner"].commit()
    with store(f) as r:
        assert not r.allowed("bob", doc.id, 1, editing=True)
    f["owner"].execute(
        "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    with store(f) as r:
        assert not r.allowed("alice", doc.id, 1, editing=True)
        with pytest.raises(WorkspaceError):
            r.document(doc.id)


def test_claim_race_shared_capacity_and_charges_not_rewritten(collaboration):
    f = collaboration
    doc = f["document"]

    def claim(_):
        try:
            with store(f) as r:
                return r.claim(doc.username)
        except WorkspaceError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        sessions = [s for s in pool.map(claim, range(2)) if s]
    assert len(sessions) == 1
    with Registry(f["config"], f["controller_env"]) as r:
        r.claim("alice")
        with pytest.raises(WorkspaceError):
            r.claim("bob")
    with store(f) as r:
        r.update(sessions[0]["id"], status="failed")
        r.update(sessions[0]["id"], status="running")
        assert r.sessions() == []
    with store(f) as r, pytest.raises(psycopg.errors.InsufficientPrivilege):
        r.db.execute("UPDATE resource_attempt SET cpu_seconds=0")


def test_snapshot_actor_provenance_retention_and_restore_epoch(collaboration):
    f = collaboration
    doc = f["document"]
    with store(f) as r:
        r.grant("alice", doc.id, "bob", "edit")
        session = r.claim(doc.username)
        r.update(session["id"], status="running")
        snap = r.snapshot("bob", doc, session["id"], f["source"])
        assert r.snapshot_body("alice", doc.id, snap) == f["source"]
        with pytest.raises(psycopg.Error):
            r.snapshot("alice", doc, None, f["source"])
    row = (
        f["owner"]
        .execute(
            "SELECT s.actor,s.actor_type,p.sha256,p.metadata,p.policy_id,p.payload "
            "FROM collaboration_snapshot s JOIN publication_record p "
            "ON p.id=s.publication_id WHERE s.id=%s",
            (snap,),
        )
        .fetchone()
    )
    assert row[:3] == ("bob", "user", hashlib.sha256(f["source"]).hexdigest())
    assert row[3]["actor"] == "bob" and row[4] == f["workspace_policy"].retention_policy
    f["owner"].commit()
    with store(f) as r, pytest.raises(psycopg.Error):
        r.restore_begin("bob", doc.id, 1, snap)
    with store(f) as r:
        epoch = r.restore_begin("alice", doc.id, 1, snap)
        assert epoch == 2 and not r.allowed("alice", doc.id, 1, editing=True)
        assert not r.allowed("alice", doc.id, 2, editing=True)
        with pytest.raises(psycopg.Error):
            r.restore_finish("alice", doc.id, 2)
    with store(f) as r:
        r.update(session["id"], status="stopped")
        r.restore_finish("alice", doc.id, 2)
        assert r.allowed("alice", doc.id, 2, editing=True)
        assert not r.allowed("bob", doc.id, 1, editing=True)
        assert r.snapshot_body("bob", doc.id, snap) == f["source"]
        with pytest.raises(psycopg.Error):
            r.restore_begin("alice", doc.id, 1, snap)


def test_uid_and_account_collision_both_directions(collaboration):
    f = collaboration
    db = f["owner"]
    doc = f["document"]
    with pytest.raises(psycopg.Error, match="identity collision"):
        admin.document(db, doc.model_copy(update={"id": "collision", "uid": 100001}))
    db.rollback()
    with pytest.raises(psycopg.Error, match="identity collision"):
        db.execute("UPDATE workspace_user SET uid=%s WHERE username='bob'", (doc.uid,))
    db.rollback()
    with pytest.raises(psycopg.Error, match="identity collision"):
        db.execute("UPDATE workspace_user SET username=%s WHERE username='bob'", (doc.username,))
    db.rollback()
    with pytest.raises(WorkspaceError):
        admin.document(
            db,
            Document(
                id="bad",
                hub="foreign",
                owner="alice",
                uid=100199,
                policy_id=doc.policy_id,
                filename="study.ipynb",
            ),
        )


@pytest.mark.parametrize("first", ["document", "user"])
def test_cross_registry_identity_lock_sees_a_concurrent_commit(collaboration, first):
    f = collaboration
    doc = f["document"].model_copy(update={"id": "race", "uid": 100199})

    def write(db, kind):
        if kind == "document":
            admin.document(db, doc)
        else:
            db.execute("UPDATE workspace_user SET uid=100199 WHERE username='bob'")

    with (
        psycopg.connect(**f["params"], dbname=f["database"]) as first_db,
        psycopg.connect(**f["params"], dbname=f["database"]) as second_db,
    ):
        write(first_db, first)

        def concurrent():
            try:
                write(second_db, "user" if first == "document" else "document")
                second_db.commit()
                return "accepted"
            except psycopg.Error as error:
                second_db.rollback()
                assert "identity collision" in str(error)
                return "denied"

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(concurrent)
            try:
                end = time.monotonic() + 5
                while time.monotonic() < end:
                    waiting = (
                        f["admin"]
                        .execute(
                            "SELECT wait_event FROM pg_stat_activity WHERE pid=%s",
                            (second_db.info.backend_pid,),
                        )
                        .fetchone()
                    )
                    if waiting == ("advisory",):
                        break
                    time.sleep(0.01)
                assert waiting == ("advisory",)
            finally:
                first_db.commit()
            assert future.result(timeout=5) == "denied"


def test_no_end_user_sql_or_authority_downgrade(collaboration):
    f = collaboration
    for actor in ("alice", "bob"):
        source = f["policies"][actor].governance.authority
        with psycopg.connect(
            host=source.host,
            port=source.port,
            dbname=source.database,
            user=source.user,
            password="test-only-" + actor,
        ) as db:
            for statement in (
                "SELECT * FROM collaboration_grant",
                "SELECT collaboration_allowed('rex006','alice','team_study',1,true)",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    db.execute(statement)
                db.rollback()
    f["owner"].execute("ALTER TABLE collaboration_document NO FORCE ROW LEVEL SECURITY")
    f["owner"].commit()
    with pytest.raises(WorkspaceError, match="unsafe"), store(f):
        pass
