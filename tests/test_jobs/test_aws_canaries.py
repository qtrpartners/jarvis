"""Actual SDK-shaped synthetic calls and secret-safe failures; no AWS account."""

import io
import json
from types import SimpleNamespace

import pytest

boto3 = pytest.importorskip("boto3")
from botocore.stub import Stubber  # noqa: E402

from jobs.common import aws_canaries as canary  # noqa: E402

PROBE = "00000000-0000-4000-8000-000000000001"
SECRET = "arn:aws:secretsmanager:us-east-1:123456789012:secret:jarvis-stage/canary-ABC123"


@pytest.fixture(autouse=True)
def scope(monkeypatch):
    for key, value in {
        "RP_ENV": "stage",
        "RP_CLOUD": "aws",
        "RP_REGION": "us-east-1",
        "RP_AWS_ACCOUNT_ID": "123456789012",
        "RP_CANARY_BUCKET": "jarvis-stage-scratch",
        "RP_CANARY_SECRET_ARN": SECRET,
        "RP_CANARY_DEFINITION": (
            "arn:aws:batch:us-east-1:123456789012:job-definition/jarvis-stage-canary:1"
        ),
        "RP_BATCH_JOB_QUEUE": "jarvis-stage-queue",
        "RP_CANARY_NOTEBOOK_INSTANCE": "i-1234567890abcdef0",
        "RP_CANARY_NOTEBOOK_DOCUMENT": "jarvis-stage-notebook-status",
    }.items():
        monkeypatch.setenv(key, value)


def client(name):
    return boto3.client(
        name, region_name="us-east-1", aws_access_key_id="fixture", aws_secret_access_key="fixture"
    )


def test_native_worker_versioned_encrypted_round_trip_and_exact_secret(capsys):
    objects, secrets = client("s3"), client("secretsmanager")
    body = json.dumps(
        {"probe": PROBE, "environment": "stage", "synthetic": canary.SENTINEL}
    ).encode()
    with Stubber(objects) as storage, Stubber(secrets) as secret:
        storage.add_response(
            "put_object",
            {"VersionId": "owned-v1"},
            {
                "Bucket": "jarvis-stage-scratch",
                "Key": f"canaries/{PROBE}.json",
                "Body": body,
                "IfNoneMatch": "*",
            },
        )
        storage.add_response(
            "get_object",
            {"Body": io.BytesIO(body), "ServerSideEncryption": "aws:kms"},
            {
                "Bucket": "jarvis-stage-scratch",
                "Key": f"canaries/{PROBE}.json",
                "VersionId": "owned-v1",
            },
        )
        secret.add_response(
            "get_secret_value", {"SecretString": canary.SENTINEL}, {"SecretId": SECRET}
        )
        session = SimpleNamespace(
            client=lambda name: {"s3": objects, "secretsmanager": secrets}[name]
        )
        assert canary.worker(PROBE, session=session)
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["probe_id"] == PROBE
    assert receipt["checks"] == {"object_io": True, "secret_access": True}


def test_provider_failure_does_not_expose_secret_material(capsys):
    objects, secrets = client("s3"), client("secretsmanager")
    with Stubber(objects) as storage:
        storage.add_client_error(
            "put_object",
            service_error_code="AccessDenied",
            service_message="private-material-must-not-escape",
        )
        session = SimpleNamespace(
            client=lambda name: {"s3": objects, "secretsmanager": secrets}[name]
        )
        assert not canary.worker(PROBE, session=session)
    assert "private-material" not in capsys.readouterr().out


def test_business_or_cross_environment_definition_is_never_submitted(monkeypatch):
    monkeypatch.setenv(
        "RP_CANARY_DEFINITION",
        "arn:aws:batch:us-east-1:123456789012:job-definition/jarvis-stage-job:1",
    )
    with pytest.raises(ValueError, match="business"):
        canary.run(
            session=SimpleNamespace(client=lambda *args, **kw: pytest.fail("no SDK call allowed"))
        )
    monkeypatch.setenv("RP_CANARY_SECRET_ARN", SECRET.replace("jarvis-stage", "jarvis-prod"))
    with pytest.raises(ValueError, match="secret"):
        canary.worker(PROBE)


def test_nonversioned_or_unencrypted_canary_storage_cannot_pass(capsys):
    objects, secrets = client("s3"), client("secretsmanager")
    with Stubber(objects) as storage:
        storage.add_response("put_object", {"VersionId": "null"})
        session = SimpleNamespace(
            client=lambda name: {"s3": objects, "secretsmanager": secrets}[name]
        )
        assert not canary.worker(PROBE, session=session)
    assert capsys.readouterr().out == ""


def test_observer_correlates_worker_logs_and_fixed_notebook_health(monkeypatch, capsys):
    from uuid import UUID

    monkeypatch.setattr(canary, "uuid4", lambda: UUID(PROBE))
    batch, logs, ssm = (client(name) for name in ["batch", "logs", "ssm"])
    c = canary.configuration()
    job = {
        "jobId": PROBE,
        "jobName": "canary-" + PROBE,
        "status": "SUCCEEDED",
        "jobQueue": "jarvis-stage-queue",
        "jobDefinition": c["RP_CANARY_DEFINITION"],
        "startedAt": 1,
        "container": {"logStreamName": "canary/owned"},
    }
    with Stubber(batch) as worker, Stubber(logs) as logging, Stubber(ssm) as notebook:
        worker.add_response(
            "submit_job",
            {"jobId": PROBE, "jobName": job["jobName"]},
            {
                "jobName": job["jobName"],
                "jobQueue": "jarvis-stage-queue",
                "jobDefinition": c["RP_CANARY_DEFINITION"],
                "parameters": {},
                "retryStrategy": {"attempts": 1},
                "timeout": {"attemptDurationSeconds": 90},
                "tags": {
                    "environment": "stage",
                    "purpose": "synthetic_canary",
                    "cost_project": "operations",
                    "cost_owner": "platform",
                    "resource_class": "small",
                },
                "containerOverrides": {
                    "command": ["python", "-m", "jobs.aws_synthetic_canary", "--probe-id", PROBE]
                },
            },
        )
        for _ in range(2):
            worker.add_response("describe_jobs", {"jobs": [job]}, {"jobs": [PROBE]})
        logging.add_response(
            "filter_log_events",
            {
                "events": [
                    {
                        "message": json.dumps(
                            {
                                "msg": "platform.canary_receipt",
                                "probe_id": PROBE,
                                "checks": {"object_io": True, "secret_access": True},
                            }
                        ),
                        "timestamp": 1,
                        "logStreamName": "canary/owned",
                    }
                ]
            },
        )
        notebook.add_response(
            "send_command",
            {"Command": {"CommandId": PROBE}},
            {
                "InstanceIds": [c["RP_CANARY_NOTEBOOK_INSTANCE"]],
                "DocumentName": "jarvis-stage-notebook-status",
                "TimeoutSeconds": 60,
            },
        )
        notebook.add_response(
            "get_command_invocation",
            {
                "Status": "Success",
                "StandardOutputContent": "JARVIS_NOTEBOOK_READY\n",
            },
            {"CommandId": PROBE, "InstanceId": c["RP_CANARY_NOTEBOOK_INSTANCE"]},
        )
        session = SimpleNamespace(
            client=lambda name, **kw: {"batch": batch, "logs": logs, "ssm": ssm}[name]
        )
        result = canary.run(session=session)
    assert result["result"] == "pass" and all(result["checks"].values())
    metrics = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(metrics) == 5 and all(row["canary_result"] == 1 for row in metrics)
    assert all(PROBE not in json.dumps(row) for row in metrics)
