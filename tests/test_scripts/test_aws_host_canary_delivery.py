"""Actual Airflow stdout wrapping cannot swallow native AWS canary EMF."""

import io
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobs.common.metrics import embedded_metric, event
from scripts.aws_host_observer import canary_observations, observation_id, publish, unwrap_canary


@pytest.fixture
def payload(monkeypatch):
    monkeypatch.setenv("RP_ENV", "stage")
    monkeypatch.setenv("RP_CLOUD", "aws")
    return embedded_metric(event("canary_result", 1, canary="secret_access"))


def test_actual_airflow_stdout_forwarder_preserves_event_and_timestamp(payload):
    pytest.importorskip("airflow.sdk.execution_time.supervisor")
    import structlog
    from airflow.sdk.execution_time.supervisor import forward_to_log

    output = io.StringIO()
    logger = structlog.wrap_logger(
        structlog.WriteLogger(output), processors=[structlog.processors.JSONRenderer()]
    )
    forwarder = forward_to_log((logger,), "task.stdout", 20)
    next(forwarder)
    forwarder.send((json.dumps(payload) + "\n").encode())
    wrapped = json.loads(output.getvalue())
    assert "_aws" not in wrapped and wrapped["logger"] == "task.stdout"
    assert unwrap_canary(output.getvalue(), now=time.time()) == payload


def test_console_and_json_wrappers_are_unwrapped_without_retiming(payload):
    line = "INFO [task.stdout] " + json.dumps(payload, separators=(",", ":"))
    assert unwrap_canary(line, now=time.time()) == payload
    assert unwrap_canary(json.dumps(payload), now=time.time()) is None


def test_context_credentials_invalid_dimensions_and_stale_or_future_are_discarded(payload):
    for changed in [
        {**payload, "password": "must-never-be-forwarded"},
        {**payload, "dimensions": {"canary": "secret_access", "run_id": "unbounded"}},
        {**payload, "value": True},
        {**payload, "_aws": {}},
    ]:
        assert (
            unwrap_canary(
                json.dumps({"logger": "task.stdout", "event": json.dumps(changed)}), now=time.time()
            )
            is None
        )
    wrapped = json.dumps({"logger": "task.stdout", "event": json.dumps(payload)})
    assert unwrap_canary(wrapped, now=time.time() + 181) is None
    assert unwrap_canary(wrapped, now=time.time() - 10) is None


def test_only_fixed_scheduler_tail_is_read_and_observations_deduplicate(payload):
    calls = []
    line = json.dumps({"logger": "task.stdout", "event": json.dumps(payload)})

    def runner(command):
        calls.append(command)
        return "abcdef123456" if command[1] == "ps" else line + "\n" + line

    now = time.time()
    assert canary_observations("jarvis-native-control", now - 90, {}, now=now, runner=runner) == [
        payload
    ]
    assert calls[-1] == [
        "docker",
        "logs",
        "--since",
        str(int(now - 90)),
        "--tail",
        "2000",
        "abcdef123456",
    ]
    assert (
        canary_observations(
            "jarvis-native-control",
            now - 90,
            {observation_id(payload): now},
            now=now,
            runner=runner,
        )
        == []
    )


def test_cloudwatch_batch_orders_relayed_events_without_changing_their_time(payload, monkeypatch):
    payload["timestamp"] = (datetime.now(UTC) - timedelta(seconds=30)).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )
    canary = embedded_metric(payload)
    host = event("host_memory_used_percent", 25, role="control")
    captured = []

    def aws(command, **kwargs):
        if "put-log-events" in command:
            path = command[command.index("--log-events") + 1].removeprefix("file://")
            entries = json.loads(Path(path).read_text())
            stamps = [entry["timestamp"] for entry in entries]
            # This is the AWS API contract, including older task events appended
            # after the current host snapshot. Reject instead of silently retiming.
            assert stamps == sorted(stamps)
            captured.extend(json.loads(entry["message"]) for entry in entries)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("scripts.aws_host_observer.subprocess.run", aws)
    publish([host, canary], "/jarvis/stage/platform", "control/host", "us-east-1")
    assert captured == [canary, embedded_metric(host)]
