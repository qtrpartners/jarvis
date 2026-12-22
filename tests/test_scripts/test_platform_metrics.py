"""Host observation and Monitoring delivery checks never invent missing evidence."""

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from jobs.common import metrics
from scripts.verify_platform_metrics import verify


def host_module(monkeypatch):
    monkeypatch.setitem(sys.modules, "metrics", metrics)
    spec = importlib.util.spec_from_file_location(
        "host_probe", Path("packer/gcp/files/jarvis-platform-metrics.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_host_probe_exports_only_bounded_health_fields(tmp_path, monkeypatch, capsys):
    (tmp_path / "control").mkdir()
    (tmp_path / "control/runtime.env").write_text(
        "RP_ENV=stage\nRP_CLOUD=gcp\nSECRET=must-not-escape\n"
    )
    module = host_module(monkeypatch)
    payload = {
        "role": "control",
        "healthy": True,
        "services": [
            {"name": "scheduler", "state": "running", "health": "healthy", "healthy": True},
            {"name": "private-service", "state": "running", "health": "none", "healthy": True},
        ],
    }
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload), returncode=0),
    )
    module.observe(tmp_path)
    raw = capsys.readouterr().out
    assert "must-not-escape" not in raw and "private-service" not in raw
    records = [json.loads(line) for line in raw.splitlines()]
    assert any(row["metric"] == "container_up" and row["value"] == 1 for row in records)
    assert any(
        row["metric"] == "container_health_available" and row["value"] == 0 for row in records
    )
    assert not any(
        row["metric"] == "container_up" and row["dimensions"]["service"] == "other"
        for row in records
    )


def test_host_probe_failure_emits_zero_without_exception_details(tmp_path, monkeypatch, capsys):
    (tmp_path / "feed").mkdir()
    (tmp_path / "feed/runtime.env").write_text("RP_ENV=dev\n")
    module = host_module(monkeypatch)
    monkeypatch.setattr(module.subprocess, "run", Mock(side_effect=OSError("private-host-detail")))
    module.observe(tmp_path)
    raw = capsys.readouterr().out
    assert "private-host-detail" not in raw
    records = [json.loads(line) for line in raw.splitlines()]
    assert all(row["value"] == 0 for row in records)


def test_delivery_requires_observed_series_not_an_api_success():
    now = datetime.now(UTC)
    client = Mock()
    client.list_time_series.return_value = []
    contract = {
        "project_id": "jarvis-stage",
        "environment": "stage",
        "log_metrics": {},
        "native": {
            "sql_cpu": {
                "filter": 'metric.type="cloudsql.googleapis.com/database/cpu/utilization"',
                "lookback_seconds": 900,
            }
        },
    }
    report = verify(contract, client, {"sql_cpu"}, now)
    assert not report["ok"] and report["metrics"][0]["state"] == "unavailable"
    point = SimpleNamespace(interval=SimpleNamespace(end_time=now))
    client.list_time_series.return_value = [SimpleNamespace(points=[point])]
    assert verify(contract, client, {"sql_cpu"}, now)["ok"]
    from google.cloud.monitoring_v3 import ListTimeSeriesRequest

    typed = ListTimeSeriesRequest(client.list_time_series.call_args.kwargs["request"])
    assert typed.name == "projects/jarvis-stage"
    assert typed.page_size == 100


def test_delivery_truncation_and_query_errors_are_not_healthy():
    client = Mock()
    contract = {
        "project_id": "jarvis-stage",
        "environment": "stage",
        "log_metrics": {},
        "native": {
            "quota": {
                "filter": 'metric.type="serviceruntime.googleapis.com/quota/limit"',
                "lookback_seconds": 172800,
            }
        },
    }
    client.list_time_series.return_value = [SimpleNamespace(points=[])] * 501
    assert verify(contract, client, {"quota"})["metrics"][0]["state"] == "truncated"
    client.list_time_series.side_effect = RuntimeError("private-api-detail")
    report = verify(contract, client, {"quota"})
    assert not report["ok"]
    assert "private-api-detail" not in json.dumps(report)
