from __future__ import annotations

import json
import os
import uuid
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from psycopg import sql

from ctl.aws_sql import _stage, grant_runtime, initialize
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

    assert _stage(Secrets(), "reference", "new-value") == ("private-existing", "same-version", True)


def test_access_denial_is_not_treated_as_an_empty_secret():
    class Denied(Exception):
        response = {"Error": {"Code": "AccessDeniedException"}}

    class Secrets:
        def get_secret_value(self, **kwargs):
            raise Denied()

    with pytest.raises(Denied):
        _stage(Secrets(), "reference", "new-value")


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

        def put_secret_value(self, **kwargs):
            published[kwargs["SecretId"]] = kwargs["SecretString"]

        def update_secret_version_stage(self, **kwargs):
            pass

        def client(self, *args, **kwargs):
            return self

    class Store:
        def __init__(self, source, env):
            connected.append(source)
            self.connection = self

        def commit(self):
            pass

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
    source = Source(
        plugin="postgresql",
        host="127.0.0.1",
        port=int(port),
        database="jarvis_test",
        user="postgres",
        sslmode="disable",
        credential_env="JARVIS_SQL_TEST_PASSWORD",
    )
    owner_env = {"JARVIS_SQL_TEST_PASSWORD": '{"password":"jarvis-test-only"}'}
    ledger = Admission(AdmissionConfig(state=source), owner_env)
    writer = "test_writer_" + uuid.uuid4().hex
    try:
        ledger.initialize()
        grant_runtime(ledger.store.connection, "admission", "jarvis_test", writer, "test-only")
        ledger.store.connection.commit()
        with psycopg.connect(
            host="127.0.0.1",
            port=int(port),
            dbname="jarvis_test",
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
