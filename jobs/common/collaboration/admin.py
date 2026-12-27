"""Schema-owner bootstrap; live participants cannot create accounts or policies."""

from pathlib import Path

from psycopg import sql

from jobs.common.collaboration.models import Document
from jobs.common.collaboration.store import TABLES
from jobs.common.workspaces.admin import owner_event
from jobs.common.workspaces.models import WorkspaceError


def install(db):
    db.execute(Path(__file__).with_name("schema.sql").read_text())


def grant_controller(db, login):
    who = sql.Identifier(login)
    db.execute(
        sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(",").join(sql.Identifier(t) for t in TABLES), who
        )
    )
    db.execute(sql.SQL("GRANT INSERT,UPDATE ON collaboration_session TO {}").format(who))
    for (signature,) in db.execute(
        "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public'::regnamespace "
        "AND starts_with(proname,'collaboration_') AND proname<>'collaboration_unique_identity'"
    ).fetchall():
        db.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(sql.SQL(signature), who))


def document(db, doc: Document):
    if doc.epoch != 1 or db.execute(
        "SELECT 1 FROM workspace_user u JOIN workspace_policy p ON p.hub=u.hub "
        "WHERE u.username=%s AND u.hub=%s AND u.enabled AND p.id=%s",
        (doc.owner, doc.hub, doc.policy_id),
    ).fetchone() != (1,):
        raise WorkspaceError("collaboration owner/policy unavailable")
    db.execute(
        "INSERT INTO collaboration_document VALUES (%s,%s,%s,%s,%s,%s,%s,1,'ready',NULL)",
        (doc.id, doc.hub, doc.owner, doc.username, doc.uid, doc.policy_id, doc.filename),
    )
    owner_event(db, doc.hub, doc.id, "collaboration_create")
