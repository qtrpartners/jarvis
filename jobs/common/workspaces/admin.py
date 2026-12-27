"""Owner bootstrap and immutable registry policies for individual workspaces."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.workspaces.models import WorkspaceError, WorkspacePolicy, WorkspaceUser
from jobs.common.workspaces.store import TABLES


def install(db):
    db.execute(Path(__file__).with_name("schema.sql").read_text())


def grant_controller(db, login):
    who = sql.Identifier(login)
    db.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(who))
    db.execute(
        sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(",").join(sql.Identifier(x) for x in TABLES), who
        )
    )
    db.execute(sql.SQL("GRANT SELECT,INSERT,UPDATE ON workspace_session TO {}").format(who))
    db.execute(sql.SQL("GRANT INSERT ON workspace_event TO {}").format(who))
    for name in (
        "workspace_controlled",
        "workspace_own",
        "workspace_live",
        "workspace_checkpoint_put",
        "workspace_checkpoint_get",
        "workspace_revoke",
        "workspace_share_put",
        "workspace_share_get",
    ):
        for (signature,) in db.execute(
            (
                "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public"
                "'::regnamespace AND proname=%s"
            ),
            (name,),
        ).fetchall():
            db.execute(
                sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(sql.SQL(signature), who)
            )


def policy(db, value: WorkspacePolicy):
    encoded = value.model_dump(mode="json")
    row = db.execute("SELECT policy FROM workspace_policy WHERE id=%s", (value.id,)).fetchone()
    if row:
        if row[0] != encoded:
            raise WorkspaceError("workspace policy versions cannot be replaced")
        return
    retention = db.execute(
        (
            "SELECT minimum_seconds FROM publication_policy WHERE id=%s AND environment"
            "=%s AND project=%s"
        ),
        (value.retention_policy, value.environment, value.project),
    ).fetchone()
    if not retention or retention[0] < value.ttl_seconds:
        raise WorkspaceError("checkpoint retention must cover the maximum session lifetime")
    db.execute(
        (
            "INSERT INTO workspace_policy SELECT %s,%s,%s,encode(sha256(convert_to(%s::"
            "jsonb::text,'UTF8')),'hex')"
        ),
        (value.id, value.hub, Jsonb(encoded), Jsonb(encoded)),
    )


def user(db, value: WorkspaceUser):
    encoded = value.model_dump(mode="json")
    row = db.execute(
        "SELECT binding FROM workspace_user WHERE username=%s", (value.username,)
    ).fetchone()
    if row:
        if row[0] != encoded:
            raise WorkspaceError("workspace identity binding cannot be replaced")
        return
    assert value.analysis.governance is not None
    native = value.analysis.governance.authority.user
    facts = db.execute(
        "SELECT principal,project,environment FROM research_identity WHERE login=%s AND enabled",
        (native,),
    ).fetchone()
    if facts != (value.analysis.principal, value.analysis.project, value.analysis.environment):
        raise WorkspaceError("individual source authority does not match owner registry")
    bindings = json.loads(
        db.execute(
            "SELECT source_logins FROM research_identity WHERE login=%s", (native,)
        ).fetchone()[0]
    )
    candidates = dict(value.analysis.data.sources) | {"audit": value.analysis.audit}
    for alias, source in candidates.items():
        expected = {
            "login": source.user,
            "profile_hash": hashlib.sha256(source.model_dump_json().encode()).hexdigest(),
        }
        if bindings.get(alias) != expected:
            raise WorkspaceError("workspace source/audit identity is not individually approved")
    own_names = {s.user for s in [*candidates.values(), value.analysis.governance.authority]}
    for (binding,) in db.execute("SELECT binding FROM workspace_user").fetchall():
        other = WorkspaceUser.model_validate(binding)
        assert other.analysis.governance is not None
        names = {
            s.user
            for s in [
                *other.analysis.data.sources.values(),
                other.analysis.audit,
                other.analysis.governance.authority,
            ]
        }
        if own_names & names or set(other.secret_refs.values()) & set(value.secret_refs.values()):
            raise WorkspaceError(
                "workspace users cannot share SQL identities or credential references"
            )
    db.execute(
        "INSERT INTO workspace_user VALUES (%s,%s,%s,%s,%s,%s,%s,%s,TRUE,NULL)",
        (
            value.username,
            value.hub,
            value.issuer,
            value.subject,
            value.uid,
            native,
            value.policy_id,
            Jsonb(encoded),
        ),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    for name in ("policy", "user"):
        commands.add_parser(name).add_argument("path", type=Path)
    c = commands.add_parser("controller")
    c.add_argument("login")
    c.add_argument("hub")
    c.add_argument("environment")
    c.add_argument("project")
    commands.add_parser("operator").add_argument("username")
    args = parser.parse_args(argv)
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_WORKSPACE_OWNER_CONFIG", ""))
    if source.plugin != "postgresql":
        raise WorkspaceError("workspace owner needs PostgreSQL")
    state = StateStore(source, env)
    try:
        db = state.connection
        if args.action == "install":
            install(db)
        else:
            row = db.execute(
                "SELECT count(*)=%s AND bool_and(pg_has_role(session_user,c.relowner,'USAGE')) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if row != (True,):
                raise WorkspaceError("workspace maintenance requires schema owner")
            if args.action == "controller":
                db.execute(
                    "INSERT INTO workspace_controller VALUES (%s,%s,%s,%s,TRUE)",
                    (args.login, args.hub, args.environment, args.project),
                )
                grant_controller(db, args.login)
            elif args.action == "operator":
                db.execute("INSERT INTO workspace_operator VALUES (%s)", (args.username,))
            else:
                raw = args.path.read_bytes()
                if len(raw) > 200000:
                    raise WorkspaceError("workspace policy byte ceiling")
                if args.action == "policy":
                    policy(db, WorkspacePolicy.model_validate_json(raw))
                else:
                    user(db, WorkspaceUser.model_validate_json(raw))
        db.commit()
    finally:
        state.close()
    print(json.dumps({"state": "complete"}))


if __name__ == "__main__":
    main()
