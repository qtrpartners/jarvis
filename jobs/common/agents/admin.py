"""Schema-owner provisioning; no runtime policy or table mutation."""

import argparse
import hashlib
import json
import os
import uuid
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.agents.models import Policy, policy_value
from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.projects.admin import require_owner
from jobs.common.projects.models import ProjectConflict, ProjectError
from jobs.common.studies.privacy import configure as private_database

TABLES = ("agent_control", "agent_policy", "agent_grant", "agent_event", "agent_action")
FUNCTIONS = (
    "agent_binding",
    "agent_options",
    "agent_current",
    "agent_create",
    "agent_enter",
    "agent_source",
    "agent_revoke",
    "agent_action_prepare",
    "agent_action_human",
    "agent_action_approve",
    "agent_action_begin",
    "agent_action_finish",
    "agent_action_inspect",
    "agent_workspace_quiescent",
    "agent_edit_fence",
    "agent_recovery_fence",
    "agent_action_resolve",
    "agent_action_reject",
    "agent_kernel_resolve",
    "agent_run_resolve",
    "agent_repository_recovery",
    "agent_repository_resolve",
)


def install(db):
    require_owner(db)
    db.execute(Path(__file__).with_name("schema.sql").read_text())
    editing(db)
    kernel(db)
    runs(db)
    repository(db)


def editing(db):
    require_owner(db)
    db.execute(Path(__file__).with_name("actions.sql").read_text())
    for (login,) in db.execute("SELECT login FROM workspace_controller").fetchall():
        db.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION agent_workspace_quiescent(text,text) TO {}").format(
                sql.Identifier(login)
            )
        )


def kernel(db):
    require_owner(db)
    db.execute(Path(__file__).with_name("kernel.sql").read_text())


def runs(db):
    require_owner(db)
    db.execute(Path(__file__).with_name("runs.sql").read_text())


def repository(db):
    require_owner(db)
    db.execute(Path(__file__).with_name("repository.sql").read_text())


def controller(db, login):
    require_owner(db)
    if not db.execute(
        "SELECT 1 FROM workspace_controller WHERE login=%s AND enabled", (login,)
    ).fetchone():
        raise ProjectError("registered controller required")
    for name in FUNCTIONS:
        rows = db.execute(
            "SELECT oid::regprocedure::text FROM pg_proc WHERE pronamespace='public'::regnamespace "
            "AND proname=%s",
            (name,),
        ).fetchall()
        if (
            name
            in {
                "agent_kernel_resolve",
                "agent_run_resolve",
                "agent_repository_recovery",
                "agent_repository_resolve",
            }
            and not rows
        ):
            continue  # Older inspection/editing installations remain supported.
        if len(rows) != 1:
            raise ProjectError("agent function unavailable")
        db.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(
                sql.SQL(rows[0][0]),
                sql.Identifier(login),
            )
        )


def initialize(db, hub, project):
    require_owner(db)
    epoch = uuid.uuid4().hex
    db.execute(
        "INSERT INTO agent_control(hub,project,epoch) VALUES(%s,%s,%s)", (hub, project, epoch)
    )
    return epoch


def policy(db, value):
    require_owner(db)
    value = Policy.model_validate(
        value.model_dump(mode="json") if isinstance(value, Policy) else value
    )
    raw = canonical_json(policy_value(value))
    if (
        "kernel.execute" in value.capabilities
        and not db.execute(
            "SELECT to_regprocedure('public.agent_kernel_resolve(text,text,text,text,text)')"
        ).fetchone()[0]
    ):
        raise ProjectError("owner kernel migration required")
    if (
        "run.submit" in value.capabilities
        and not db.execute(
            "SELECT to_regprocedure('public.agent_run_resolve(text,text,text,text,text,jsonb)')"
        ).fetchone()[0]
    ):
        raise ProjectError("owner run migration required")
    if (
        "repo.propose" in value.capabilities
        and not db.execute(
            "SELECT to_regprocedure("
            "'public.agent_repository_resolve(text,text,text,text,text,jsonb)')"
        ).fetchone()[0]
    ):
        raise ProjectError("owner repository migration required")
    if len(raw) > 64000:
        raise ProjectError("agent policy exceeds its byte bound")
    existing = db.execute(
        "SELECT sha256 FROM agent_policy WHERE hub=%s AND project=%s AND id=%s",
        (value.hub, value.project, value.id),
    ).fetchone()
    digest = hashlib.sha256(raw).hexdigest()
    if existing:
        if existing[0] != digest:
            raise ProjectConflict("agent policies are immutable; allocate a new ID")
        return digest
    if (
        db.execute(
            "SELECT count(*) FROM agent_policy WHERE hub=%s AND project=%s",
            (value.hub, value.project),
        ).fetchone()[0]
        >= 64
    ):
        raise ProjectError("agent policy bound")
    for pin in value.checkpoints:
        if db.execute(
            "SELECT c.sha256 FROM workspace_checkpoint c JOIN publication_record pr "
            "ON pr.id=c.publication_id JOIN workspace_controller w ON w.hub=c.hub "
            "WHERE c.hub=%s AND c.username=%s AND c.id=%s AND c.sha256=%s "
            "AND w.project=%s AND w.environment=%s AND pr.payload IS NOT NULL "
            "AND pr.sha256=c.sha256 AND encode(sha256(pr.payload),'hex')=c.sha256 "
            "AND (pr.expires_at IS NULL OR pr.expires_at>clock_timestamp())",
            (value.hub, value.human, pin.id, pin.version, value.project, value.environment),
        ).fetchone() != (pin.version,):
            raise ProjectError("approved synthetic checkpoint unavailable")
    if (
        value.retention_policy
        and not db.execute(
            "SELECT 1 FROM publication_policy WHERE id=%s AND environment=%s AND project=%s "
            "AND lifecycle='active'",
            (value.retention_policy, value.environment, value.project),
        ).fetchone()
    ):
        raise ProjectError("active proposal retention policy required")
    db.execute(
        "INSERT INTO agent_policy(hub,project,id,body,sha256) VALUES(%s,%s,%s,%s,%s)",
        (value.hub, value.project, value.id, Jsonb(policy_value(value)), digest),
    )
    return digest


def state(db, hub, project, enabled, identifier=None):
    require_owner(db)
    if identifier:
        row = db.execute(
            "UPDATE agent_policy SET enabled=%s WHERE hub=%s AND project=%s AND id=%s",
            (enabled, hub, project, identifier),
        )
    else:
        row = db.execute(
            "UPDATE agent_control SET enabled=%s WHERE hub=%s AND project=%s",
            (enabled, hub, project),
        )
    if row.rowcount != 1:
        raise ProjectError("agent authority unavailable")
    # Never revive pre-revocation tokens after an administrative re-enable.
    db.execute(
        "UPDATE agent_control SET epoch=%s WHERE hub=%s AND project=%s",
        (uuid.uuid4().hex, hub, project),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    commands.add_parser("editing")
    commands.add_parser("kernel")
    commands.add_parser("runs")
    commands.add_parser("repository")
    commands.add_parser("controller").add_argument("login")
    initialize_parser = commands.add_parser("initialize")
    initialize_parser.add_argument("--hub", required=True)
    initialize_parser.add_argument("--project", required=True)
    commands.add_parser("policy").add_argument("path", type=Path)
    disable = commands.add_parser("state")
    disable.add_argument("--hub", required=True)
    disable.add_argument("--project", required=True)
    disable.add_argument("--policy")
    disable.add_argument("--disable", action="store_true")
    args = parser.parse_args(argv)
    environment = dict(os.environ)
    source = Source.model_validate_json(environment.get("RP_WORKSPACE_OWNER_CONFIG", ""))
    store = StateStore(source, environment)
    try:
        if not store.postgres:
            raise ProjectError("agent maintenance requires PostgreSQL")
        db = store.connection
        private_database(db)
        result = {"state": "complete"}
        if args.action == "install":
            install(db)
        elif args.action == "editing":
            editing(db)
        elif args.action == "kernel":
            kernel(db)
        elif args.action == "runs":
            runs(db)
        elif args.action == "repository":
            repository(db)
        elif args.action == "controller":
            controller(db, args.login)
        elif args.action == "initialize":
            result["epoch"] = initialize(db, args.hub, args.project)
        elif args.action == "policy":
            with args.path.open("rb") as stream:
                raw = stream.read(64001)
            if len(raw) > 64000:
                raise ProjectError("agent policy byte bound")
            try:
                value = Policy.model_validate_json(raw)
            except ValueError:
                raise ProjectError("invalid agent policy") from None
            result["sha256"] = policy(db, value)
        else:
            state(db, args.hub, args.project, not args.disable, args.policy)
        db.commit()
        print(json.dumps(result, sort_keys=True))
    finally:
        store.close()


if __name__ == "__main__":
    main()
