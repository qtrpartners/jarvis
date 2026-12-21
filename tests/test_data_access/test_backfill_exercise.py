"""The same killed-worker/rerun/rebuild drill runs against both database plugins."""

import json
import os
import sys

import pytest

from scripts.exercise_backfills import main


@pytest.mark.parametrize("engine", ["sqlite", "postgresql"])
def test_multi_day_interruption_retry_and_downstream_rebuild(engine, tmp_path, monkeypatch):
    port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
    if engine == "postgresql" and not port:
        pytest.skip("real PostgreSQL requires JARVIS_TEST_POSTGRES_PORT")
    directory = tmp_path / "backfill"
    args = [
        "exercise_backfills",
        "run",
        "--directory",
        str(directory),
        "--days",
        "2",
        "--symbols",
        "3",
    ]
    if engine == "postgresql":
        args += ["--postgres-port", port]
    monkeypatch.setattr(sys, "argv", args)
    assert main() == 0
    report = json.loads((directory / "report.json").read_text())
    assert report["checks"]["final_partitions"] == 6
    assert report["checks"]["consumer_source_writes"] == 0
    assert report["checks"]["duplicate_object_rejected"]
    journal = json.loads((directory / "journal.json").read_text())
    assert sum(event["status"] == "interrupted" for event in journal["events"]) == 2
    assert sum(event["status"] == "failed" for event in journal["events"]) == 1
    assert report["source_rows_before"]["ohlcv_hourly"] == 144
    assert report["source_rows_after_correction"]["ohlcv_hourly"] == 216
    assert len(report["final_artifact_digests"]) == 6


def test_backfill_drill_cannot_use_production_context(tmp_path, monkeypatch):
    monkeypatch.setenv("RP_ENV", "prod")
    monkeypatch.setattr(sys, "argv", ["exercise_backfills", "run", "--directory", str(tmp_path)])
    with pytest.raises(SystemExit):
        main()
