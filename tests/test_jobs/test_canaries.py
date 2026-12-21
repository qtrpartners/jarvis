"""Synthetic isolation, actual request schemas, failure visibility and correlation."""

import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from google.cloud.logging_v2.types import ListLogEntriesRequest, WriteLogEntriesRequest
from google.cloud.run_v2.types import RunJobRequest

from jobs.common import canaries


@pytest.fixture
def scope(monkeypatch):
    for key, value in {
        "RP_PROJECT_ID": "jarvis-stage",
        "RP_ENV": "stage",
        "RP_REGION": "us-central1",
        "RP_CANARY_BUCKET": "jarvis-stage-scratch",
        "RP_CLOUD": "gcp",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def stack(scope, monkeypatch):
    objects, secrets, logs, jobs = Mock(), Mock(), Mock(), Mock()
    blobs = {}

    def get_blob(name):
        if name not in blobs:
            blob = Mock()
            blob.upload_from_string.side_effect = lambda value, **kw: setattr(blob, "data", value)
            blob.download_as_bytes.side_effect = lambda **kw: blob.data.encode()
            blobs[name] = blob
        return blobs[name]

    objects.bucket.return_value.blob.side_effect = get_blob
    secrets.access_secret_version.return_value.payload.data = canaries.SENTINEL.encode()
    entries = []

    def write(request, **kwargs):
        WriteLogEntriesRequest(request)
        assert kwargs == {"timeout": 10, "retry": None}
        entries.extend(request["entries"])

    logs.write_log_entries.side_effect = write

    def submit(request, **kwargs):
        RunJobRequest(request)
        identifier = request["overrides"]["container_overrides"][0]["args"][1]
        ok = canaries.worker(identifier, objects=objects, secrets=secrets, logger=logs)
        return SimpleNamespace(
            result=lambda **kw: SimpleNamespace(
                succeeded_count=int(ok), failed_count=int(not ok), cancelled_count=0
            )
        )

    jobs.run_job.side_effect = submit

    def read(request, **kwargs):
        ListLogEntriesRequest(request)
        assert request["resource_names"] == [
            "projects/jarvis-stage/locations/global/buckets/_Default/views/jarvis-canary"
        ]
        return [
            entry
            for entry in entries
            if entry["json_payload"].get("probe_id", "absent") in request["filter"]
        ]

    logs.list_log_entries.side_effect = read
    monkeypatch.setattr(canaries, "notebook_ready", lambda port: port == 18888)
    monkeypatch.setenv("RP_CANARY_NOTEBOOK_TUNNEL_PORT", "18888")
    return jobs, objects, secrets, logs, blobs


def execute(stack):
    jobs, objects, _, logs, _ = stack
    return canaries.run(jobs=jobs, objects=objects, logs=logs, sleep=lambda _: None)


def test_round_trip_uses_real_request_schemas_and_only_synthetic_prefix(stack):
    results = execute(stack)
    assert all(results.values())
    _, objects, secrets, logs, blobs = stack
    assert list(blobs)[0].startswith("canaries/")
    objects.bucket.assert_called_with("jarvis-stage-scratch")
    secrets.access_secret_version.assert_called_once_with(
        request={"name": "projects/jarvis-stage/secrets/jarvis-stage-canary/versions/latest"},
        timeout=20,
        retry=None,
    )
    for blob in blobs.values():
        blob.delete.assert_called_once_with(timeout=20, retry=None)
    metrics = [
        call.kwargs["request"]["entries"][0]["json_payload"]
        for call in logs.write_log_entries.call_args_list
        if call.kwargs["request"]["resource"]["type"] == "global"
    ]
    assert len(metrics) == 5
    assert {item["dimensions"]["canary"] for item in metrics} == set(canaries.CHECKS)
    assert all(item["value"] == 1 for item in metrics)
    assert all("probe_id" not in item for item in metrics)


@pytest.mark.parametrize("fault", ["secret", "objects", "batch", "logs", "cleanup", "tunnel"])
def test_failures_stay_visible_and_never_emit_provider_details(stack, monkeypatch, fault):
    jobs, objects, secrets, logs, blobs = stack
    if fault == "secret":
        secrets.access_secret_version.return_value.payload.data = b"secret-must-not-escape"
    elif fault == "objects":
        objects.bucket.return_value.blob.side_effect = None
        blob = objects.bucket.return_value.blob.return_value
        blob.download_as_bytes.return_value = b"{}"
    elif fault == "batch":
        jobs.run_job.side_effect = RuntimeError("private-provider-details")
    elif fault == "logs":
        logs.list_log_entries.side_effect = RuntimeError("private-provider-details")
    elif fault == "cleanup":
        previous = objects.bucket.return_value.blob.side_effect

        def fail_cleanup(name):
            blob = previous(name)
            blob.delete.side_effect = RuntimeError("private-provider-details")
            return blob

        objects.bucket.return_value.blob.side_effect = fail_cleanup
    else:
        monkeypatch.setenv("RP_CANARY_NOTEBOOK_TUNNEL_PORT", "0")
    results = execute(stack)
    assert not all(results.values())
    if fault == "batch":
        assert not results["batch"] and results["notebook_tunnel"]
    assert "private-provider-details" not in json.dumps(results)
    assert "secret-must-not-escape" not in json.dumps(results)


def test_old_unrelated_log_cannot_establish_receipt(stack):
    stack[3].list_log_entries.side_effect = lambda **kw: []
    results = execute(stack)
    assert results["batch"] and not results["remote_logs"]
    assert stack[3].list_log_entries.call_count == 6


def test_result_delivery_failure_is_loud(stack):
    with pytest.raises(RuntimeError):
        canaries.run(
            jobs=stack[0],
            objects=stack[1],
            logs=stack[3],
            publish=Mock(side_effect=RuntimeError()),
            sleep=lambda _: None,
        )


@pytest.mark.parametrize("identifier", ["../market", '" OR true', "not-a-uuid"])
def test_bad_identifier_cannot_construct_object_or_log_query(scope, identifier):
    with pytest.raises(ValueError):
        canaries.payload(identifier, "stage")


@pytest.mark.parametrize(
    "body,status,expected",
    [
        (
            b'{"connections":0,"kernels":0,"started":"2026-12-21T00:00:00Z","last_activity":"2026-12-21T00:00:00Z"}',
            200,
            True,
        ),
        (b"other service", 200, False),
        (b"Jupyter", 302, False),
        (b"Jupyter" * 10000, 200, False),
    ],
)
def test_notebook_probe_checks_actual_forward_response(body, status, expected):
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.status = status
    response.read.return_value = body
    opener = Mock(return_value=response)
    assert canaries.notebook_ready(18888, opener=opener) is expected
    opener.assert_called_once_with("http://127.0.0.1:18888/api/status", timeout=5)


def test_notebook_unconfigured_never_healthy():
    assert not canaries.notebook_ready(0)


def test_worker_rejects_secret_failure_without_throwing_details(scope):
    objects, secrets = Mock(), Mock()
    objects.bucket.return_value.blob.return_value.upload_from_string.side_effect = RuntimeError(
        "secret"
    )
    assert not canaries.worker(str(uuid4()), objects=objects, secrets=secrets, logger=Mock())
    secrets.access_secret_version.assert_not_called()
