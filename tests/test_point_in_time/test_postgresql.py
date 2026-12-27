"""Real read-only PostgreSQL execution of the approved temporal data contract."""

import json
import os
import sqlite3
import uuid
from datetime import UTC, date, datetime

import pytest

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.models import MANIFEST_TYPES
from jobs.common.point_in_time.fixture import DAY
from jobs.common.research.api import prepare
from jobs.common.research.project import source_contract
from jobs.common.research.runner import evaluate


@pytest.mark.skipif(
    not os.getenv("JARVIS_TEST_POSTGRES_PORT"), reason="explicit PostgreSQL test service required"
)
def test_real_postgresql_temporal_versions_and_readonly_boundary(study, monkeypatch):
    import psycopg
    from psycopg import sql

    project, env = study
    original = json.loads(env["RP_ANALYSIS_CONFIG"])
    policy = AnalysisPolicy.model_validate(original)
    identifier = "pit_" + uuid.uuid4().hex[:12]
    reader = identifier + "_reader"
    port = int(os.environ["JARVIS_TEST_POSTGRES_PORT"])
    admin = psycopg.connect(
        host="127.0.0.1",
        port=port,
        dbname="jarvis_test",
        user="postgres",
        password="jarvis-test-only",
        autocommit=True,
    )
    types = {
        "string": "TEXT",
        "float64": "DOUBLE PRECISION",
        "int64": "BIGINT",
        "bool": "BOOLEAN",
        "date": "DATE",
        "timestamp": "TIMESTAMPTZ",
    }
    try:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(identifier)))
        admin.execute(
            sql.SQL(
                "CREATE ROLE {} LOGIN PASSWORD 'jarvis-test-only' "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE"
            ).format(sql.Identifier(reader))
        )
        with sqlite3.connect(policy.data.sources["market"].path) as source:
            source.row_factory = sqlite3.Row
            for name, mapping in policy.data.datasets.items():
                fields = {key: field.dtype for key, field in mapping.columns.items()}
                if name == "publications":
                    assert fields == MANIFEST_TYPES
                qualified = sql.SQL("{}.{}").format(
                    sql.Identifier(identifier), sql.Identifier(mapping.table)
                )
                admin.execute(
                    sql.SQL("CREATE TABLE {} ({})").format(
                        qualified,
                        sql.SQL(",").join(
                            sql.SQL("{} {}").format(sql.Identifier(key), sql.SQL(types[kind]))
                            for key, kind in fields.items()
                        ),
                    )
                )
                records = source.execute('SELECT * FROM "' + mapping.table + '"').fetchall()
                for row in records:
                    values = []
                    for key, kind in fields.items():
                        value = row[key]
                        if value is not None:
                            if kind == "timestamp":
                                value = datetime.fromisoformat(value)
                            elif kind == "date":
                                value = date.fromisoformat(value)
                            elif kind == "bool":
                                value = bool(value)
                        values.append(value)
                    admin.execute(
                        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                            qualified,
                            sql.SQL(",").join(map(sql.Identifier, fields)),
                            sql.SQL(",").join(sql.Placeholder() for _ in fields),
                        ),
                        values,
                    )
        admin.execute(
            sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                sql.Identifier(identifier), sql.Identifier(reader)
            )
        )
        admin.execute(
            sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(
                sql.Identifier(identifier), sql.Identifier(reader)
            )
        )
        for mapping in original["data"]["datasets"].values():
            mapping["namespace"] = identifier
        original["data"]["sources"]["market"] = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": port,
            "database": "jarvis_test",
            "user": reader,
            "sslmode": "disable",
            "credential_env": "PIT_TEST_DB_AUTH",
        }
        monkeypatch.setenv("PIT_TEST_DB_AUTH", '{"password":"jarvis-test-only"}')
        monkeypatch.setenv("RP_ANALYSIS_CONFIG", json.dumps(original))
        request = prepare(project, DAY, image_digest="sha256:" + "b" * 64)
        assert evaluate(request, project, source_contract(project))["mean_close"] == 70
        corrected = prepare(
            project,
            DAY,
            image_digest="sha256:" + "b" * 64,
            known_at=datetime(2026, 12, 1, 13, tzinfo=UTC),
            mode="restatement",
        )
        assert evaluate(corrected, project, source_contract(project))["mean_close"] == 72
        with (
            psycopg.connect(
                host="127.0.0.1",
                port=port,
                dbname="jarvis_test",
                user=reader,
                password="jarvis-test-only",
                autocommit=True,
            ) as denied,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            denied.execute(sql.SQL("DELETE FROM {}.prices").format(sql.Identifier(identifier)))
    finally:
        admin.execute(
            sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(identifier))
        )
        admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(reader)))
        admin.close()
