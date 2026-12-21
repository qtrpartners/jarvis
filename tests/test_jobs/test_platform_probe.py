"""Private control health requires real metadata and queue observations."""

import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text

from jobs.common import platform_probe as probe


@pytest.fixture
def metadata():
    engine = create_engine("sqlite://")
    now = datetime.now(UTC)
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE job (job_type TEXT, state TEXT, latest_heartbeat TEXT)")
        )
        connection.execute(
            text("CREATE TABLE task_instance (dag_id TEXT, state TEXT, queued_dttm TEXT)")
        )
        connection.execute(
            text("INSERT INTO job VALUES ('SchedulerJob','running',:stamp)"),
            {"stamp": now.isoformat()},
        )
        connection.execute(
            text("INSERT INTO task_instance VALUES ('daily_pnl','queued',:stamp)"),
            {"stamp": (now - timedelta(seconds=25)).isoformat()},
        )
    yield engine
    engine.dispose()


def test_real_queue_and_heartbeat_aggregates(metadata):
    snapshot = probe.airflow_snapshot(metadata, datetime.now(UTC))
    assert snapshot["heartbeat_age"] < 10
    assert snapshot["queues"]["daily_pnl"][0] == 1
    assert snapshot["queues"]["daily_pnl"][1] >= 25
    assert snapshot["queues"]["hourly_ohlcv"] == (0, 0)


def test_new_dag_names_are_aggregated_without_identifier_export(metadata):
    with metadata.begin() as connection:
        connection.execute(
            text("INSERT INTO task_instance VALUES ('private-strategy','queued',:stamp)"),
            {"stamp": datetime.now(UTC).isoformat()},
        )
    snapshot = probe.airflow_snapshot(metadata, datetime.now(UTC))
    assert snapshot["queues"]["other"][0] == 1
    assert "private-strategy" not in json.dumps(snapshot)


def test_missing_queued_timestamp_is_unknown_not_zero(metadata):
    with metadata.begin() as connection:
        connection.execute(text("UPDATE task_instance SET queued_dttm=NULL"))
    with pytest.raises(ValueError):
        probe.airflow_snapshot(metadata, datetime.now(UTC))


@pytest.mark.parametrize("stamp", ["2026-12-20T00:00:00", "2099-01-01T00:00:00Z"])
def test_future_or_naive_clock_does_not_look_healthy(stamp):
    with pytest.raises(ValueError):
        probe.age(stamp, datetime.now(UTC))


def test_control_success_and_database_failure_are_exported(metadata, capsys):
    payload = {
        "metadatabase": {"status": "healthy"},
        "scheduler": {
            "status": "healthy",
            "latest_scheduler_heartbeat": datetime.now(UTC).isoformat(),
        },
    }

    def opener(*args, **kwargs):
        return io.BytesIO(json.dumps(payload).encode())

    assert probe.observe(metadata, opener=opener)
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert any(row["metric"] == "control_up" and row["value"] == 1 for row in records)
    with metadata.begin() as connection:
        connection.execute(text("DROP TABLE task_instance"))
    assert not probe.observe(metadata, opener=opener)
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert not any(row["metric"] == "airflow_queue_tasks" for row in records)
    assert any(
        row["metric"] == "collector_up"
        and row["value"] == 0
        and row["dimensions"]["component"] == "airflow"
        for row in records
    )


def test_healthy_http_without_scheduler_evidence_is_not_control_availability(metadata):
    assert not probe.observe(metadata, opener=lambda *args, **kwargs: io.BytesIO(b"{}"))
