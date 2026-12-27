from __future__ import annotations

import json
import os
import uuid
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from psycopg import sql

from ctl.aws_sql import _prepare, _publish, grant_runtime, initialize, initialize_runtime_role
from jobs.common.data_access.models import Source
from jobs.common.resources import Admission, AdmissionConfig


def test_pending_credential_is_reused_without_rotation_or_republication():
    class NotFound(Exception):
        response = {"Error": {"Code": "ResourceNotFoundException"}}

    class Secrets:
        def get_secret_value(self, *, SecretId, VersionStage):
            if VersionStage == "AWSCURRENT":
                raise NotFound()
            return {"SecretString": "private-existing", "VersionId": "same-version"}

        def put_secret_value(self, **kwargs):
            raise AssertionError("must reuse a pending credential after interrupted initialization")

    assert _prepare(Secrets(), "reference", "new-value") == (
        "private-existing",
        "same-version",
        True,
    )


def test_access_denial_is_not_treated_as_an_empty_secret():
    class Denied(Exception):
        response = {"Error": {"Code": "AccessDeniedException"}}

    class Secrets:
        def get_secret_value(self, **kwargs):
            raise Denied()

    with pytest.raises(Denied):
        _prepare(Secrets(), "reference", "new-value")


def test_first_credential_stays_in_memory_until_sql_commits():
    class NotFound(Exception):
        response = {"Error": {"Code": "ResourceNotFoundException"}}

    class Secrets:
        def __init__(self):
            self.versions = {}

        def get_secret_value(self, **kwargs):
            raise NotFound()

        def describe_secret(self, **kwargs):
            return {"VersionIdsToStages": self.versions}

        def put_secret_value(self, **kwargs):
            self.versions[kwargs["ClientRequestToken"]] = kwargs["VersionStages"]

    client = Secrets()
    value, version, pending = _prepare(client, "reference", "test-only")
    assert pending and not client.versions
    # Publishing is a separate operation, invoked by initialize only after its
    # SQL transaction commits. AWS's first-version auto-current is then safe.
    _publish(client, "reference", value, version)
    assert client.versions == {version: ["AWSCURRENT"]}


def test_interrupted_first_version_is_reconciled_before_pending_label_is_cleared():
    class Secrets:
        stages = ["AWSCURRENT", "AWSPENDING"]

        def get_secret_value(self, **kwargs):
            return {
                "SecretString": "test-only",
                "VersionId": "same-version",
                "VersionStages": list(self.stages),
            }

        def describe_secret(self, **kwargs):
            return {"VersionIdsToStages": {"same-version": list(self.stages)}}

        def put_secret_value(self, **kwargs):
            raise AssertionError("must not rotate an interrupted credential")

        def update_secret_version_stage(self, **kwargs):
            assert kwargs == {
                "SecretId": "reference",
                "VersionStage": "AWSPENDING",
                "RemoveFromVersionId": "same-version",
            }
            self.stages.remove("AWSPENDING")

    client = Secrets()
    assert _prepare(client, "reference", "unused") == ("test-only", "same-version", True)
    _publish(client, "reference", "test-only", "same-version")
    assert client.stages == ["AWSCURRENT"]
    assert _prepare(client, "reference", "unused") == ("test-only", "same-version", False)


def test_concurrent_secret_replacement_is_rejected_without_overwrite():
    class Secrets:
        def describe_secret(self, **kwargs):
            return {"VersionIdsToStages": {"unexpected-version": ["AWSCURRENT"]}}

        def put_secret_value(self, **kwargs):
            raise AssertionError("must not overwrite another initializer")

    with pytest.raises(RuntimeError, match="secret changed"):
        _publish(Secrets(), "reference", "test-only", "prepared-version")


def test_initializer_refuses_non_staging_database_before_any_sdk_call():
    contract = {"region": "us-east-1", "database": "production"}
    with pytest.raises(ValueError, match="dedicated staging"):
        initialize(contract, "admission", "123456789012", None)


@pytest.mark.parametrize(
    "port,ca", [(0, None), (65536, None), (True, None), (15432, "relative.pem")]
)
def test_invalid_operator_transport_is_rejected_before_credential_access(port, ca):
    with pytest.raises(ValueError, match="operator transport"):
        initialize(
            {}, "metadata", "123456789012", None, operator_port=port, operator_sslrootcert=ca
        )


def test_forwarded_owner_connection_preserves_runtime_tls_hostname_port_and_ca(
    tmp_path, monkeypatch
):
    import ctl.aws_sql as bootstrap

    account = "123456789012"
    prefix = f"arn:aws:secretsmanager:us-east-1:{account}:secret:"
    contract = {
        "region": "us-east-1",
        "database": "airflow",
        "writer": "airflow",
        "owner": "airflow_owner",
        "host": "jarvis-stage-airflow.fixture.us-east-1.rds.amazonaws.com",
        "sslmode": "verify-full",
        "sslrootcert": "/etc/jarvis/trust/aws-rds-us-east-1.crt",
        "master_secret_arn": prefix + "managed-owner-ABC123",
        "runtime_secrets": {
            name: prefix + "jarvis-stage/airflow-config/" + name + "-ABC123"
            for name in ("sql_alchemy_conn", "fernet_key", "jwt_secret", "ui_passwords")
        },
    }
    ca = tmp_path / "operator-ca.pem"
    ca.write_text("operator test CA fixture")
    published = {}
    connected = []
    committed = []

    class NotFound(Exception):
        response = {"Error": {"Code": "ResourceNotFoundException"}}

    class Client:
        def get_caller_identity(self):
            return {"Account": account, "Arn": f"arn:aws:iam::{account}:user/operator"}

        def describe_db_instances(self, **kwargs):
            return {
                "DBInstances": [
                    {
                        "Endpoint": {"Address": contract["host"], "Port": 5432},
                        "DBName": "airflow",
                        "PubliclyAccessible": False,
                        "StorageEncrypted": True,
                        "DBInstanceStatus": "available",
                        "MasterUsername": "airflow_owner",
                        "MasterUserSecret": {"SecretArn": contract["master_secret_arn"]},
                    }
                ]
            }

        def get_secret_value(self, **kwargs):
            if kwargs["SecretId"] == contract["master_secret_arn"]:
                return {
                    "SecretString": json.dumps(
                        {"username": "airflow_owner", "password": "test-only"}
                    )
                }
            raise NotFound()

        def describe_secret(self, **kwargs):
            return {"VersionIdsToStages": {}}

        def put_secret_value(self, **kwargs):
            assert committed, "First credential cannot be published before SQL commits"
            published[kwargs["SecretId"]] = kwargs["SecretString"]
            return {"VersionStages": ["AWSCURRENT", "AWSPENDING"]}

        def update_secret_version_prepare(self, **kwargs):
            pass

        def client(self, *args, **kwargs):
            return self

    class Store:
        def __init__(self, source, env):
            connected.append(source)
            self.connection = self

        def commit(self):
            committed.append(True)

        def close(self):
            pass

    monkeypatch.setattr(bootstrap, "StateStore", Store)
    monkeypatch.setattr(bootstrap, "grant_runtime", lambda *args: None)
    initialize(
        contract, "metadata", account, Client(), operator_port=15432, operator_sslrootcert=str(ca)
    )
    assert connected[0].host == contract["host"] and connected[0].sslmode == "verify-full"
    assert connected[0].port == 15432 and connected[0].sslrootcert == str(ca)
    runtime = urlsplit(published[contract["runtime_secrets"]["sql_alchemy_conn"]])
    assert runtime.hostname == contract["host"] and runtime.port == 5432
    assert parse_qs(runtime.query) == {
        "sslmode": ["verify-full"],
        "sslrootcert": [contract["sslrootcert"]],
    }


def test_real_postgres_writer_cannot_create_schema_delete_attempts_or_refund_quota():
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires disposable PostgreSQL")
    database = "ledger_probe_" + uuid.uuid4().hex
    root = psycopg.connect(
        host="127.0.0.1",
        port=int(port),
        dbname="postgres",
        user="postgres",
        password="jarvis-test-only",
        autocommit=True,
    )
    root.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    source = Source(
        plugin="postgresql",
        host="127.0.0.1",
        port=int(port),
        database=database,
        user="postgres",
        sslmode="disable",
        credential_env="JARVIS_SQL_TEST_PASSWORD",
    )
    owner_env = {"JARVIS_SQL_TEST_PASSWORD": '{"password":"jarvis-test-only"}'}
    ledger = Admission(AdmissionConfig(state=source), owner_env)
    writer = "test_writer_" + uuid.uuid4().hex
    try:
        ledger.initialize()
        grant_runtime(ledger.store.connection, "admission", database, writer, "test-only")
        ledger.store.connection.commit()
        with psycopg.connect(
            host="127.0.0.1",
            port=int(port),
            dbname=database,
            user=writer,
            password="test-only",
            sslmode="disable",
        ) as connection:
            for statement in [
                "CREATE TABLE forbidden_probe(id INT)",
                "DELETE FROM resource_attempt",
                "UPDATE resource_attempt SET cpu_seconds=0",
                "UPDATE resource_attempt SET memory_seconds=0",
            ]:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
                connection.rollback()
            assert (
                connection.execute("SELECT count(*) FROM resource_attempt").fetchone() is not None
            )
            connection.execute("UPDATE resource_attempt SET status='failed' WHERE FALSE")
    finally:
        ledger.store.connection.rollback()
        ledger.store.connection.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(writer)))
        ledger.store.connection.execute(
            sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(writer))
        )
        ledger.store.connection.commit()
        ledger.close()
        root.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
        root.close()


@pytest.mark.parametrize("kind", ["admission", "metadata"])
def test_non_superuser_database_owner_initializes_runtime_role(kind):
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires disposable PostgreSQL")
    suffix = uuid.uuid4().hex
    owner, database, writer = (prefix + suffix for prefix in ("owner_", "database_", "writer_"))
    arguments = {
        "host": "127.0.0.1",
        "port": int(port),
        "dbname": "jarvis_test",
        "user": "postgres",
        "password": "jarvis-test-only",
        "sslmode": "disable",
    }
    with psycopg.connect(**arguments, autocommit=True) as root:
        root.execute(
            sql.SQL("CREATE ROLE {} LOGIN CREATEROLE CREATEDB PASSWORD 'test-only'").format(
                sql.Identifier(owner)
            )
        )
        try:
            root.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier(database), sql.Identifier(owner)
                )
            )
            try:
                source = Source(
                    plugin="postgresql",
                    host="127.0.0.1",
                    port=int(port),
                    database=database,
                    user=owner,
                    sslmode="disable",
                    credential_env="TEST_OWNER",
                )
                ledger = Admission(
                    AdmissionConfig(state=source), {"TEST_OWNER": '{"password":"test-only"}'}
                )
                try:
                    assert ledger.store.connection.execute(
                        "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
                    ).fetchone() == (False,)
                    ledger.store.connection.commit()
                    ledger.initialize()
                    grant_runtime(ledger.store.connection, kind, database, writer, "test-only")
                    ledger.store.connection.commit()
                    # Repeat with the same ordinary role; no administrative
                    # memberships or capability changes are introduced.
                    grant_runtime(ledger.store.connection, kind, database, writer, "test-only")
                    ledger.store.connection.commit()
                finally:
                    ledger.close()
                with psycopg.connect(
                    **{**arguments, "dbname": database, "user": writer, "password": "test-only"}
                ) as connection:
                    assert connection.execute(
                        "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,"
                        "rolbypassrls,rolinherit,rolcanlogin FROM pg_roles "
                        "WHERE rolname=current_user"
                    ).fetchone() == (False, False, False, False, False, False, True)
                    connection.commit()
                    if kind == "metadata":
                        connection.execute("CREATE TABLE migration_probe(value INTEGER)")
                        connection.execute("CREATE TEMP TABLE migration_temp_probe(value INTEGER)")
                        assert connection.execute(
                            "SELECT has_database_privilege("
                            "current_user,current_database(),'CREATE')"
                        ).fetchone() == (False,)
                    else:
                        for statement in [
                            "CREATE TABLE forbidden_probe(value INTEGER)",
                            "CREATE TEMP TABLE forbidden_temp_probe(value INTEGER)",
                            "DELETE FROM resource_attempt",
                            "UPDATE resource_attempt SET cpu_seconds=0",
                            "UPDATE resource_attempt SET memory_seconds=0",
                        ]:
                            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                                connection.execute(statement)
                            connection.rollback()
            finally:
                root.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
                )
        finally:
            root.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(writer)))
            root.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(owner)))


@pytest.mark.parametrize(
    "attribute", ["SUPERUSER", "CREATEDB", "CREATEROLE", "REPLICATION", "BYPASSRLS"]
)
def test_privileged_existing_runtime_role_is_rejected_without_repair(attribute):
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires disposable PostgreSQL")
    writer = "privileged_" + uuid.uuid4().hex
    with psycopg.connect(
        host="127.0.0.1",
        port=int(port),
        dbname="jarvis_test",
        user="postgres",
        password="jarvis-test-only",
        sslmode="disable",
    ) as connection:
        try:
            connection.execute(
                sql.SQL("CREATE ROLE {} {}").format(sql.Identifier(writer), sql.SQL(attribute))
            )
            with pytest.raises(RuntimeError, match="administrative attributes"):
                initialize_runtime_role(connection, writer, "test-only")
        finally:
            connection.rollback()


def test_runtime_role_with_assumable_membership_is_rejected():
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires disposable PostgreSQL")
    writer, target = (prefix + uuid.uuid4().hex for prefix in ("writer_", "target_"))
    with psycopg.connect(
        host="127.0.0.1",
        port=int(port),
        dbname="jarvis_test",
        user="postgres",
        password="jarvis-test-only",
        sslmode="disable",
    ) as connection:
        try:
            for role in (writer, target):
                connection.execute(sql.SQL("CREATE ROLE {}").format(sql.Identifier(role)))
            connection.execute(
                sql.SQL("GRANT {} TO {}").format(sql.Identifier(target), sql.Identifier(writer))
            )
            with pytest.raises(RuntimeError, match="inherited or assumable"):
                initialize_runtime_role(connection, writer, "test-only")
        finally:
            connection.rollback()
