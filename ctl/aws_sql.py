"""Explicit staging SQL bootstrap; credential values stay in memory/Secrets Manager."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from psycopg import sql

from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.resources import Admission, AdmissionConfig


def initialize_runtime_role(connection: Any, writer: str, password: str) -> None:
    """Create an ordinary login without requiring a PostgreSQL superuser owner."""
    # Let libpq prepare the standard server verifier so credential DDL does not
    # contain the plaintext password. Database audit output still stays private.
    verifier = connection.pgconn.encrypt_password(
        password.encode(), writer.encode(), b"scram-sha-256"
    ).decode()
    if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (writer,)).fetchone():
        connection.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(writer)))
    privileged = connection.execute(
        "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls "
        "FROM pg_roles WHERE rolname=%s",
        (writer,),
    ).fetchone()
    if not privileged or any(privileged):
        raise RuntimeError("runtime role must not have administrative attributes")
    memberships = connection.execute(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member "
        "WHERE r.rolname=%s",
        (writer,),
    ).fetchone()[0]
    if memberships:
        raise RuntimeError("runtime writer must not have inherited or assumable roles")
    # RDS owners have CREATEROLE, not PostgreSQL superuser. Even setting the
    # negative NOSUPERUSER/NOREPLICATION flags can be forbidden there. New roles
    # default to neither capability; verify all attributes before and after the
    # permitted login update, and reject any unexpectedly privileged role.
    connection.execute(
        sql.SQL("ALTER ROLE {} LOGIN NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}").format(
            sql.Identifier(writer), sql.Literal(verifier)
        )
    )
    actual = connection.execute(
        "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolinherit,"
        "rolcanlogin FROM pg_roles WHERE rolname=%s",
        (writer,),
    ).fetchone()
    if actual != (False, False, False, False, False, False, True):
        raise RuntimeError("runtime role attributes do not match the least-privilege contract")


def grant_runtime(connection: Any, kind: str, database: str, writer: str, password: str) -> None:
    """Grant a migration writer or a ledger writer without quota-refund privileges."""
    initialize_runtime_role(connection, writer, password)
    grant_privileges(connection, kind, database, writer)


def grant_privileges(connection: Any, kind: str, database: str, writer: str) -> None:
    """Grant database privileges after provider-specific identity initialization."""
    connection.execute(
        sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
    )
    connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    connection.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(database), sql.Identifier(writer)
        )
    )
    connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(writer)))
    if kind == "admission":
        for table, privileges in [
            ("resource_scope", "SELECT,INSERT,UPDATE"),
            ("resource_attempt", "SELECT,INSERT,UPDATE(status)"),
        ]:
            connection.execute(
                sql.SQL("GRANT {} ON TABLE public.{} TO {}").format(
                    sql.SQL(privileges), sql.Identifier(table), sql.Identifier(writer)
                )
            )
    elif kind == "metadata":
        connection.execute(
            sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(database), sql.Identifier(writer)
            )
        )
        connection.execute(
            sql.SQL("GRANT CREATE ON SCHEMA public TO {}").format(sql.Identifier(writer))
        )
    else:
        raise ValueError("unsupported SQL bootstrap kind")
    if kind == "admission":
        denied = connection.execute(
            "SELECT has_table_privilege(%s,'public.resource_attempt','DELETE'), "
            "has_column_privilege(%s,'public.resource_attempt','cpu_seconds','UPDATE'), "
            "has_column_privilege(%s,'public.resource_attempt','memory_seconds','UPDATE'), "
            "has_schema_privilege(%s,'public','CREATE')",
            (writer, writer, writer, writer),
        ).fetchone()
        if any(denied):
            raise RuntimeError("admission writer has schema or quota-refund privileges")


def _value(client: Any, arn: str, stage: str) -> dict[str, Any] | None:
    try:
        return client.get_secret_value(SecretId=arn, VersionStage=stage)
    except Exception as error:
        if (
            getattr(error, "response", {}).get("Error", {}).get("Code")
            == "ResourceNotFoundException"
        ):
            return None
        raise


def _prepare(client: Any, arn: str, initial: str) -> tuple[str, str, bool]:
    """Reuse a version, or prepare a first credential only in operator memory."""
    for stage in ("AWSCURRENT", "AWSPENDING"):
        result = _value(client, arn, stage)
        if result:
            pending = stage == "AWSPENDING" or "AWSPENDING" in result.get("VersionStages", [])
            return result["SecretString"], result["VersionId"], pending
    # AWS automatically makes a first version AWSCURRENT, even if AWSPENDING
    # was requested. Do not write any first version before its SQL commit.
    return initial, str(uuid.uuid4()), True


def _publish(client: Any, arn: str, value: str, version: str) -> None:
    """Publish a prepared credential after commit; reject concurrent replacement."""
    versions = client.describe_secret(SecretId=arn).get("VersionIdsToStages", {})
    if version not in versions:
        if versions:
            raise RuntimeError("secret changed while SQL initialization was committing")
        client.put_secret_value(
            SecretId=arn,
            ClientRequestToken=version,
            SecretString=value,
            VersionStages=["AWSCURRENT"],
        )
        return
    current = [identifier for identifier, stages in versions.items() if "AWSCURRENT" in stages]
    if current and current != [version]:
        raise RuntimeError("secret changed while SQL initialization was committing")
    if not current:
        client.update_secret_version_stage(
            SecretId=arn, VersionStage="AWSCURRENT", MoveToVersionId=version
        )
    if "AWSPENDING" in versions[version]:
        client.update_secret_version_stage(
            SecretId=arn, VersionStage="AWSPENDING", RemoveFromVersionId=version
        )


def initialize(
    contract: dict[str, Any],
    kind: str,
    account: str,
    session: Any,
    *,
    operator_port: int = 5432,
    operator_sslrootcert: str | None = None,
) -> dict[str, Any]:
    # These affect only the operator's libpq connection. A local SSM forward may
    # use PGHOSTADDR=127.0.0.1 while host remains the verified RDS TLS hostname.
    if (
        isinstance(operator_port, bool)
        or not isinstance(operator_port, int)
        or not 1 <= operator_port <= 65535
        or (
            operator_sslrootcert is not None
            and (
                not Path(operator_sslrootcert).is_absolute()
                or not Path(operator_sslrootcert).is_file()
            )
        )
    ):
        raise ValueError("invalid operator transport binding")
    if not re.fullmatch(r"[0-9]{12}", account) or kind not in {"admission", "metadata"}:
        raise ValueError("invalid staging SQL scope")
    database = "admission" if kind == "admission" else "airflow"
    writer = "admission_writer" if kind == "admission" else "airflow"
    identifier = f"jarvis-stage-{database}"
    region = contract["region"]
    prefix = f"arn:aws:secretsmanager:{region}:{account}:secret:"
    if (
        contract["database"] != database
        or contract["writer"] != writer
        or contract["owner"] != f"{database}_owner"
        or contract["sslmode"] != "verify-full"
        or not contract["sslrootcert"].startswith("/")
        or ".." in contract["sslrootcert"]
        or not contract["host"].startswith(identifier + ".")
        or not contract["host"].endswith(f".{region}.rds.amazonaws.com")
        or not contract["master_secret_arn"].startswith(prefix)
    ):
        raise ValueError("SQL contract is outside the dedicated staging boundary")
    identity = session.client("sts", region_name=region).get_caller_identity()
    if identity["Account"] != account or identity["Arn"].endswith(":root"):
        raise ValueError("SQL initialization requires the accepted non-root account operator")
    instance = session.client("rds", region_name=region).describe_db_instances(
        DBInstanceIdentifier=identifier
    )["DBInstances"][0]
    if (
        instance["Endpoint"]["Address"] != contract["host"]
        or instance["Endpoint"]["Port"] != 5432
        or instance["DBName"] != database
        or instance["PubliclyAccessible"]
        or not instance["StorageEncrypted"]
        or instance["DBInstanceStatus"] != "available"
        or instance["MasterUserSecret"]["SecretArn"] != contract["master_secret_arn"]
        or instance["MasterUsername"] != contract["owner"]
    ):
        raise ValueError("native database does not match the reviewed SQL contract")
    client = session.client("secretsmanager", region_name=region)
    master = json.loads(
        client.get_secret_value(SecretId=contract["master_secret_arn"])["SecretString"]
    )
    if master["username"] != contract["owner"] or not isinstance(master["password"], str):
        raise ValueError("unexpected managed owner credential")
    targets = (
        {"password": contract["writer_secret_arn"]}
        if kind == "admission"
        else contract["runtime_secrets"]
    )
    expected = (
        {"password"}
        if kind == "admission"
        else {"sql_alchemy_conn", "fernet_key", "jwt_secret", "ui_passwords"}
    )
    if set(targets) != expected or any(
        not re.fullmatch(
            re.escape(
                prefix
                + "jarvis-stage/"
                + ("admission-writer" if kind == "admission" else f"airflow-config/{name}")
            )
            + r"-[A-Za-z0-9]{6}",
            arn,
        )
        for name, arn in targets.items()
    ):
        raise ValueError("runtime secret targets are outside staging")
    password = secrets.token_urlsafe(32)
    initial = (
        json.dumps({"password": password})
        if kind == "admission"
        else f"postgresql+psycopg2://airflow:{password}@{contract['host']}:5432/airflow"
        f"?sslmode=verify-full&sslrootcert={quote(contract['sslrootcert'], safe='')}"
    )
    key = "password" if kind == "admission" else "sql_alchemy_conn"
    value, version, pending = _prepare(client, targets[key], initial)
    if kind == "admission":
        credential = json.loads(value)
        if set(credential) != {"password"}:
            raise ValueError("unexpected writer credential")
        password = credential["password"]
    else:
        parsed = urlsplit(value)
        query = parse_qs(parsed.query)
        if (
            parsed.scheme != "postgresql+psycopg2"
            or parsed.hostname != contract["host"]
            or parsed.username != writer
            or parsed.path != "/airflow"
            or parsed.port != 5432
            or query.get("sslmode") != ["verify-full"]
            or query.get("sslrootcert") != [contract["sslrootcert"]]
        ):
            raise ValueError("unexpected metadata connection target")
        password = unquote(parsed.password or "")
    if not isinstance(password, str) or not password:
        raise ValueError("missing runtime credential")
    source = Source(
        plugin="postgresql",
        host=contract["host"],
        port=operator_port,
        database=database,
        user=contract["owner"],
        sslmode="verify-full",
        sslrootcert=operator_sslrootcert or contract["sslrootcert"],
        credential_env="JARVIS_SQL_OWNER",
    )
    owner_env = {
        "RP_ENV": "stage",
        "JARVIS_SQL_OWNER": json.dumps({"password": master["password"]}),
    }
    store = StateStore(source, owner_env)
    try:
        if kind == "admission":
            ledger = Admission(AdmissionConfig(state=source), owner_env)
            try:
                ledger.initialize()
            finally:
                ledger.close()
        grant_runtime(store.connection, kind, database, writer, password)
        store.connection.commit()
    finally:
        store.close()
    if pending:
        _publish(client, targets[key], value, version)
    if kind == "metadata":
        initial_values = {
            "fernet_key": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            "jwt_secret": secrets.token_urlsafe(48),
            "ui_passwords": json.dumps({"admin": secrets.token_urlsafe(32)}),
        }
        for name, initial_value in initial_values.items():
            value, version, pending = _prepare(client, targets[name], initial_value)
            if pending:
                _publish(client, targets[name], value, version)
    return {
        "schema_version": 1,
        "environment": "stage",
        "account_id": account,
        "kind": kind,
        "database_identifier": identifier,
        "writer": writer,
        "result": "pass",
        "credential_values_recorded": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--kind", choices=["admission", "metadata"], required=True)
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--operator-port", type=int, default=5432)
    parser.add_argument("--operator-ca-bundle", type=Path)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    try:
        import boto3

        result = initialize(
            json.loads(args.contract.read_text()),
            args.kind,
            args.account_id,
            boto3.Session(profile_name=args.profile),
            operator_port=args.operator_port,
            operator_sslrootcert=(
                str(args.operator_ca_bundle) if args.operator_ca_bundle else None
            ),
        )
        fd = os.open(args.receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(result, stream, sort_keys=True)
    except Exception as error:
        # SDK/database exception strings may contain credential-bearing context.
        raise SystemExit(f"AWS_SQL_INITIALIZATION_FAILED:{type(error).__name__}") from None


if __name__ == "__main__":
    main()
