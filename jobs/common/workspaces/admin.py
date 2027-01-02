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
from jobs.common.data_access.models import Name, Source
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
        "agent_workspace_quiescent",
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
        "SELECT binding_exact FROM workspace_user WHERE username=%s", (value.username,)
    ).fetchone()
    if row:
        if row[0] != value.model_dump_json():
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
    for (binding,) in db.execute("SELECT binding_exact FROM workspace_user").fetchall():
        other = WorkspaceUser.model_validate_json(binding)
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
        "INSERT INTO workspace_user VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE,NULL)",
        (
            value.username,
            value.hub,
            value.issuer,
            value.subject,
            value.uid,
            native,
            value.policy_id,
            Jsonb(encoded),
            value.model_dump_json(),
        ),
    )


def share(db, identifier: str, owner: str):
    row = db.execute(
        "SELECT hub FROM workspace_user WHERE username=%s AND enabled", (owner,)
    ).fetchone()
    if not row:
        raise WorkspaceError("share owner is not enabled")
    db.execute("INSERT INTO workspace_share VALUES (%s,%s,%s,0,NULL)", (identifier, row[0], owner))
    owner_event(db, row[0], owner, "share_create:" + identifier)


def share_grant(db, identifier: str, username: str, mode: str):
    row = db.execute(
        "SELECT s.hub FROM workspace_share s JOIN workspace_user u ON u.hub=s.hub "
        "WHERE s.id=%s AND u.username=%s AND u.enabled",
        (identifier, username),
    ).fetchone()
    if not row or mode not in {"read", "write", "revoke"}:
        raise WorkspaceError("share grant does not match an enabled Hub identity")
    if mode == "revoke":
        db.execute(
            "DELETE FROM workspace_share_grant WHERE share_id=%s AND username=%s",
            (identifier, username),
        )
    else:
        db.execute(
            "INSERT INTO workspace_share_grant VALUES (%s,%s,%s) "
            "ON CONFLICT(share_id,username) DO UPDATE SET mode=excluded.mode",
            (identifier, username, mode),
        )
    owner_event(db, row[0], username, "share_grant_" + mode + ":" + identifier)


def assign_policy(db, username: str, policy_id: str):
    scope = db.execute(
        "SELECT c.environment,c.project FROM workspace_user u JOIN workspace_controller c "
        "ON c.hub=u.hub WHERE u.username=%s",
        (username,),
    ).fetchone()
    if not scope:
        raise WorkspaceError("workspace identity is unavailable")
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
        ("workspace/" + scope[0] + "/" + scope[1],),
    )
    row = db.execute(
        "SELECT u.binding_exact FROM workspace_user u JOIN workspace_policy p ON p.hub=u.hub "
        "WHERE u.username=%s AND p.id=%s FOR UPDATE OF u",
        (username, policy_id),
    ).fetchone()
    if not row:
        raise WorkspaceError("policy assignment must remain in the same Hub")
    if db.execute(
        "SELECT 1 FROM workspace_session WHERE username=%s "
        "AND status IN ('starting','running','stopping')",
        (username,),
    ).fetchone():
        raise WorkspaceError("stop the workspace before changing its policy")
    binding = WorkspaceUser.model_validate_json(row[0])
    changed = binding.model_copy(update={"policy_id": policy_id})
    encoded = changed.model_dump(mode="json")
    db.execute(
        "UPDATE workspace_user SET policy_id=%s,binding=%s,binding_exact=%s WHERE username=%s",
        (policy_id, Jsonb(encoded), changed.model_dump_json(), username),
    )
    owner_event(db, binding.hub, username, "policy_assign:" + policy_id)


def owner_event(db, hub, target, operation):
    db.execute(
        "INSERT INTO workspace_event SELECT replace(gen_random_uuid()::text,'-',''),"
        "%s,session_user,%s,%s,NULL,NULL,clock_timestamp()",
        (hub, target, operation),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    commands.add_parser("collaboration-install")
    commands.add_parser("collaboration-controller").add_argument("login")
    commands.add_parser("collaboration-document").add_argument("path", type=Path)
    for name in ("policy", "user"):
        commands.add_parser(name).add_argument("path", type=Path)
    c = commands.add_parser("controller")
    c.add_argument("login")
    c.add_argument("hub")
    c.add_argument("environment")
    c.add_argument("project")
    commands.add_parser("operator").add_argument("username")
    s = commands.add_parser("share")
    s.add_argument("identifier", type=str)
    s.add_argument("owner", type=str)
    g = commands.add_parser("share-grant")
    g.add_argument("identifier")
    g.add_argument("username")
    g.add_argument("mode", choices=["read", "write", "revoke"])
    a = commands.add_parser("assign-policy")
    a.add_argument("username")
    a.add_argument("policy_id")
    args = parser.parse_args(argv)
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_WORKSPACE_OWNER_CONFIG", ""))
    if source.plugin != "postgresql":
        raise WorkspaceError("workspace owner needs PostgreSQL")
    state = StateStore(source, env)
    try:
        db = state.connection
        if args.action == "collaboration-install":
            from jobs.common.collaboration.admin import install as install_collaboration

            install_collaboration(db)
        elif args.action == "install":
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
            if args.action == "collaboration-controller":
                from jobs.common.collaboration.admin import grant_controller as grant_collaboration

                grant_collaboration(db, args.login)
            elif args.action == "collaboration-document":
                from jobs.common.collaboration.admin import document
                from jobs.common.collaboration.models import Document

                if args.path.stat().st_size > 8192:
                    raise WorkspaceError("collaboration policy byte ceiling")
                document(db, Document.model_validate_json(args.path.read_bytes()))
            elif args.action == "controller":
                db.execute(
                    "INSERT INTO workspace_controller VALUES (%s,%s,%s,%s,TRUE)",
                    (args.login, args.hub, args.environment, args.project),
                )
                grant_controller(db, args.login)
            elif args.action == "operator":
                db.execute("INSERT INTO workspace_operator VALUES (%s)", (args.username,))
            elif args.action in {"share", "share-grant", "assign-policy"}:
                from pydantic import TypeAdapter

                identifier = getattr(args, "identifier", getattr(args, "policy_id", ""))
                TypeAdapter(Name).validate_python(identifier)
                if args.action == "share":
                    share(db, args.identifier, args.owner)
                elif args.action == "share-grant":
                    share_grant(db, args.identifier, args.username, args.mode)
                else:
                    assign_policy(db, args.username, args.policy_id)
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
