"""Owned PostgreSQL authority with distinct individual/source/audit identities."""

import hashlib
import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from jobs.common.analysis import AnalysisPolicy, QueryAudit
from jobs.common.data_access.models import Source
from tests.test_data_access.test_derived_jobs import derived_database as derived_database


@pytest.fixture
def governed_native(derived_database, monkeypatch, tmp_path):
    _, _, execute, source_admin = derived_database
    data = json.loads(os.environ["RP_DATA_ACCESS_CONFIG"])
    original = data["sources"]["source"]
    if original["plugin"] != "postgresql":
        pytest.skip("native individual authority requires PostgreSQL")
    suffix = uuid.uuid4().hex[:12]
    database = "rex004_" + suffix
    roles = {
        name: name + "_" + suffix
        for name in (
            "alice",
            "bob",
            "reader_alice",
            "reader_bob",
            "auditor",
            "auditor_alice",
            "auditor_bob",
            "ops",
            "observer_alice",
            "observer_bob",
            "maintainer",
        )
    }
    params = dict(
        host="127.0.0.1", port=original["port"], user="postgres", password="jarvis-test-only"
    )
    with psycopg.connect(**params, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        for name, role in roles.items():
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOINHERIT "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal("test-only-" + name))
            )
        try:
            with psycopg.connect(**params, dbname=database) as owner:
                owner.execute(Path("jobs/common/research/governance-schema.sql").read_text())
                owner.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                profile = original | {"database": database, "credential_env": "REX004_ADMIN"}
                env = dict(os.environ) | {
                    "RP_ENV": "dev",
                    "RP_ANALYSIS_MODE": "governed",
                    "REX004_ADMIN": '{"password":"jarvis-test-only"}',
                    **{
                        "REX004_AUTH_" + name.upper(): json.dumps({"password": "test-only-" + name})
                        for name in roles
                    },
                }
                audit = QueryAudit(Source.model_validate(profile), env)
                audit.initialize()
                audit.close()
                owner.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                        sql.Identifier(roles["auditor"])
                    )
                )
                owner.execute(
                    sql.SQL("GRANT INSERT ON analysis_query_event TO {}").format(
                        sql.Identifier(roles["auditor"])
                    )
                )
                for actor in ("alice", "bob"):
                    who = sql.Identifier(roles["auditor_" + actor])
                    owner.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(who))
                    owner.execute(sql.SQL("GRANT INSERT ON analysis_query_event TO {}").format(who))
                policies = {}
                for actor in ("alice", "bob"):
                    reader = roles["reader_" + actor]
                    execute(
                        sql.SQL("GRANT USAGE ON SCHEMA public TO {}")
                        .format(sql.Identifier(reader))
                        .as_string()
                    )
                    execute(
                        sql.SQL("GRANT SELECT ON derived_bars,derived_publications TO {}")
                        .format(sql.Identifier(reader))
                        .as_string()
                    )
                    owned_data = json.loads(json.dumps(data))
                    source = Source.model_validate(
                        original
                        | {"user": reader, "credential_env": "REX004_AUTH_READER_" + actor.upper()}
                    )
                    owned_data["sources"]["source"] = source.model_dump(mode="json")
                    authority = Source.model_validate(
                        profile
                        | {"user": roles[actor], "credential_env": "REX004_AUTH_" + actor.upper()}
                    )
                    policy = AnalysisPolicy.model_validate(
                        {
                            "policy_id": "rex004_test",
                            "environment": "dev",
                            "principal": actor,
                            "project": "test_project",
                            "data": owned_data,
                            "grants": {"ohlcv_hourly": {"max_rows": 100, "timeout_seconds": 30}},
                            "audit": profile
                            | {
                                "user": roles["auditor_" + actor],
                                "credential_env": "REX004_AUTH_AUDITOR_" + actor.upper(),
                            },
                            "governance": {"authority": authority},
                        }
                    )
                    mapping = policy.data.datasets["ohlcv_hourly"]
                    policy = policy.model_copy(
                        update={
                            "catalog": {
                                "ohlcv_hourly": {
                                    "description": "Owned synthetic source",
                                    "owner": mapping.contract.owner,
                                    "license": "synthetic_fixture_only",
                                    "quality": "validated",
                                    "calendar": mapping.calendar,
                                    "adjustments": "unadjusted",
                                    "classification": "internal",
                                    "freshness_sla_seconds": 3600,
                                }
                            }
                        }
                    )
                    policies[actor] = policy
                    owner.execute(
                        "INSERT INTO research_identity VALUES (%s,%s,%s,%s,%s,TRUE,%s)",
                        (
                            roles[actor],
                            actor,
                            "test_project",
                            "dev",
                            "research",
                            json.dumps(
                                {
                                    "audit": {
                                        "login": roles["auditor_" + actor],
                                        "profile_hash": hashlib.sha256(
                                            policy.audit.model_dump_json().encode()
                                        ).hexdigest(),
                                    },
                                    "source": {
                                        "login": reader,
                                        "profile_hash": hashlib.sha256(
                                            source.model_dump_json().encode()
                                        ).hexdigest(),
                                    },
                                }
                            ),
                        ),
                    )
                    owner.execute(
                        "INSERT INTO research_dataset_grant VALUES (%s,%s,%s,%s,%s,%s)",
                        (
                            roles[actor],
                            "ohlcv_hourly",
                            '["query","export"]',
                            json.dumps(list(policy.data.datasets["ohlcv_hourly"].columns)),
                            100,
                            50,
                        ),
                    )
                    who = sql.Identifier(roles[actor])
                    owner.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(who))
                    owner.execute(
                        sql.SQL(
                            "GRANT SELECT ON research_identity,research_dataset_policy,"
                            "research_dataset_grant,research_approval,research_observation TO {}"
                        ).format(who)
                    )
                    owner.execute(
                        sql.SQL(
                            "GRANT INSERT ON research_governance_event,research_observation TO {}"
                        ).format(who)
                    )
                    owner.execute(
                        sql.SQL("GRANT SELECT ON research_quality_status TO {}").format(who)
                    )
                mapping = policies["alice"].data.datasets["ohlcv_hourly"]
                owner.execute(
                    "INSERT INTO research_dataset_policy VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        "dev",
                        "ohlcv_hourly",
                        "owner_v1",
                        hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
                        "internal",
                        json.dumps(dict.fromkeys(mapping.columns, "internal")),
                        "[]",
                        json.dumps(
                            {
                                "dev": [str(tmp_path / "exports")],
                                "stage": [str(tmp_path / "stage_exports")],
                            }
                        ),
                    ),
                )
                owner.execute(
                    "INSERT INTO research_identity VALUES "
                    "(%s,'ops','test_project','dev','operations',TRUE,'{}')",
                    (roles["ops"],),
                )
                owner.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                        sql.Identifier(roles["ops"])
                    )
                )
                owner.execute(
                    sql.SQL("GRANT SELECT ON research_identity TO {}").format(
                        sql.Identifier(roles["ops"])
                    )
                )
                owner.execute(
                    sql.SQL("GRANT INSERT ON research_observation TO {}").format(
                        sql.Identifier(roles["ops"])
                    )
                )
                owner.commit()
                source_admin.commit()
                yield {
                    "owner": owner,
                    "admin": admin,
                    "source_admin": source_admin,
                    "policies": policies,
                    "env": env,
                    "roles": roles,
                    "params": params,
                    "passwords": {name: "test-only-" + name for name in roles},
                    "database": database,
                    "tmp_path": tmp_path,
                }
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
            for reader in ("reader_alice", "reader_bob"):
                source_admin.execute(
                    sql.SQL("DROP OWNED BY {}").format(sql.Identifier(roles[reader]))
                )
            source_admin.commit()
            for role in roles.values():
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


def actor_environment(fixture, actor="alice"):
    allowed = {
        "RP_ENV",
        "RP_ANALYSIS_MODE",
        "REX004_AUTH_" + actor.upper(),
        "REX004_AUTH_READER_" + actor.upper(),
        "REX004_AUTH_OBSERVER_" + actor.upper(),
        "REX004_AUTH_AUDITOR_" + actor.upper(),
    }
    return {key: value for key, value in fixture["env"].items() if key in allowed} | {
        "RP_ANALYSIS_CONFIG": fixture["policies"][actor].model_dump_json()
    }
