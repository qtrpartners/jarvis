"""Native durable run authority with typed synthetic GCP provider transport."""

import hashlib
import json
import uuid
from types import SimpleNamespace

import pytest

from jobs.common.agents import admin, runs
from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionPrepare,
    AgentRunApproval,
    AgentRunReconcile,
    AgentRunSubmission,
)
from jobs.common.agents.actions import Actions
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import ProjectError
from tests.test_agents.test_native import connect

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def prepared_run(f, monkeypatch, tmp_path, *, lost=False, retain=True):
    from google.cloud import run_v2

    request = f["request"]("alice", mode="off")
    job = run_v2.Job(
        template=run_v2.ExecutionTemplate(
            template=run_v2.TaskTemplate(
                service_account="synthetic-worker@synthetic-project.iam.gserviceaccount.com",
                containers=[
                    run_v2.Container(
                        image=request.image_reference,
                        resources=run_v2.ResourceRequirements(limits={"cpu": "2", "memory": "8Gi"}),
                        env=[
                            run_v2.EnvVar(
                                name="RP_RESOURCE_CONFIG",
                                value=f["config"].admission.model_dump_json(),
                            )
                        ],
                    )
                ],
            )
        )
    )
    profile = runs.RunProfile(
        provider="gcp",
        classification="synthetic",
        project_id="synthetic-project",
        region="us-central1",
        job_name="synthetic-research",
        submitter_email="synthetic-broker@synthetic-project.iam.gserviceaccount.com",
        worker_service_account="synthetic-worker@synthetic-project.iam.gserviceaccount.com",
        credential_file=tmp_path / "unconfigured-synthetic-key.json",
        template_sha256=hashlib.sha256(
            canonical_json(run_v2.Job.to_dict(job)["template"])
        ).hexdigest(),
        storage_uri="gs://synthetic-fixture/research",
    )
    target = tmp_path / "run-profiles.json"
    target.write_text(runs.Configuration(profiles={"synthetic": profile}).model_dump_json())
    target.chmod(0o600)
    f["service"].env["RP_AGENT_RUN_PROFILES_FILE"] = str(target)
    approval = AgentRunApproval(
        id="synthetic_approval",
        profile="synthetic",
        profile_sha256=runs.profile_hash(profile),
        request=request,
    )
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_durable_run",
            "adapter_version": "1.3.0",
            "capabilities": ("inspect.context", "run.submit"),
            "runs": (approval,),
            "retention_policy": "active_v1",
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, grant = connect(f, policy=policy)
    operation = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=grant.binding.version,
        data=AgentRunSubmission(approval=approval.id, request=request),
    )
    actions = Actions(f["service"])
    receipt = actions.prepare(token, operation) if retain else None
    execution = runs.job_name(profile, request) + "/executions/synthetic-execution"
    observed = SimpleNamespace(writes=0, calls=0, reads=0, job=job, execution=None, messages=[])

    class Jobs:
        transport = SimpleNamespace(close=lambda: None)

        def get_job(self, *, name, timeout, retry):
            assert name == runs.job_name(profile, request) and timeout == 5 and retry is None
            return observed.job

        def run_job(self, *, request, timeout, retry):
            assert timeout == 5 and retry is None
            native = run_v2.RunJobRequest(request)
            assert native.name == runs.job_name(profile, approval.request)
            observed.writes += 1
            observed.calls += 1
            observed.messages.append(native)
            container = native.overrides.container_overrides[0]
            observed.execution = run_v2.Execution(
                name=execution,
                template=run_v2.TaskTemplate(
                    service_account=profile.worker_service_account,
                    containers=[
                        run_v2.Container(
                            image=approval.request.image_reference,
                            args=container.args,
                            env=container.env,
                            resources=run_v2.ResourceRequirements(
                                limits={"cpu": "2", "memory": "8Gi"}
                            ),
                        )
                    ],
                ),
            )
            if lost:
                raise TimeoutError("synthetic submission response lost")
            return SimpleNamespace(metadata=SimpleNamespace(name=execution))

    class Executions:
        transport = SimpleNamespace(close=lambda: None)

        def get_execution(self, *, name, timeout, retry):
            assert name == execution and timeout == 5 and retry is None
            observed.reads += 1
            return observed.execution

    monkeypatch.setattr(runs, "clients", lambda *_: (Jobs(), Executions()))
    return token, operation, receipt, actions, observed, execution, target


def approve(actions, receipt):
    return actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )


def test_exact_human_approved_run_is_submitted_once_and_retained_after_workspace_stop(
    agents, monkeypatch, tmp_path
):
    f = agents
    token, operation, receipt, actions, provider, execution, _ = prepared_run(
        f, monkeypatch, tmp_path
    )
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert provider.writes == 0
    approve(actions, receipt)
    result = actions.perform(token, receipt.id)
    assert result.state == "complete" and result.result["status"] == "submitted"
    assert result.result["run_id"] == operation.data.request.run_id
    assert result.result["execution_id"] == execution
    assert actions.perform(token, receipt.id) == result and provider.writes == 1
    with f["service"].registry() as native:
        native.update(f["session"]["id"], status="stopped")
    assert actions.human("alice", "test_project", receipt.id).receipt == result
    assert provider.writes == 1 and provider.reads == 0


@pytest.mark.parametrize("change", ["request", "profile", "template", "grant", "disclosure"])
def test_changed_run_scope_or_permissions_cannot_submit(agents, monkeypatch, tmp_path, change):
    f = agents
    token, operation, receipt, actions, provider, _, path = prepared_run(f, monkeypatch, tmp_path)
    if change == "request":
        changed = operation.model_copy(
            update={
                "id": uuid.uuid4().hex,
                "data": operation.data.model_copy(
                    update={"request": operation.data.request.model_copy(update={"seed": 99})}
                ),
            }
        )
        with pytest.raises(ProjectError):
            actions.prepare(token, changed)
        return
    approve(actions, receipt)
    if change == "profile":
        data = json.loads(path.read_text())
        data["profiles"]["synthetic"]["region"] = "us-east1"
        path.write_text(json.dumps(data))
    elif change == "template":
        provider.job.template.template.service_account = (
            "foreign@synthetic-project.iam.gserviceaccount.com"
        )
    elif change == "grant":
        f["service"].revoke("alice", "test_project", receipt.grant)
    else:
        f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
        f["owner"].commit()
    try:
        value = actions.perform(token, receipt.id)
    except ProjectError:
        pass
    else:
        assert value.state == "failed"
    assert provider.writes == 0
    if change == "disclosure":
        assert actions.human("alice", "test_project", receipt.id).proposal is None


def test_unknown_submission_never_replays_and_human_readback_requires_exact_execution(
    agents, monkeypatch, tmp_path
):
    token, operation, receipt, actions, provider, execution, _ = prepared_run(
        agents, monkeypatch, tmp_path, lost=True
    )
    approve(actions, receipt)
    result = actions.perform(token, receipt.id)
    assert result.state == "uncertain" and provider.writes == 1
    assert actions.perform(token, receipt.id) == result and provider.writes == 1
    with pytest.raises(ProjectError):
        actions.prepare(token, operation.model_copy(update={"id": uuid.uuid4().hex}))
    resolve = AgentRunReconcile(request_sha256=receipt.request_sha256, execution=execution)
    with pytest.raises(ProjectError):
        actions.resolve_run("bob", "test_project", receipt.id, resolve)
    provider.execution.template.containers[0].args.append("unapproved")
    with pytest.raises(ProjectError):
        actions.resolve_run("alice", "test_project", receipt.id, resolve)
    provider.execution.template.containers[0].args.pop()
    agents["service"].revoke("alice", "test_project", receipt.grant)
    complete = actions.resolve_run("alice", "test_project", receipt.id, resolve)
    assert complete.state == "complete" and complete.result["status"] == "submitted"
    assert provider.writes == 1 and provider.reads == 2


def test_unconfigured_run_backend_never_uses_ambient_credentials(agents, monkeypatch, tmp_path):
    token, _, receipt, actions, provider, _, _ = prepared_run(agents, monkeypatch, tmp_path)
    approve(actions, receipt)
    agents["service"].env.pop("RP_AGENT_RUN_PROFILES_FILE")
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert provider.writes == 0


def test_explicit_provider_credentials_and_endpoint_ignore_ambient_identity(
    agents, monkeypatch, tmp_path
):
    from google.cloud import run_v2
    from google.oauth2 import service_account

    actual_clients = runs.clients
    _, _, _, _, _, _, path = prepared_run(agents, monkeypatch, tmp_path)
    profile = runs.Configuration.model_validate_json(path.read_text()).profiles["synthetic"]
    profile.credential_file.write_text(
        json.dumps(
            {
                "client_email": profile.submitter_email,
                "private_key": "SYNTHETIC_KEY_CANARY",
            }
        )
    )
    profile.credential_file.chmod(0o600)
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "/must-not-read-ambient-credentials")
    credential = object()

    def explicit(info, **kwargs):
        assert info["client_email"] == profile.submitter_email
        assert kwargs["always_use_jwt_access"] is True
        return credential

    def client(**kwargs):
        assert kwargs == {
            "credentials": credential,
            "client_options": {"api_endpoint": "run.googleapis.com"},
        }
        return object()

    monkeypatch.setattr(service_account.Credentials, "from_service_account_info", explicit)
    monkeypatch.setattr(run_v2, "JobsClient", client)
    monkeypatch.setattr(run_v2, "ExecutionsClient", client)
    assert len(actual_clients(profile)) == 2
    profile.credential_file.unlink()
    with pytest.raises(ProjectError, match="submitter unavailable"):
        actual_clients(profile)
