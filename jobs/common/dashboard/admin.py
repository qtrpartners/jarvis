"""Owner-only dashboard bootstrap; publisher authority cannot manufacture groups or data roles."""

from __future__ import annotations

from pathlib import Path

from psycopg import sql

from jobs.common.dashboard.models import App, Viewer
from jobs.common.workspaces.admin import owner_event
from jobs.common.workspaces.models import WorkspaceError

TABLES = (
    "dashboard_app",
    "dashboard_group",
    "dashboard_group_member",
    "dashboard_viewer",
    "dashboard_release",
    "dashboard_review",
    "dashboard_grant",
    "dashboard_session",
    "dashboard_change",
    "dashboard_candidate",
)


def install(db):
    db.execute(Path(__file__).with_name("schema.sql").read_text())
    upgrade_readiness(db)


def upgrade_readiness(db):
    """Apply once as schema owner, after the original dashboard migration."""
    db.execute((Path(__file__).parent / "migrations/0002_release_readiness.sql").read_text())


def grant_controller(db, login):
    who = sql.Identifier(login)
    db.execute(
        sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(",").join(sql.Identifier(t) for t in TABLES), who
        )
    )
    for (signature,) in db.execute(
        "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public'::regnamespace "
        "AND starts_with(proname,'dashboard_') AND proname<>'dashboard_keep_active_hold'"
    ).fetchall():
        db.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(sql.SQL(signature), who))


def grant_publisher(db, login):
    for name in (
        "dashboard_person",
        "dashboard_manager",
        "dashboard_prepare",
        "dashboard_release_get",
        "dashboard_review_release",
        "dashboard_review_revoke",
        "dashboard_grant_set",
    ):
        for (signature,) in db.execute(
            "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public'::regnamespace "
            "AND proname=%s",
            (name,),
        ).fetchall():
            db.execute(
                sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(
                    sql.SQL(signature), sql.Identifier(login)
                )
            )


def app(db, value: App):
    owner = db.execute(
        "SELECT 1 FROM workspace_user WHERE username=%s AND hub=%s AND enabled "
        "AND NOT starts_with(issuer,'jarvis-dashboard/')",
        (value.owner, value.hub),
    ).fetchone()
    if not owner:
        raise WorkspaceError("dashboard owner unavailable")
    db.execute(
        "INSERT INTO dashboard_app(id,hub,owner) VALUES(%s,%s,%s)",
        (value.id, value.hub, value.owner),
    )
    owner_event(db, value.hub, value.id, "dashboard_app_create")


def viewer(db, value: Viewer):
    row = db.execute(
        "SELECT a.hub,u.issuer,u.binding->'analysis'->>'principal' FROM dashboard_app a "
        "JOIN workspace_user person ON person.hub=a.hub AND person.username=%s AND person.enabled "
        "JOIN workspace_user u ON u.hub=a.hub AND u.username=%s AND u.enabled "
        "WHERE a.id=%s",
        (value.username, value.account, value.app),
    ).fetchone()
    if not row or row[1:] != (
        "jarvis-dashboard/" + row[0] + "/" + value.app,
        "dashboard_" + value.app,
    ):
        raise WorkspaceError("dashboard viewer data binding unavailable or unsafe")
    db.execute(
        "INSERT INTO dashboard_viewer VALUES(%s,%s,%s)", (value.app, value.username, value.account)
    )
    login = db.execute(
        "SELECT research_login FROM workspace_user WHERE username=%s", (value.account,)
    ).fetchone()[0]
    db.execute(
        sql.SQL("GRANT EXECUTE ON FUNCTION dashboard_probe_authorize(TEXT) TO {}").format(
            sql.Identifier(login)
        )
    )
    owner_event(db, row[0], value.app, "dashboard_viewer:" + value.username)


def group(db, hub, identifier, *, enabled=True):
    from pydantic import TypeAdapter

    from jobs.common.data_access.models import Name

    TypeAdapter(Name).validate_python(identifier)
    db.execute("SELECT dashboard_lock(%s)", (hub,))
    db.execute(
        "INSERT INTO dashboard_group VALUES(%s,%s,1,%s) ON CONFLICT(hub,id) "
        "DO UPDATE SET enabled=excluded.enabled,revision=dashboard_group.revision+1",
        (identifier, hub, enabled),
    )
    owner_event(db, hub, identifier, "dashboard_group_authority")


def member(db, hub, identifier, username, *, enabled=True):
    db.execute("SELECT dashboard_lock(%s)", (hub,))
    if not db.execute(
        "SELECT 1 FROM workspace_user u JOIN dashboard_group g ON g.hub=u.hub "
        "WHERE g.hub=%s AND g.id=%s AND u.username=%s AND u.enabled",
        (hub, identifier, username),
    ).fetchone():
        raise WorkspaceError("dashboard group or individual unavailable")
    if enabled:
        db.execute(
            "INSERT INTO dashboard_group_member VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (hub, identifier, username),
        )
    else:
        db.execute(
            "DELETE FROM dashboard_group_member WHERE hub=%s AND group_id=%s AND username=%s",
            (hub, identifier, username),
        )
    db.execute(
        "UPDATE dashboard_group SET revision=revision+1 WHERE hub=%s AND id=%s", (hub, identifier)
    )
    owner_event(db, hub, identifier, "dashboard_member:" + username + ":" + str(enabled))
