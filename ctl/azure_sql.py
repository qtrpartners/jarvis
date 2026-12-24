"""Explicit private Entra-only admission bootstrap, run by the database owner."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from psycopg import sql

from ctl.aws_sql import grant_privileges


def initialize(owner_connection, ledger_connection, workers: dict, database: str) -> None:
    """Caller supplies owner-authenticated connections to postgres and admission.

    No worker can create its own schema, change quota charges, delete attempts or
    grant roles. Entra object IDs bind roles even when display names collide.
    """
    if database != "admission" or not workers:
        raise ValueError("invalid admission bootstrap contract")
    for worker in workers.values():
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", worker["name"]) or not re.fullmatch(
            r"[0-9a-fA-F-]{36}", worker["object_id"]
        ):
            raise ValueError("invalid worker identity")
        name = worker["name"]
        # Fail on any existing role: role-to-object mapping must never be
        # silently repaired. A repeat bootstrap needs explicit owner inspection.
        if owner_connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)).fetchone():
            raise ValueError("existing Entra role requires explicit mapping review")
        owner_connection.execute(
            "SELECT * FROM pg_catalog.pgaadauth_create_principal_with_oid("
            "%s,%s,'service',false,false)",
            (name, worker["object_id"]),
        )
        owner_connection.execute(sql.SQL("ALTER ROLE {} NOINHERIT").format(sql.Identifier(name)))
        attributes = owner_connection.execute(
            "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolinherit,"
            "rolcanlogin FROM pg_roles WHERE rolname=%s",
            (name,),
        ).fetchone()
        if attributes != (False, False, False, False, False, False, True):
            raise ValueError("Entra worker has unexpected role attributes")
        memberships = owner_connection.execute(
            "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member "
            "WHERE r.rolname=%s",
            (name,),
        ).fetchone()[0]
        if memberships:
            raise ValueError("Entra worker must not inherit or assume another role")
    # Roles must be committed before the separate ledger connection can grant
    # them privileges. A partial bootstrap is an explicit owner recovery task.
    owner_connection.commit()
    # Keep schema identical to Admission.initialize without constructing a worker
    # credential or accidentally using an owner connection for ordinary work.
    ledger_connection.execute(
        "CREATE TABLE IF NOT EXISTS resource_scope (scope TEXT PRIMARY KEY, revision TEXT NOT NULL)"
    )
    ledger_connection.execute(
        "CREATE TABLE IF NOT EXISTS resource_attempt (id TEXT PRIMARY KEY, scope TEXT NOT NULL, "
        "class TEXT NOT NULL, day TEXT NOT NULL, expires DOUBLE PRECISION NOT NULL, "
        "cpu INTEGER NOT NULL, memory INTEGER NOT NULL, cpu_seconds BIGINT NOT NULL, "
        "memory_seconds BIGINT NOT NULL, status TEXT NOT NULL, labels TEXT NOT NULL)"
    )
    ledger_connection.execute(
        "CREATE INDEX IF NOT EXISTS resource_attempt_scope ON resource_attempt(scope,day)"
    )
    for worker in workers.values():
        grant_privileges(ledger_connection, "admission", database, worker["name"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--ca-bundle", type=Path, required=True)
    args = parser.parse_args()
    try:
        import psycopg
        from azure.identity import DefaultAzureCredential

        contract = json.loads(args.contract.read_text())
        if contract["schema_version"] != 1 or contract["environment"] not in {
            "dev",
            "stage",
            "prod",
        }:
            raise ValueError
        if not re.fullmatch(r"[a-z0-9-]+\.postgres\.database\.azure\.com", contract["host"]):
            raise ValueError
        with DefaultAzureCredential(exclude_interactive_browser_credential=True) as credential:
            token = credential.get_token("https://ossrdbms-aad.database.windows.net/.default").token
            options = dict(
                host=contract["host"],
                user=contract["owner"],
                password=token,
                sslmode="verify-full",
                sslrootcert=str(args.ca_bundle),
                connect_timeout=10,
                options="-c statement_timeout=30000 -c lock_timeout=5000",
            )
            # Entra roles are cluster scoped and must be created in postgres.
            with (
                psycopg.connect(dbname="postgres", **options) as owner,
                psycopg.connect(dbname=contract["database"], **options) as ledger,
            ):
                initialize(owner, ledger, contract["workers"], contract["database"])
        print(json.dumps({"schema_version": 1, "result": "pass", "credentials_recorded": False}))
    except Exception as error:
        raise SystemExit("AZURE_ADMISSION_INITIALIZATION_FAILED:" + type(error).__name__) from None


if __name__ == "__main__":
    main()
