"""Real locked Airflow operator/hook and AWS SDK shapes; no cloud execution."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("airflow.providers.amazon")
boto3 = pytest.importorskip("boto3")
from airflow.exceptions import AirflowException  # noqa: E402
from airflow.providers.amazon.aws.hooks.batch_client import BatchClientHook  # noqa: E402
from airflow.providers.amazon.aws.links.batch import BatchJobDetailsLink  # noqa: E402
from botocore.stub import Stubber  # noqa: E402

from dags._providers import dispatch_aws  # noqa: E402
from jobs.common.resources import cost_labels, resource_class  # noqa: E402


@pytest.mark.parametrize("name", ["small", "medium", "large-memory"])
@pytest.mark.parametrize("terminal", ["SUCCEEDED", "FAILED"])
def test_actual_operator_sends_class_envelope_and_observes_terminal_state(
    name, terminal, monkeypatch
):
    monkeypatch.setenv("RP_ENV", "stage")
    monkeypatch.setenv("RP_REGION", "us-east-1")
    monkeypatch.setenv("RP_BATCH_JOB_NAME", "research-job")
    monkeypatch.setenv(
        "RP_BATCH_JOB_DEFINITION",
        "arn:aws:batch:us-east-1:123456789012:job-definition/research-job:4",
    )
    monkeypatch.setenv("RP_BATCH_JOB_QUEUE", "stage-queue")
    monkeypatch.setenv("RP_COST_PROJECT", "jarvis")
    monkeypatch.setenv("RP_COST_OWNER", "research")
    client = boto3.client(
        "batch",
        region_name="us-east-1",
        aws_access_key_id="fixture",
        aws_secret_access_key="fixture",
    )
    shape = resource_class(name)
    args = ["job", "staging_probe", "--date", "2000-01-01"]
    environment = {
        "RP_RESOURCE_CLASS": name,
        "RP_RESOURCE_CONFIG": json.dumps(
            {"initialize": False, "state": {"plugin": "postgresql", "secret_id": "reference"}}
        ),
    }
    operator = dispatch_aws("fixture", args, environment, name)
    assert operator.wait_for_completion is True and operator.deferrable is False
    expected = {
        "jobName": "research-job-fixture",
        "jobDefinition": "arn:aws:batch:us-east-1:123456789012:job-definition/research-job:4",
        "jobQueue": "stage-queue",
        "containerOverrides": {
            "command": args,
            "environment": [{"name": key, "value": value} for key, value in environment.items()],
            "resourceRequirements": [
                {"type": "VCPU", "value": str(shape["cpu"])},
                {"type": "MEMORY", "value": str(shape["memory_gib"] * 1024)},
            ],
        },
        "retryStrategy": {"attempts": 1},
        "parameters": {},
        "tags": cost_labels(name),
        "timeout": {"attemptDurationSeconds": shape["timeout_seconds"] + 30},
    }
    hook = BatchClientHook(aws_conn_id=None, region_name="us-east-1", status_retries=1)
    monkeypatch.setattr(hook, "get_conn", lambda: client)
    monkeypatch.setattr(hook, "delay", lambda *args: None)
    hook.__dict__["conn"] = client
    # Only Airflow UI persistence is isolated; dispatch/poll/failure logic is real.
    operator.__dict__["hook"] = hook
    monkeypatch.setattr(BatchJobDetailsLink, "persist", lambda **kwargs: None)
    monkeypatch.setattr(operator, "_persist_links", lambda context: None)
    monkeypatch.setattr(operator, "_persist_cloudwatch_link", lambda context: None)
    job_id = "00000000-0000-0000-0000-000000000001"
    details = {
        "jobId": job_id,
        "jobName": "research-job-fixture",
        "jobQueue": "stage-queue",
        "jobDefinition": "definition:1",
        "status": terminal,
        "startedAt": 1,
    }
    with Stubber(client) as stub:
        stub.add_response(
            "submit_job", {"jobId": job_id, "jobName": "research-job-fixture"}, expected
        )
        # Real hook polls running, terminal completion, then checks success.
        for _ in range(3):
            stub.add_response("describe_jobs", {"jobs": [details]}, {"jobs": [job_id]})
        if terminal == "FAILED":
            with pytest.raises(AirflowException, match="failed"):
                operator.execute({})
        else:
            assert operator.execute({}) == job_id
            stub.assert_no_pending_responses()
