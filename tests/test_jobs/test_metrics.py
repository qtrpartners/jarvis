"""Bounded metric events and real job terminal/publication semantics."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from jobs.common import metrics, storage
from jobs.common.harness import JobResult, main


def test_event_timestamp_resolves_in_both_agent_parsers():
    import yaml

    row = metrics.event("control_up", 1)
    agent = yaml.safe_load(Path("packer/gcp/files/ops-agent-metrics.yaml").read_text())
    for parser in ("docker_body", "metric_json"):
        field = agent["logging"]["processors"][parser]["time_key"]
        stamp = datetime.fromisoformat(row[field])
        assert stamp.tzinfo == UTC and stamp <= datetime.now(UTC)


def events(capfd):
    return [
        record
        for line in capfd.readouterr().out.splitlines()
        if line.startswith("{")
        if (record := json.loads(line)).get("msg") == "platform.metric"
    ]


@pytest.mark.parametrize("value", [True, -1, 2, float("nan"), float("inf"), "secret"])
def test_invalid_values_cannot_be_exported(value, capfd):
    assert not metrics.emit("control_up", value)
    records = events(capfd)
    assert records[0]["metric"] == "metric_export_errors"
    assert "secret" not in json.dumps(records)


def test_unknown_dimensions_and_high_cardinality_are_rejected(capfd):
    assert not metrics.emit("control_up", 1, run_id="private-run-id")
    assert not metrics.emit(
        "job_attempts", 1, job="secret-symbol", state="started", resource_class="small"
    )
    assert not metrics.emit("metric_export_errors", 2)
    assert "private-run-id" not in json.dumps(events(capfd))
    assert metrics.bounded("job", "private-strategy") == "other"


def test_closed_stdout_does_not_fail_a_job(monkeypatch):
    monkeypatch.setattr(metrics, "_write", lambda _: (_ for _ in ()).throw(OSError("broken")))
    assert metrics.emit("control_up", 1) is False


def test_success_and_cache_are_distinct_from_publication(capfd):
    def run(ctx):
        prefix = storage.artifact_prefix("research", ctx.run_id)
        if storage.is_complete(prefix):
            return JobResult(prefix, 0, metadata={"skipped": True})
        storage.write_json(
            prefix + "/result.json",
            {"metrics": {"observations": 100, "mean": 3.0, "variance": 2.0, "seed": 17}},
        )
        return JobResult(prefix, 1)

    args = ["--date", "2026-12-20", "--run-id", "metric-fixture"]
    assert main("research", run, args) == 0
    assert main("research", run, args) == 0
    records = events(capfd)
    terminal = [
        row
        for row in records
        if row["metric"] == "job_attempts" and row["dimensions"]["state"] == "succeeded"
    ]
    assert len(terminal) == 2
    assert [
        row["dimensions"]["state"] for row in records if row["metric"] == "publication_events"
    ] == ["published", "cached"]
    assert len([row for row in records if row["metric"] == "publication_bytes"]) == 1


def test_marker_write_failure_has_no_success_metric(monkeypatch, capfd):
    def run(ctx):
        prefix = storage.artifact_prefix("research", ctx.run_id)
        storage.write_json(
            prefix + "/result.json",
            {"metrics": {"observations": 100, "mean": 3.0, "variance": 2.0, "seed": 17}},
        )
        return JobResult(prefix, 1)

    monkeypatch.setattr(storage, "mark_success", lambda *args: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        main("research", run, ["--date", "2026-12-20"])
    records = events(capfd)
    assert all(row["dimensions"].get("state") != "succeeded" for row in records)
    assert any(
        row["metric"] == "publication_events" and row["dimensions"]["state"] == "failed"
        for row in records
    )


def test_job_failure_emits_terminal_duration(capfd):
    def run(ctx):
        raise ValueError("failed fixture")

    assert main("build_pnl", run, ["--date", "2026-12-20"]) == 1
    records = events(capfd)
    assert any(
        row["metric"] == "job_duration_seconds"
        and row["value"] >= 0
        and row["dimensions"]["state"] == "failed"
        for row in records
    )


def test_aws_emf_extracts_only_one_bounded_dimension_set(monkeypatch, capfd):
    monkeypatch.setenv("RP_CLOUD", "aws")
    monkeypatch.setenv("RP_ENV", "stage")
    assert metrics.emit("job_attempts", 1, job="research", state="failed", resource_class="small")
    record = json.loads(capfd.readouterr().out)
    directive = record["_aws"]["CloudWatchMetrics"][0]
    assert directive["Namespace"] == "Jarvis/v1"
    assert directive["Dimensions"] == [["environment", "job", "state", "resource_class"]]
    assert record["job_attempts"] == 1 and record["value"] == 1
    assert directive["Metrics"] == [{"Name": "job_attempts", "Unit": "Count"}]
    assert "run_id" not in record and "timestamp" not in directive["Dimensions"][0]


def test_aws_emf_does_not_export_rejected_labels(monkeypatch, capfd):
    monkeypatch.setenv("RP_CLOUD", "aws")
    assert not metrics.emit("control_up", 1, database_password="private-value")
    raw = capfd.readouterr().out
    assert "private-value" not in raw and "database_password" not in raw
    assert json.loads(raw)["metric_export_errors"] == 1
