"""Approved profiles, append-only provenance, no fallback, and native permissions."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime

import pytest

from jobs.common import analysis, storage
from jobs.common.analysis import AnalysisDenied, AnalysisPolicy, QueryAudit
from jobs.common.data_access import AccessConfig, ConfigurationError, DataClient, Filter, Query
from jobs.common.data_access.models import Source
from tests.test_data_access.test_derived_jobs import DAY
from tests.test_data_access.test_derived_jobs import derived_database as derived_database


@pytest.fixture
def governed(derived_database, tmp_path, monkeypatch):
    policy = {
        "schema_version": 1,
        "policy_id": "research_v1",
        "environment": "dev",
        "principal": "researcher_one",
        "project": "test_project",
        "data": json.loads(os.environ["RP_DATA_ACCESS_CONFIG"]),
        "grants": {
            "ohlcv_hourly": {"max_rows": 100, "timeout_seconds": 10},
            "daily_pnl": {"max_rows": 100, "timeout_seconds": 10},
        },
        "audit": {"plugin": "sqlite", "path": str(tmp_path / "analysis-audit.sqlite")},
    }
    monkeypatch.setenv("RP_ANALYSIS_CONFIG", json.dumps(policy))
    monkeypatch.setenv("RP_ANALYSIS_MODE", "governed")
    parsed = AnalysisPolicy.from_env()
    audit = QueryAudit(parsed.audit, os.environ)
    audit.initialize()
    yield policy, audit
    audit.close()


def receipts(audit):
    return audit.store.execute(
        "SELECT event,receipt FROM analysis_query_event ORDER BY recorded_at,event_id"
    ).fetchall()


def test_raw_and_derived_catalog_and_publication_provenance(governed):
    _, audit = governed
    client = analysis.client()
    assert client.datasets() == ("daily_pnl", "ohlcv_hourly")
    for dataset in client.datasets():
        table, evidence = client.read_partition(
            dataset,
            DAY,
            max_rows=100,
            timeout_seconds=10,
            as_of=datetime(2026, 12, 20, 23, 59, tzinfo=UTC),
        )
        assert len(table) > 0
        assert evidence["analysis"]["principal"] == "researcher_one"
        assert len(evidence["analysis"]["attempt_id"]) == 32
        assert evidence["contract_validation"]["verified"]
    events = receipts(audit)
    assert [row[0] for row in events] == ["started", "completed", "started", "completed"]
    assert {
        json.loads(receipt)["publication"]["snapshot_id"]
        for event, receipt in events
        if event == "completed"
    } == {"pnl3", "bars1"}
    assert json.loads(events[-1][1])["contract_verified"]
    with pytest.raises(AnalysisDenied):
        client.describe("publications")


def test_denials_and_parameterized_filter_do_not_expose_values(governed):
    _, audit = governed
    client = analysis.client()
    with pytest.raises(AnalysisDenied):
        client.read_partition("positions", DAY)
    for query in (
        Query(dataset="positions", max_rows=10),
        Query(dataset="ohlcv_hourly", max_rows=101, timeout_seconds=10),
        Query(dataset="ohlcv_hourly", max_rows=10, timeout_seconds=11),
    ):
        with pytest.raises(AnalysisDenied):
            client.read(query)
    payload = "AAA' OR 1=1 --"
    result, evidence = client.read(
        Query(
            dataset="ohlcv_hourly",
            filters=(Filter(column="symbol", value=payload),),
            max_rows=100,
            timeout_seconds=10,
        )
    )
    assert len(result) == 0 and evidence["completed"]
    events = receipts(audit)
    assert [event for event, _ in events].count("denied") == 4
    assert payload not in json.dumps(events) and "jarvis-test-only" not in json.dumps(events)


def test_modified_profiles_plugins_and_environment_are_rejected(governed, monkeypatch):
    policy, _ = governed
    config = AccessConfig.model_validate(policy["data"])
    changed = config.model_copy(update={"datasets": {}})
    with pytest.raises(AnalysisDenied):
        DataClient(changed)
    with pytest.raises(AnalysisDenied):
        DataClient(config, plugins={"sqlite": lambda: None})
    approved = analysis.client()
    approved.config.datasets.clear()
    with pytest.raises(AnalysisDenied, match="changed after approval"):
        approved.read(Query(dataset="ohlcv_hourly", max_rows=10, timeout_seconds=10))
    # Passing an explicit environment cannot silently disable notebook governance.
    with pytest.raises(ConfigurationError):
        DataClient(config, env={})
    monkeypatch.setenv("RP_ENV", "stage")
    with pytest.raises(ConfigurationError):
        analysis.client()


def test_abandoned_scan_and_audit_failures_fail_closed(governed, monkeypatch):
    _, audit = governed
    client = analysis.client()
    query = Query(dataset="ohlcv_hourly", max_rows=100, timeout_seconds=10, batch_size=1)
    with client.scan(query) as stream:
        assert len(next(iter(stream))) == 1
    assert receipts(audit)[-1][0] == "abandoned"
    original = QueryAudit.append

    def unavailable(self, policy, attempt, query, event, evidence=None):
        if event == "completed":
            raise AnalysisDenied("test receipt outage")
        return original(self, policy, attempt, query, event, evidence)

    monkeypatch.setattr(QueryAudit, "append", unavailable)
    with pytest.raises(AnalysisDenied, match="outage"):
        client.read(query)
    monkeypatch.setattr(QueryAudit, "append", original)
    audit.store.execute("DROP TABLE analysis_query_event")
    audit.store.connection.commit()

    def no_source(*args):
        pytest.fail("source connected before audit became available")

    monkeypatch.setattr(client, "_connect", no_source)
    with pytest.raises(AnalysisDenied, match="audit unavailable"):
        client.read(query)


def test_notebook_market_file_helper_has_no_fallback(governed):
    with pytest.raises(AnalysisDenied):
        storage.read_parquet("https://example.invalid/market.parquet")
    with pytest.raises(AnalysisDenied):
        storage.read_json("gs://example/raw/private.json")


def test_native_database_reader_and_insert_only_audit_role(derived_database, monkeypatch):
    data = json.loads(os.environ["RP_DATA_ACCESS_CONFIG"])
    profile = data["sources"]["source"]
    if profile["plugin"] != "postgresql":
        pytest.skip("native PostgreSQL role qualification")
    _, _, execute, admin = derived_database
    for role in ("analysis_reader", "analysis_auditor"):
        if not execute("SELECT 1 FROM pg_roles WHERE rolname=?", (role,)).fetchone():
            execute(
                f"CREATE ROLE {role} LOGIN PASSWORD 'jarvis-test-only' "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS"
            )
    execute("GRANT USAGE ON SCHEMA public TO analysis_reader,analysis_auditor")
    execute("GRANT SELECT ON derived_bars,derived_publications TO analysis_reader")
    admin.commit()
    audit_profile = profile | {"user": "analysis_auditor"}
    bootstrap = QueryAudit(Source.model_validate(profile), os.environ)
    bootstrap.initialize()
    bootstrap.close()
    execute("GRANT INSERT ON analysis_query_event TO analysis_auditor")
    admin.commit()
    policy = {
        "policy_id": "native_reader",
        "environment": "dev",
        "principal": "researcher_one",
        "project": "test_project",
        "data": data,
        "grants": {"ohlcv_hourly": {"max_rows": 100, "timeout_seconds": 10}},
        "audit": audit_profile,
    }
    policy["data"]["sources"]["source"]["user"] = "analysis_reader"
    monkeypatch.setenv("RP_ANALYSIS_MODE", "governed")
    monkeypatch.setenv("RP_ANALYSIS_CONFIG", json.dumps(policy))
    assert (
        len(
            analysis.client().read_partition("ohlcv_hourly", DAY, max_rows=100, timeout_seconds=10)[
                0
            ]
        )
        == 3
    )
    import psycopg

    for user, sql in (
        ("analysis_reader", "DELETE FROM derived_bars"),
        ("analysis_reader", "SELECT * FROM derived_positions"),
        ("analysis_auditor", "SELECT * FROM derived_bars"),
        ("analysis_auditor", "UPDATE analysis_query_event SET event='forged'"),
        ("analysis_auditor", "DELETE FROM analysis_query_event"),
    ):
        with (
            psycopg.connect(
                host=profile["host"],
                port=profile["port"],
                dbname=profile["database"],
                user=user,
                password="jarvis-test-only",
            ) as connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            connection.execute(sql)
