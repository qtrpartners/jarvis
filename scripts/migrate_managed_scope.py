"""Owner-only migration of an existing single-environment admission scope CHECK.

This permits the same environment's managed policy metadata key. It does not
change attempt constraints, grants, policy revisions, reservations or charges.
Unrecognized constraints require owner review instead of automatic replacement.
"""

from __future__ import annotations

import argparse
import os

from psycopg import sql


def migrate(connection, environment: str) -> dict:
    if environment not in {"dev", "stage", "prod"}:
        raise ValueError("use an explicit environment")
    key = environment + ":managed"
    previous = f"CHECK ((scope = '{environment}'::text))"
    current = f"CHECK ((scope = ANY (ARRAY['{environment}'::text, '{key}'::text])))"
    with connection.transaction():
        connection.execute("SET LOCAL lock_timeout = '5s'")
        connection.execute("SET LOCAL statement_timeout = '30s'")
        connection.execute("LOCK TABLE public.resource_scope IN ACCESS EXCLUSIVE MODE")
        checks = connection.execute(
            "SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid='public.resource_scope'::regclass AND contype='c'"
        ).fetchall()
        if not checks:
            return {"changed": False, "environment": environment, "scope_check": "unconstrained"}
        if len(checks) != 1 or checks[0][1] not in {previous, current}:
            raise ValueError("unrecognized admission scope constraint; explicit review required")
        # A table containing another environment must never be silently converted.
        if connection.execute(
            "SELECT 1 FROM public.resource_scope WHERE scope NOT IN (%s,%s) LIMIT 1",
            (environment, key),
        ).fetchone():
            raise ValueError("admission table contains another environment")
        attempt_checks = connection.execute(
            "SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid='public.resource_attempt'::regclass "
            "AND contype='c' ORDER BY conname"
        ).fetchall()
        totals = connection.execute(
            "SELECT COUNT(*),COALESCE(SUM(cpu_seconds),0),COALESCE(SUM(memory_seconds),0) "
            "FROM public.resource_attempt WHERE scope=%s",
            (environment,),
        ).fetchone()
        changed = checks[0][1] == previous
        if changed:
            connection.execute(
                sql.SQL(
                    "ALTER TABLE public.resource_scope DROP CONSTRAINT {}, "
                    "ADD CONSTRAINT {} CHECK (scope IN ({},{}))"
                ).format(
                    sql.Identifier(checks[0][0]),
                    sql.Identifier(checks[0][0]),
                    sql.Literal(environment),
                    sql.Literal(key),
                )
            )
        after = connection.execute(
            "SELECT COUNT(*),COALESCE(SUM(cpu_seconds),0),COALESCE(SUM(memory_seconds),0) "
            "FROM public.resource_attempt WHERE scope=%s",
            (environment,),
        ).fetchone()
        if (
            after != totals
            or attempt_checks
            != connection.execute(
                "SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conrelid='public.resource_attempt'::regclass "
                "AND contype='c' ORDER BY conname"
            ).fetchall()
        ):
            raise ValueError("attempt constraints or charges changed during migration")
        return {
            "changed": changed,
            "environment": environment,
            "previous_check": previous,
            "current_check": current,
            "attempt_constraint_and_charges_unchanged": True,
        }


def harden_runtime(connection, role: str) -> dict:
    """Separately approved owner operation: immutable reservation fields.

    Preserve SELECT/INSERT and UPDATE(status); leave every other role untouched.
    Inherited privileges or an owning/administrative runtime role require review.
    """
    import re

    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role):
        raise ValueError("invalid runtime role")
    with connection.transaction():
        connection.execute("SET LOCAL lock_timeout = '5s'")
        connection.execute("SET LOCAL statement_timeout = '30s'")
        connection.execute("LOCK TABLE public.resource_scope IN ACCESS EXCLUSIVE MODE")
        attributes = connection.execute(
            "SELECT rolsuper,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls "
            "FROM pg_roles WHERE rolname=%s",
            (role,),
        ).fetchone()
        owning = connection.execute(
            "SELECT pg_has_role(%s,relowner,'MEMBER') FROM pg_class "
            "WHERE oid='public.resource_attempt'::regclass",
            (role,),
        ).fetchone()[0]
        if attributes is None or any(attributes) or owning:
            raise ValueError("owning or administrative runtime role requires explicit review")
        immutable = (
            "id",
            "scope",
            "class",
            "day",
            "expires",
            "cpu",
            "memory",
            "cpu_seconds",
            "memory_seconds",
            "labels",
        )
        before = connection.execute(
            "SELECT COUNT(*),COALESCE(SUM(cpu_seconds),0),COALESCE(SUM(memory_seconds),0) "
            "FROM public.resource_attempt"
        ).fetchone()
        connection.execute(
            sql.SQL("REVOKE UPDATE ON public.resource_attempt FROM {}").format(sql.Identifier(role))
        )
        connection.execute(
            sql.SQL("REVOKE UPDATE ({}) ON public.resource_attempt FROM {}").format(
                sql.SQL(",").join(map(sql.Identifier, immutable)), sql.Identifier(role)
            )
        )
        connection.execute(
            sql.SQL("GRANT UPDATE(status) ON public.resource_attempt TO {}").format(
                sql.Identifier(role)
            )
        )
        allowed = connection.execute(
            "SELECT has_table_privilege(%s,'public.resource_attempt','SELECT'),"
            "has_table_privilege(%s,'public.resource_attempt','INSERT'),"
            "has_column_privilege(%s,'public.resource_attempt','status','UPDATE'),"
            "has_table_privilege(%s,'public.resource_attempt','DELETE')",
            (role,) * 4,
        ).fetchone()
        if allowed != (True, True, True, False) or any(
            connection.execute(
                "SELECT has_column_privilege(%s,'public.resource_attempt',%s,'UPDATE')",
                (role, column),
            ).fetchone()[0]
            for column in immutable
        ):
            raise ValueError("inherited or unexpected runtime grants require explicit review")
        after = connection.execute(
            "SELECT COUNT(*),COALESCE(SUM(cpu_seconds),0),COALESCE(SUM(memory_seconds),0) "
            "FROM public.resource_attempt"
        ).fetchone()
        if before != after:
            raise ValueError("reservation charges changed during grant migration")
        return {
            "role": role,
            "immutable_reservations": True,
            "select_insert_status_update_preserved": True,
            "charges_unchanged": True,
        }


if __name__ == "__main__":
    import json

    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=["dev", "stage", "prod"], required=True)
    parser.add_argument("--harden-runtime-role", help="Separately approved runtime grant change")
    args = parser.parse_args()
    # Owner credentials stay in the caller's protected environment; never argv or output.
    with psycopg.connect(os.environ["JARVIS_SCOPE_OWNER_DSN"]) as owner:
        result = migrate(owner, args.environment)
        if args.harden_runtime_role:
            result["runtime_permissions"] = harden_runtime(owner, args.harden_runtime_role)
        print(json.dumps(result, sort_keys=True))
