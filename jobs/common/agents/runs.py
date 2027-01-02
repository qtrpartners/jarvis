"""Explicit synthetic GCP run profile; fixed credentials and no mutation replay."""

import hashlib
import json
import re
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator

from jobs.common.agents.executor import EffectNotStarted, EffectResult
from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.models import Model, Name
from jobs.common.projects.models import Digest, ProjectConflict, ProjectUnavailable
from jobs.common.projects.publications import Publications
from jobs.common.resources import cloud_job_name, resource_class


class RunProfile(Model):
    provider: Literal["gcp"]
    classification: Literal["synthetic"]
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,62}$")
    region: str = Field(pattern=r"^[a-z0-9-]{1,32}$")
    job_name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,62}$")
    submitter_email: str = Field(pattern=r"^[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com$")
    worker_service_account: str = Field(
        pattern=r"^[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com$"
    )
    credential_file: Path
    template_sha256: Digest
    storage_uri: str = Field(pattern=r"^gs://[a-z0-9][a-z0-9._-]{2,62}/[A-Za-z0-9/_-]{1,200}$")

    @field_validator("credential_file")
    @classmethod
    def absolute_credential(cls, value):
        if not value.is_absolute():
            raise ValueError("use an explicit absolute broker credential path")
        return value


class Configuration(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    profiles: dict[Name, RunProfile] = Field(min_length=1, max_length=16)


def profile_hash(profile):
    return hashlib.sha256(canonical_json(profile.model_dump(mode="json"))).hexdigest()


def configuration(env):
    from ctl.agent_client import read_private

    try:
        return Configuration.model_validate_json(
            read_private(env["RP_AGENT_RUN_PROFILES_FILE"], 64000)
        )
    except (KeyError, ValueError, OSError):
        raise ProjectUnavailable("explicit private run profiles unavailable") from None


def selected(service, grant, data):
    approval = next((a for a in grant.policy.runs if a.id == data.approval), None)
    if approval is None or approval.request != data.request:
        raise ProjectConflict("run differs from its complete approved request")
    profile = configuration(service.env).profiles.get(approval.profile)
    if profile is None or profile_hash(profile) != approval.profile_sha256:
        raise ProjectConflict("approved run profile changed")
    if data.request.resource_class not in {"small", "medium"}:
        raise ProjectUnavailable("agent run resource class unavailable")
    return profile


def validate(service, grant, user, data):
    selected(service, grant, data)
    request = data.request
    if (request.environment, request.project, request.actor) != (
        grant.binding.environment,
        grant.binding.project,
        user.analysis.principal,
    ):
        raise ProjectConflict("run identity differs from current native authority")
    require_inputs(service, user, request)


def require_inputs(service, user, request):
    from jobs.common.data_access.models import DataAccessError

    try:
        with Publications(service.config, user, service.env) as native:
            native.store.require_inputs(request.inputs, "report")
            if any(
                "query" not in native.store.controls.rule(pin.dataset).operations
                for pin in request.inputs
            ):
                raise ProjectUnavailable("current run query permission unavailable")
    except DataAccessError:
        raise ProjectUnavailable("current run input disclosure unavailable") from None


def clients(profile):
    from google.cloud import run_v2
    from google.oauth2 import service_account

    from ctl.agent_client import read_private

    jobs = None
    try:
        value = json.loads(read_private(profile.credential_file, 16384))
        if value.get("client_email") != profile.submitter_email:
            raise ValueError
        credentials = service_account.Credentials.from_service_account_info(
            value,
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
            always_use_jwt_access=True,
        )
        options = {"api_endpoint": "run.googleapis.com"}
        jobs = run_v2.JobsClient(credentials=credentials, client_options=options)
        return jobs, run_v2.ExecutionsClient(credentials=credentials, client_options=options)
    except Exception:
        if jobs is not None:
            with suppress(Exception):
                jobs.transport.close()
        raise ProjectUnavailable("explicit run submitter unavailable") from None


def job_name(profile, request):
    return f"projects/{profile.project_id}/locations/{profile.region}/jobs/" + cloud_job_name(
        profile.job_name, request.resource_class
    )


def verify_job(profile, request, job):
    from google.cloud import run_v2

    value = run_v2.Job.to_dict(job)["template"]
    if hashlib.sha256(canonical_json(value)).hexdigest() != profile.template_sha256:
        raise EffectNotStarted("approved native job template changed")
    template = job.template.template
    if (
        len(template.containers) != 1
        or template.service_account != profile.worker_service_account
        or template.containers[0].image != request.image_reference
    ):
        raise EffectNotStarted("approved native job identity changed")


def result(profile, request, execution):
    prefix = job_name(profile, request) + "/executions/"
    if (
        not execution.startswith(prefix)
        or re.fullmatch(r"[a-z][a-z0-9-]{0,62}", execution[len(prefix) :]) is None
    ):
        raise ProjectUnavailable("run execution identity unavailable")
    return {
        "provider": "gcp",
        "run_id": request.run_id,
        "execution_id": execution,
        "request_sha256": hashlib.sha256(
            canonical_json(request.model_dump(mode="json"))
        ).hexdigest(),
        "status": "submitted",
    }


def submit(service, grant, user, proposal, guard):
    from ctl.research.backends import GCP

    data = proposal.data
    profile = selected(service, grant, data)
    validate(service, grant, user, data)
    jobs = executions = None
    started = False
    try:
        jobs, executions = clients(profile)

        class BoundJobs:
            def get_job(self, *, name, timeout):
                if name != job_name(profile, data.request):
                    raise EffectNotStarted("native run target changed")
                assert jobs is not None
                value = jobs.get_job(name=name, timeout=5, retry=None)
                verify_job(profile, data.request, value)
                return value

            def run_job(self, *, request, timeout):
                nonlocal started
                guard()
                validate(service, grant, user, data)
                if request["name"] != job_name(profile, data.request):
                    raise EffectNotStarted("native run target changed")
                started = True
                assert jobs is not None
                return jobs.run_job(request=request, timeout=5, retry=None)

        target: Any = GCP.__new__(GCP)
        profile_targets = (
            {data.request.runtime_profile.profile: profile.job_name}
            if data.request.runtime_profile
            else {}
        )
        target.config = {
            "RP_PROJECT_ID": profile.project_id,
            "RP_REGION": profile.region,
            "RP_RESEARCH_JOB_NAME": profile.job_name,
            "RP_RESEARCH_PROFILE_TARGETS": json.dumps(profile_targets),
            "RP_RESEARCH_STORAGE_URI": profile.storage_uri,
            "RP_CLOUD": "gcp",
            "RP_ENV": grant.binding.environment,
            "RP_ANALYSIS_CONFIG": user.analysis.model_dump_json(),
        }
        target.jobs = BoundJobs()
        execution = target.submit(data.request, data.request.image_reference)
        return EffectResult("complete", result(profile, data.request, execution))
    except Exception as error:
        if started:
            return EffectResult("uncertain", {"code": "run_submission_unconfirmed"})
        raise EffectNotStarted("run precondition unavailable") from error
    finally:
        for client in (jobs, executions):
            if client is not None:
                with suppress(Exception):
                    client.transport.close()


def readback(service, grant, user, proposal, execution):
    from ctl.research.backends import arguments

    data = proposal.data
    profile = selected(service, grant, data)
    validate(service, grant, user, data)
    receipt = result(profile, data.request, execution)
    jobs, executions = clients(profile)
    try:
        value = executions.get_execution(name=execution, timeout=5, retry=None)
        template = value.template
        if value.name != execution or len(template.containers) != 1:
            raise ProjectConflict("native execution scope changed")
        container = template.containers[0]
        shape = resource_class(data.request.resource_class)
        env = {item.name: item.value for item in container.env}
        if (
            container.image != data.request.image_reference
            or container.resources.limits.get("cpu") != str(shape["cpu"])
            or container.resources.limits.get("memory") != str(shape["memory_gib"]) + "Gi"
            or list(container.args) != arguments(data.request)
            or template.service_account != profile.worker_service_account
            or len(env) != len(container.env)
            or json.loads(env.get("RP_RESEARCH_REQUEST", "null"))
            != data.request.model_dump(mode="json")
        ):
            raise ProjectConflict("native execution differs from the exact approved request")
        return receipt
    except (ProjectConflict, ProjectUnavailable):
        raise
    except Exception:
        raise ProjectUnavailable("native run readback unavailable") from None
    finally:
        for client in (jobs, executions):
            with suppress(Exception):
                client.transport.close()
