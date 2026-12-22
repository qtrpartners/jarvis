"""Submission intent recovery and native lifecycle requests without cloud access."""

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ctl.research import backends, service
from ctl.research.scaffold import initialize
from jobs.common.research.api import prepare
from jobs.common.research.fixture import seed
from jobs.common.research.models import ResearchError


@pytest.fixture
def submission(tmp_path, monkeypatch):
    root = tmp_path / "project"
    initialize(root, "alpha", "alice")
    env = seed(tmp_path / "fixture", "alpha", "alice")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    request = prepare(root, date(2026, 12, 20), image_digest="sha256:" + "a" * 64)
    return request, env


def test_ambiguous_submit_preserves_intent_and_prevents_retry(submission, tmp_path, monkeypatch):
    request, env = submission
    target = Mock()
    target.submit.side_effect = TimeoutError("lost response")
    monkeypatch.setattr(service, "backend", lambda *args: target)
    receipt = tmp_path / "receipt.json"
    with pytest.raises(TimeoutError):
        service.submit(request, request.image_reference, "local", env, receipt)
    assert json.loads(receipt.read_text())["status"] == "submitting"
    with pytest.raises(ResearchError, match="unresolved"):
        service.load(receipt)
    with pytest.raises(ResearchError, match="already exists"):
        service.submit(request, request.image_reference, "local", env, receipt)
    target.submit.assert_called_once()


def test_gcp_native_request_and_lifecycle(submission):
    from google.cloud import run_v2

    request, env = submission
    config = env | {
        "RP_PROJECT_ID": "example",
        "RP_REGION": "us-central1",
        "RP_RESEARCH_JOB_NAME": "research-analysis",
    }
    target = backends.GCP.__new__(backends.GCP)
    target.config, target.jobs, target.executions = config, Mock(), Mock()
    name = "projects/example/locations/us-central1/jobs/research-analysis"
    target.jobs.get_job.return_value = run_v2.Job(
        template=run_v2.ExecutionTemplate(
            template=run_v2.TaskTemplate(
                containers=[
                    run_v2.Container(
                        image=request.image_reference,
                        resources=run_v2.ResourceRequirements(limits={"cpu": "2", "memory": "8Gi"}),
                        env=[
                            run_v2.EnvVar(
                                name="RP_RESOURCE_CONFIG", value=env["RP_RESOURCE_CONFIG"]
                            )
                        ],
                    )
                ]
            )
        )
    )
    identifier = name + "/executions/test-001"
    target.jobs.run_job.return_value = SimpleNamespace(metadata=SimpleNamespace(name=identifier))
    assert target.submit(request, request.image_reference) == identifier
    # Typed protobuf construction checks field names, override structure and duration encoding.
    native = run_v2.RunJobRequest(target.jobs.run_job.call_args.kwargs["request"])
    assert native.overrides.timeout.total_seconds() == 3630
    assert native.overrides.container_overrides[0].args[1] == "research"
    target.executions.get_execution.return_value = run_v2.Execution(
        succeeded_count=1, completion_time="2026-12-20T12:00:00Z"
    )
    assert target.status(identifier) == "succeeded"
    target.cancel(identifier)
    target.executions.cancel_execution.assert_called_once_with(name=identifier, timeout=30)
    target.jobs.get_job.return_value.template.template.containers[0].image = "wrong"
    with pytest.raises(ResearchError, match="requested image"):
        target.submit(request, request.image_reference)


def test_aws_overrides_no_retry_and_running_cancel(submission):
    request, env = submission
    target = backends.AWS.__new__(backends.AWS)
    target.config = env | {
        "RP_RESEARCH_JOB_NAME": "research-analysis",
        "RP_BATCH_JOB_QUEUE": "approved-queue",
    }
    target.client = Mock()
    target.client.describe_job_definitions.return_value = {
        "jobDefinitions": [
            {
                "revision": 1,
                "jobDefinitionArn": "approved-definition:1",
                "containerProperties": {"image": request.image_reference},
            }
        ]
    }
    target.client.submit_job.return_value = {"jobId": "native-id"}
    assert target.submit(request, request.image_reference) == "native-id"
    native = target.client.submit_job.call_args.kwargs
    assert native["retryStrategy"] == {"attempts": 1}
    assert native["tags"]["cost_owner"] == "alice"
    assert native["containerOverrides"]["resourceRequirements"] == [
        {"type": "VCPU", "value": "2"},
        {"type": "MEMORY", "value": "8192"},
    ]
    target.client.describe_jobs.return_value = {"jobs": [{"status": "RUNNING"}]}
    target.cancel("native-id")
    target.client.terminate_job.assert_called_once()
    target.client.describe_jobs.return_value = {
        "jobs": [{"status": "FAILED", "statusReason": "research user cancellation"}]
    }
    assert target.status("native-id") == "cancelled"


def test_azure_dedicated_identity_and_lifecycle(submission):
    pytest.importorskip("azure.mgmt.containerinstance")
    request, env = submission
    target = backends.Azure.__new__(backends.Azure)
    target.config = env | {
        "RP_REGION": "eastus",
        "RP_RESOURCE_GROUP": "research",
        "RP_AZURE_RESEARCH_IDENTITY_ID": "/identities/research",
        "RP_AZURE_RESEARCH_IDENTITY_CLIENT_ID": "research-client",
        "RP_AZURE_MANAGED_IDENTITY_CLIENT_ID": "notebook-client",
        "RP_AZURE_ACI_SUBNET_ID": "/subnets/research",
    }
    target.client = Mock()
    name = target.submit(request, request.image_reference)
    group = target.client.container_groups.begin_create_or_update.call_args.args[2]
    assert list(group.identity.user_assigned_identities) == ["/identities/research"]
    assert group.restart_policy == "Never"
    assert group.containers[0].resources.requests.memory_in_gb == 8
    worker_env = {item.name: item.value for item in group.containers[0].environment_variables}
    assert worker_env["RP_AZURE_MANAGED_IDENTITY_CLIENT_ID"] == "research-client"
    target.client.container_groups.get.return_value = SimpleNamespace(
        instance_view=SimpleNamespace(state="Stopped")
    )
    assert target.status(name) == "cancelled"
    target.cancel(name)
    target.client.container_groups.stop.assert_called_once_with("research", name)
