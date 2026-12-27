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


def test_gcp_profile_gpu_requires_reviewed_exact_native_target(submission):
    from google.cloud import run_v2

    from jobs.common import profiles
    from jobs.common.research.models import ResearchRequest

    original, env = submission
    packages = {name: "1" for name in profiles.POLICY["profiles"]["gpu"]["required"]}
    identity = profiles.ProfileIdentity(
        profile="gpu",
        cloud="gcp",
        architecture="amd64",
        policy_hash=profiles.digest(profiles.POLICY),
        lock_hash=original.dependency_lock_hash,
        inventory=packages,
        inventory_hash=profiles.digest(packages),
    )
    request = ResearchRequest.model_validate(
        original.model_dump()
        | {
            "resource_class": "gpu-l4",
            "runtime_profile": identity,
        }
    )
    target = backends.GCP.__new__(backends.GCP)
    target.config = env | {
        "RP_PROJECT_ID": "example",
        "RP_REGION": "us-central1",
        "RP_CLOUD": "gcp",
    }
    source = {
        "plugin": "postgresql",
        "host": "admission.example.invalid",
        "database": "admission",
        "user": "writer",
        "sslmode": "verify-full",
        "credential_env": "TEST_ONLY_AUTH",
    }
    policy = json.loads(env["RP_ANALYSIS_CONFIG"])
    policy["audit"] = source
    target.config["RP_ANALYSIS_CONFIG"] = json.dumps(policy)
    target.config["RP_RESOURCE_CONFIG"] = json.dumps({"state": source, "managed": True})
    target.jobs, target.executions = Mock(), Mock()
    with pytest.raises(ResearchError, match="reviewed GCP target"):
        target.submit(request, request.image_reference)
    target.jobs.get_job.assert_not_called()
    target.config["RP_RESEARCH_PROFILE_TARGETS"] = '{"gpu":"research-gpu"}'
    target.config["RP_REGION"] = "europe-west1"
    with pytest.raises(ResearchError, match="region"):
        target.submit(request, request.image_reference)
    target.jobs.get_job.assert_not_called()
    target.config["RP_REGION"] = "us-central1"
    task = run_v2.TaskTemplate(
        containers=[
            run_v2.Container(
                image=request.image_reference,
                resources=run_v2.ResourceRequirements(
                    limits={"cpu": "4", "memory": "16Gi", "nvidia.com/gpu": "1"}
                ),
            )
        ],
        node_selector=run_v2.NodeSelector(accelerator="nvidia-l4"),
        gpu_zonal_redundancy_disabled=True,
    )
    target.jobs.get_job.return_value = run_v2.Job(template=run_v2.ExecutionTemplate(template=task))
    name = "projects/example/locations/us-central1/jobs/research-gpu-gpu-l4"
    target.jobs.run_job.return_value = SimpleNamespace(
        metadata=SimpleNamespace(name=name + "/executions/owned-001")
    )
    assert target.submit(request, request.image_reference) == name + "/executions/owned-001"
    target.jobs.get_job.assert_called_once_with(name=name, timeout=30)
    native = run_v2.RunJobRequest(target.jobs.run_job.call_args.kwargs["request"])
    assert native.overrides.timeout.total_seconds() == 930
    assert native.overrides.container_overrides[0].args[1] == "research"
    deployed = target.jobs.get_job.return_value.template.template
    for field, value in (("cpu", "2"), ("memory", "8Gi"), ("nvidia.com/gpu", "0")):
        previous = deployed.containers[0].resources.limits[field]
        deployed.containers[0].resources.limits[field] = value
        with pytest.raises(ResearchError, match="sizing"):
            target.submit(request, request.image_reference)
        deployed.containers[0].resources.limits[field] = previous
    deployed.node_selector.accelerator = "nvidia-tesla-t4"
    with pytest.raises(ResearchError, match="accelerator"):
        target.submit(request, request.image_reference)
    target.jobs.run_job.assert_called_once()
