"""Explicit owner-only project migration/provisioning; runtime gets read functions."""

from __future__ import annotations

import argparse
import os
import uuid
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.projects.models import Definition, ProjectConflict, ProjectError

TABLES = ("team_project", "team_project_grant", "team_project_event")
FUNCTIONS = (
    "team_project_allowed",
    "team_project_read",
    "team_project_dataset",
    "team_project_checkpoints",
)


def install(db):
    db.execute(Path(__file__).with_name("schema.sql").read_text())


def require_owner(db):
    row = db.execute(
        "SELECT count(*)=%s AND coalesce(bool_and(pg_has_role(session_user,c.relowner,"
        "'USAGE')),false) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname='public' AND c.relname=ANY(%s)",
        (len(TABLES), list(TABLES)),
    ).fetchone()
    if row != (True,):
        raise ProjectError("project maintenance requires the schema owner")


def grant_controller(db, login):
    require_owner(db)
    if not db.execute(
        "SELECT 1 FROM workspace_controller WHERE login=%s AND enabled", (login,)
    ).fetchone():
        raise ProjectError("registered workspace controller required")
    for (signature,) in db.execute(
        "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public'::regnamespace "
        "AND proname=ANY(%s)",
        (list(FUNCTIONS),),
    ).fetchall():
        db.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(
                sql.SQL(signature), sql.Identifier(login)
            )
        )


def locked(db, hub, project, expected):
    require_owner(db)
    if type(expected) is not int or not 0 <= expected < 9007199254740991:
        raise ProjectError("invalid expected project version")
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"team/{hub}/{project}",))
    row = db.execute(
        "SELECT version FROM team_project WHERE hub=%s AND id=%s FOR UPDATE", (hub, project)
    ).fetchone()
    if (row[0] if row else 0) != expected:
        raise ProjectConflict("project version changed; inspect before retrying")


def event(db, hub, project, operation, version, details):
    db.execute(
        "INSERT INTO team_project_event(id,hub,project,actor,operation,version,details) "
        "VALUES(%s,%s,%s,session_user,%s,%s,%s)",
        (uuid.uuid4().hex, hub, project, operation, version, Jsonb(details)),
    )


def define(db, value: Definition, expected: int):
    locked(db, value.hub, value.id, expected)
    scope = db.execute(
        "SELECT environment,project FROM workspace_controller WHERE hub=%s AND enabled",
        (value.hub,),
    ).fetchone()
    if scope != (value.environment, value.id):
        raise ProjectError("project scope differs from its native Hub")
    for person in (value.owner, value.backup_owner):
        if (
            person
            and not db.execute(
                "SELECT 1 FROM workspace_user u "
                "JOIN research_identity i ON i.login=u.research_login "
                "WHERE u.username=%s AND u.hub=%s AND u.enabled AND i.enabled "
                "AND i.project=%s AND i.environment=%s "
                "AND NOT starts_with(u.issuer,'jarvis-dashboard/')",
                (person, value.hub, value.id, value.environment),
            ).fetchone()
        ):
            raise ProjectError("project owner binding unavailable")
    db.execute(
        "INSERT INTO team_project(hub,id,environment,body,version) VALUES(%s,%s,%s,%s,%s) "
        "ON CONFLICT(hub,id) DO UPDATE SET body=excluded.body,version=excluded.version",
        (
            value.hub,
            value.id,
            value.environment,
            Jsonb(value.model_dump(mode="json")),
            expected + 1,
        ),
    )
    event(db, value.hub, value.id, "metadata_set", expected + 1, value.model_dump(mode="json"))
    return expected + 1


def grant(db, hub, project, username, enabled, expected):
    locked(db, hub, project, expected)
    if expected == 0 or type(enabled) is not bool:
        raise ProjectError("existing project and explicit grant state required")
    if not db.execute(
        "SELECT 1 FROM workspace_user WHERE username=%s AND hub=%s", (username, hub)
    ).fetchone():
        raise ProjectError("project member binding unavailable")
    db.execute(
        "INSERT INTO team_project_grant VALUES(%s,%s,%s,%s) ON CONFLICT(hub,project,username) "
        "DO UPDATE SET enabled=excluded.enabled",
        (hub, project, username, enabled),
    )
    db.execute("UPDATE team_project SET version=version+1 WHERE hub=%s AND id=%s", (hub, project))
    event(
        db,
        hub,
        project,
        "grant" if enabled else "revoke",
        expected + 1,
        {"username": username, "enabled": enabled},
    )
    return expected + 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    commands.add_parser("controller").add_argument("login")
    definition = commands.add_parser("define")
    definition.add_argument("path", type=Path)
    definition.add_argument("--expected-version", type=int, required=True)
    member = commands.add_parser("grant")
    member.add_argument("hub")
    member.add_argument("project")
    member.add_argument("username")
    member.add_argument("--revoke", action="store_true")
    member.add_argument("--expected-version", type=int, required=True)
    args = parser.parse_args(argv)
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_WORKSPACE_OWNER_CONFIG", ""))
    if source.plugin != "postgresql":
        raise ProjectError("project registry needs the existing PostgreSQL owner profile")
    state = StateStore(source, env)
    try:
        db = state.connection
        if args.action == "install":
            install(db)
        elif args.action == "controller":
            grant_controller(db, args.login)
        elif args.action == "define":
            with args.path.open("rb") as stream:
                raw = stream.read(12001)
            if len(raw) > 12000:
                raise ProjectError("project definition byte ceiling")
            define(db, Definition.model_validate_json(raw), args.expected_version)
        else:
            grant(db, args.hub, args.project, args.username, not args.revoke, args.expected_version)
        db.commit()
    finally:
        state.close()
    print('{"state":"complete"}')


if __name__ == "__main__":
    main()
