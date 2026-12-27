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


if __name__ == "__main__":
    import json

    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=["dev", "stage", "prod"], required=True)
    args = parser.parse_args()
    # Owner credentials stay in the caller's protected environment; never argv or output.
    with psycopg.connect(os.environ["JARVIS_SCOPE_OWNER_DSN"]) as owner:
        print(json.dumps(migrate(owner, args.environment), sort_keys=True))
