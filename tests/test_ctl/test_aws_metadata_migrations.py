"""Exercise the locked Airflow graph with the actual metadata-writer grants."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid

import psycopg
import pytest
from psycopg import sql

from ctl.aws_sql import grant_runtime


def test_metadata_migration_resumes_after_missing_temporary_permission(tmp_path):
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires disposable PostgreSQL")
    suffix = uuid.uuid4().hex
    owner, database, writer = (prefix + suffix for prefix in ("owner_", "metadata_", "writer_"))
    arguments = {
        "host": "127.0.0.1",
        "port": int(port),
        "dbname": "jarvis_test",
        "user": "postgres",
        "password": "jarvis-test-only",
        "sslmode": "disable",
    }
    # Keep this graph execution isolated from workstation/cloud configuration.
    env = {
        key: value
        for key, value in os.environ.items()
        if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "VIRTUAL_ENV", "PYTHONPATH"}
    }
    env.update(
        AIRFLOW_HOME=str(tmp_path / "airflow"),
        AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=(
            f"postgresql+psycopg2://{writer}:test-only@127.0.0.1:{port}/{database}"
        ),
        AIRFLOW__CORE__LOAD_EXAMPLES="False",
        AIRFLOW__SECRETS__BACKEND="",
        AIRFLOW__METRICS__OTEL_ON="False",
        AIRFLOW__METRICS__STATSD_ON="False",
        AWS_EC2_METADATA_DISABLED="true",
        AWS_CONFIG_FILE=os.devnull,
        AWS_SHARED_CREDENTIALS_FILE=os.devnull,
    )
    command = [sys.executable, "-m", "airflow", "db", "migrate", "--use-migration-files"]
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
                with psycopg.connect(
                    **{**arguments, "dbname": database, "user": owner, "password": "test-only"}
                ) as connection:
                    assert connection.execute(
                        "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
                    ).fetchone() == (False,)
                    grant_runtime(connection, "metadata", database, writer, "test-only")
                    # Reproduce the previous grant set, including PUBLIC revoke.
                    connection.execute(
                        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM {}").format(
                            sql.Identifier(database), sql.Identifier(writer)
                        )
                    )
                failed = subprocess.run(
                    command, env=env, capture_output=True, text=True, timeout=180, check=False
                )
                (tmp_path / "migration-without-temp.log").write_text(failed.stdout + failed.stderr)
                assert failed.returncode != 0
                assert (
                    "permission denied to create temporary tables" in failed.stdout + failed.stderr
                )
                # Resume the same database and user; no reset or broader owner
                # privilege masks the native failure.
                with psycopg.connect(
                    **{**arguments, "dbname": database, "user": owner, "password": "test-only"}
                ) as connection:
                    grant_runtime(connection, "metadata", database, writer, "test-only")
                resumed = subprocess.run(
                    command, env=env, capture_output=True, text=True, timeout=180, check=False
                )
                (tmp_path / "migration-with-temp.log").write_text(resumed.stdout + resumed.stderr)
                assert resumed.returncode == 0, (
                    "locked migration graph failed; inspect private test log"
                )
                checked = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "airflow",
                        "db",
                        "check-migrations",
                        "--migration-wait-timeout",
                        "1",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                assert checked.returncode == 0
            finally:
                root.execute(
                    sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
                )
        finally:
            root.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(writer)))
            root.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(owner)))
