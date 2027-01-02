"""Explicit owner provisioning; no runtime configuration/table mutation."""

from __future__ import annotations

import argparse
import hashlib
import os
import uuid
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.projects.admin import event
from jobs.common.projects.models import ProjectConflict, ProjectError
from jobs.common.studies.models import Policy, Template
from jobs.common.studies.privacy import configure as private_database

TABLES = (
    "study_control",
    "study_template",
    "study_template_revision",
    "study_policy",
    "study_record",
    "study_grant",
    "study_revision",
    "study_operation",
)
FUNCTIONS = (
    "study_allowed",
    "study_head",
    "study_options",
    "study_template_get",
    "study_read",
    "study_list",
    "study_history",
    "study_sharing",
    "study_write",
    "study_access",
    "study_template_publish",
)


def install(db):
    db.execute(Path(__file__).with_name("schema.sql").read_text())


def grant_controller(db, login):
    for name in FUNCTIONS:
        rows = db.execute(
            "SELECT oid::regprocedure::text FROM pg_proc "
            "WHERE pronamespace='public'::regnamespace AND proname=%s",
            (name,),
        ).fetchall()
        if len(rows) != 1:
            raise ProjectError("research record function unavailable")
        db.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(
                sql.SQL(rows[0][0]), sql.Identifier(login)
            )
        )


def lock(db, hub, project):
    row = db.execute(
        "SELECT version FROM team_project WHERE hub=%s AND id=%s FOR UPDATE", (hub, project)
    ).fetchone()
    if not row:
        raise ProjectError("project unavailable")
    return row[0]


def initialize(db, hub, project):
    version = lock(db, hub, project)
    epoch = uuid.uuid4().hex
    db.execute("INSERT INTO study_control VALUES(%s,%s,%s,TRUE)", (hub, project, epoch))
    event(db, hub, project, "study_initialize", version, {"epoch": epoch})
    return epoch


def publish_template(db, hub, project, template: Template, expected: int):
    version = lock(db, hub, project)
    row = db.execute(
        "SELECT revision FROM study_template WHERE hub=%s AND project=%s AND id=%s FOR UPDATE",
        (hub, project, template.id),
    ).fetchone()
    if (row[0] if row else 0) != expected:
        raise ProjectConflict("template revision changed")
    raw = canonical_json(template.model_dump(mode="json"))
    if len(raw) > 32000:
        raise ProjectError("template byte limit")
    digest = hashlib.sha256(raw).hexdigest()
    if row:
        db.execute(
            "UPDATE study_template SET revision=%s,enabled=TRUE "
            "WHERE hub=%s AND project=%s AND id=%s",
            (expected + 1, hub, project, template.id),
        )
    else:
        if (
            db.execute(
                "SELECT count(*) FROM study_template WHERE hub=%s AND project=%s", (hub, project)
            ).fetchone()[0]
            >= 64
        ):
            raise ProjectError("template family limit")
        db.execute(
            "INSERT INTO study_template VALUES(%s,%s,%s,1,TRUE)", (hub, project, template.id)
        )
    db.execute(
        "INSERT INTO study_template_revision VALUES(%s,%s,%s,%s,%s,%s)",
        (hub, project, template.id, expected + 1, digest, raw),
    )
    event(
        db,
        hub,
        project,
        "study_template_publish",
        version,
        {"template": template.id, "revision": expected + 1, "sha256": digest},
    )
    return {"id": template.id, "revision": expected + 1, "sha256": digest}


def define_policy(db, policy: Policy):
    version = lock(db, policy.hub, policy.project)
    if not db.execute(
        "SELECT 1 FROM publication_policy WHERE id=%s AND environment=%s AND project=%s "
        "AND lifecycle='active'",
        (policy.retention_policy, policy.environment, policy.project),
    ).fetchone():
        raise ProjectError("approved active retention policy unavailable")
    for family in policy.templates:
        if not db.execute(
            "SELECT 1 FROM study_template WHERE hub=%s AND project=%s AND id=%s",
            (policy.hub, policy.project, family),
        ).fetchone():
            raise ProjectError("approved template family unavailable")
    raw = canonical_json(policy.model_dump(mode="json"))
    digest = hashlib.sha256(raw).hexdigest()
    row = db.execute(
        "SELECT sha256 FROM study_policy WHERE hub=%s AND project=%s AND id=%s",
        (policy.hub, policy.project, policy.id),
    ).fetchone()
    if row:
        if row[0] != digest:
            raise ProjectConflict("policy is immutable; use a new policy ID")
        return digest
    if (
        db.execute(
            "SELECT count(*) FROM study_policy WHERE hub=%s AND project=%s",
            (policy.hub, policy.project),
        ).fetchone()[0]
        >= 64
    ):
        raise ProjectError("policy limit")
    db.execute(
        "INSERT INTO study_policy VALUES(%s,%s,%s,%s,%s,TRUE)",
        (policy.hub, policy.project, policy.id, digest, Jsonb(policy.model_dump(mode="json"))),
    )
    event(
        db,
        policy.hub,
        policy.project,
        "study_policy_define",
        version,
        {"policy": policy.id, "sha256": digest},
    )
    return digest


def enable(db, hub, project, kind, identifier, enabled):
    version = lock(db, hub, project)
    table = {"policy": "study_policy", "template": "study_template"}[kind]
    result = db.execute(
        sql.SQL("UPDATE {} SET enabled=%s WHERE hub=%s AND project=%s AND id=%s").format(
            sql.Identifier(table)
        ),
        (enabled, hub, project, identifier),
    )
    if result.rowcount != 1:
        raise ProjectError("configuration unavailable")
    event(
        db,
        hub,
        project,
        "study_" + kind + "_state",
        version,
        {"id": identifier, "enabled": enabled},
    )


def rotate_epoch(db, hub, project, expected):
    version = lock(db, hub, project)
    epoch = uuid.uuid4().hex
    result = db.execute(
        "UPDATE study_control SET epoch=%s WHERE hub=%s AND project=%s AND epoch=%s",
        (epoch, hub, project, expected),
    )
    if result.rowcount != 1:
        raise ProjectConflict("restore epoch changed")
    event(db, hub, project, "study_restore_epoch", version, {"epoch": epoch})
    return epoch


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("install")
    commands.add_parser("controller").add_argument("login")
    for name in ("initialize", "template", "policy", "state", "rotate-epoch"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--hub", required=name != "policy")
        cmd.add_argument("--project", required=name != "policy")
        if name in {"template", "policy"}:
            cmd.add_argument("path", type=Path)
        if name == "template":
            cmd.add_argument("--expected-revision", required=True, type=int)
        if name == "state":
            cmd.add_argument("kind", choices=("policy", "template"))
            cmd.add_argument("identifier")
            cmd.add_argument("--disable", action="store_true")
        if name == "rotate-epoch":
            cmd.add_argument("--expected-epoch", required=True)
    args = parser.parse_args(argv)
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_WORKSPACE_OWNER_CONFIG", ""))
    state = StateStore(source, env)
    try:
        db = state.connection
        if not state.postgres:
            raise ProjectError("research record maintenance requires PostgreSQL")
        private_database(db)
        if db.execute(
            "SELECT bool_and(pg_has_role(session_user,relowner,'USAGE')) FROM pg_class "
            "WHERE oid IN ('team_project'::regclass,'publication_record'::regclass)"
        ).fetchone() != (True,):
            raise ProjectError("research record maintenance requires the native schema owner")
        result = {"state": "complete"}
        if args.action == "install":
            install(db)
        elif args.action == "controller":
            grant_controller(db, args.login)
        elif args.action == "initialize":
            result["epoch"] = initialize(db, args.hub, args.project)
        elif args.action in {"template", "policy"}:
            with args.path.open("rb") as stream:
                raw = stream.read(32001)
            if len(raw) > 32000:
                raise ProjectError("configuration byte limit")
            if args.action == "template":
                result.update(
                    publish_template(
                        db,
                        args.hub,
                        args.project,
                        Template.model_validate_json(raw),
                        args.expected_revision,
                    )
                )
            else:
                result["sha256"] = define_policy(db, Policy.model_validate_json(raw))
        elif args.action == "state":
            enable(db, args.hub, args.project, args.kind, args.identifier, not args.disable)
        else:
            result["epoch"] = rotate_epoch(db, args.hub, args.project, args.expected_epoch)
        db.commit()
    finally:
        state.close()
    import json

    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
