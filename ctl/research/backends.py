"""Provider lifecycle adapters for versioned research images; no market-data I/O."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from typing import Any

from ctl.host_platform import container_user, local_environment
from jobs.common.analysis import AnalysisPolicy
from jobs.common.research.models import ResearchError, ResearchRequest
from jobs.common.resources import AdmissionConfig, cloud_job_name, cost_labels, resource_class


def command(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=120)
    if result.returncode:
        if args[:2] == ["docker", "build"]:
            raise ResearchError("research image build failed:\n" + result.stderr[-4000:])
        raise ResearchError("research backend command failed; inspect provider/container logs")
    return result.stdout.strip()


def environment(request: ResearchRequest, config: dict[str, str]) -> dict[str, str]:
    keys = (
        "RP_ENV",
        "RP_CLOUD",
        "RP_STORAGE_URI",
        "RP_SCRATCH_URI",
        "RP_LOCAL_ROOT",
        "RP_ANALYSIS_CONFIG",
        "RP_DATA_QUARANTINE_CONFIG",
        "RP_RESOURCE_CONFIG",
        "RP_COST_PROJECT",
        "RP_COST_OWNER",
        "RP_PROJECT_ID",
        "RP_REGION",
        "RP_AZURE_KEY_VAULT_URI",
        "RP_AZURE_MANAGED_IDENTITY_CLIENT_ID",
    )
    values = {key: config[key] for key in keys if config.get(key)}
    if config.get("RP_RESEARCH_RESOURCE_CONFIG"):
        values["RP_RESOURCE_CONFIG"] = config["RP_RESEARCH_RESOURCE_CONFIG"]
    if request.runtime_profile is not None:
        cloud = config.get("RP_CLOUD")
        if cloud and cloud != request.runtime_profile.cloud:
            raise ResearchError("research runtime profile belongs to another provider")
    policy = AnalysisPolicy.from_env(values)
    AdmissionConfig.from_env(values)
    if (policy.environment, policy.project, policy.principal) != (
        request.environment,
        request.project,
        request.actor,
    ):
        raise ResearchError("submission identity differs from governed analysis profile")
    if config.get("RP_RESEARCH_STORAGE_URI"):
        values["RP_STORAGE_URI"] = config["RP_RESEARCH_STORAGE_URI"]
    values |= {
        "RP_COST_OWNER": request.actor.lower(),
        "RP_COST_PROJECT": request.project.lower(),
        "RP_RESEARCH_REQUEST": request.model_dump_json(),
        "RP_RESOURCE_CLASS": request.resource_class,
        "RP_IMAGE_DIGEST": request.image_digest,
        "RP_ANALYSIS_MODE": "governed",
    }
    return values


def arguments(request: ResearchRequest) -> list[str]:
    return ["job", "research", "--date", request.run_date.isoformat(), "--run-id", request.run_id]


class Local:
    def __init__(self, config: dict[str, str]):
        self.config = config

    def submit(self, request: ResearchRequest, image: str) -> str:
        values = environment(request, self.config)
        identity = json.loads(command(["docker", "image", "inspect", image]))[0]["Id"]
        if identity != request.image_digest:
            raise ResearchError("local image differs from its immutable ID")
        try:
            values, mount_args = local_environment(values)
        except ValueError as exc:
            raise ResearchError(str(exc)) from None
        shape = resource_class(request.resource_class)
        args = [
            "docker",
            "run",
            "--detach",
            "--name",
            "research-" + request.run_id,
            "--cpus",
            str(shape["cpu"]),
            "--memory",
            f"{shape['memory_gib']}g",
            "--memory-swap",
            f"{shape['memory_gib']}g",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=128m",
            "--user",
            container_user(),
            "--network",
            self.config.get("RP_RESEARCH_DOCKER_NETWORK", "none"),
        ]
        if request.resource_class == "gpu-l4":
            raise ResearchError("GPU v1 requires the qualified GCP backend")
        args += mount_args
        for key, value in cost_labels(request.resource_class, values).items():
            args += ["--label", f"{key}={value}"]
        from ctl.commands._util import private_environment_file

        with private_environment_file(values) as runtime:
            command([*args, "--env-file", str(runtime), image, *arguments(request)])
        return "research-" + request.run_id

    def status(self, identifier: str) -> str:
        state = json.loads(command(["docker", "inspect", identifier]))[0]["State"]
        if state["Running"]:
            return "running"
        if state["Status"] in {"created", "restarting"}:
            return "pending"
        return (
            "succeeded"
            if state["ExitCode"] == 0
            else "cancelled"
            if state["ExitCode"] in (137, 143)
            else "failed"
        )

    def timing(self, identifier: str) -> tuple:
        details = json.loads(command(["docker", "inspect", identifier]))[0]

        def stamp(raw):
            return (
                datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if raw and not raw.startswith("0001-")
                else None
            )

        return (
            stamp(details["Created"]),
            stamp(details["State"].get("StartedAt")),
            stamp(details["State"].get("FinishedAt")),
        )

    def logs(self, identifier: str) -> str:
        result = subprocess.run(
            ["docker", "logs", "--tail", "100", identifier],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode:
            raise ResearchError("container logs unavailable")
        return result.stdout + result.stderr

    def cancel(self, identifier: str) -> None:
        command(["docker", "stop", "--time", "30", identifier])


class GCP:
    def __init__(self, config: dict[str, str]):
        from google.cloud import run_v2

        self.config, self.jobs, self.executions = (
            config,
            run_v2.JobsClient(),
            run_v2.ExecutionsClient(),
        )

    def timing(self, identifier: str) -> tuple:
        value = self.executions.get_execution(name=identifier, timeout=30)
        started = next(
            (
                condition.last_transition_time
                for condition in value.conditions
                if condition.type_ == "Started"
                and getattr(condition.state, "name", "") == "CONDITION_SUCCEEDED"
            ),
            None,
        )
        return value.create_time, started, value.completion_time

    def measured_allocation(self, identifier: str, request: ResearchRequest) -> dict:
        value = self.executions.get_execution(name=identifier, timeout=30)
        container = value.template.containers[0]
        recorded = next(
            (item.value for item in container.env if item.name == "RP_RESEARCH_REQUEST"), None
        )
        if recorded is None or ResearchRequest.model_validate_json(recorded) != request:
            raise ResearchError("native execution differs from the owned research request")
        shape = resource_class(request.resource_class)
        if (
            container.image != request.image_reference
            or container.resources.limits.get("cpu") != str(shape["cpu"])
            or container.resources.limits.get("memory") != str(shape["memory_gib"]) + "Gi"
        ):
            raise ResearchError("native execution allocation differs from the research request")
        actual_gpu = container.resources.limits.get("nvidia.com/gpu", "0")
        if actual_gpu != ("1" if request.resource_class == "gpu-l4" else "0"):
            raise ResearchError("native accelerator allocation differs from the research request")
        if (
            request.resource_class == "gpu-l4"
            and value.template.node_selector.accelerator != "nvidia-l4"
        ):
            raise ResearchError("native accelerator hardware is not qualified")
        return {
            "cpu": shape["cpu"],
            "memory_gib": shape["memory_gib"],
            "gpu": int(request.resource_class == "gpu-l4"),
            "source": "gcp_execution_readback",
        }

    def submit(self, request: ResearchRequest, image: str) -> str:
        base = self.config.get("RP_RESEARCH_JOB_NAME", "")
        if request.runtime_profile is not None:
            targets = json.loads(self.config.get("RP_RESEARCH_PROFILE_TARGETS", "{}"))
            base = targets.get(request.runtime_profile.profile)
            if not isinstance(base, str) or not __import__("re").fullmatch(
                r"[a-z][a-z0-9-]{0,62}", base
            ):
                raise ResearchError("profile has no reviewed GCP target")
        if request.resource_class == "gpu-l4" and self.config["RP_REGION"] != "us-central1":
            raise ResearchError("GPU v1 region is not qualified")
        name = (
            f"projects/{self.config['RP_PROJECT_ID']}/locations/{self.config['RP_REGION']}/jobs/"
            + cloud_job_name(base, request.resource_class)
        )
        job = self.jobs.get_job(name=name, timeout=30)
        if job.template.template.containers[0].image != image:
            raise ResearchError("research target is not deployed with the requested image")
        limits = job.template.template.containers[0].resources.limits
        shape = resource_class(request.resource_class)
        if (
            limits.get("cpu") != str(shape["cpu"])
            or limits.get("memory") != f"{shape['memory_gib']}Gi"
        ):
            raise ResearchError("research job definition has incorrect resource sizing")
        if request.resource_class == "gpu-l4" and (
            limits.get("nvidia.com/gpu") != "1"
            or job.template.template.node_selector.accelerator != "nvidia-l4"
            or not job.template.template.gpu_zonal_redundancy_disabled
        ):
            raise ResearchError("research job has unqualified accelerator sizing")
        effective = dict(self.config)
        server = {item.name: item.value for item in job.template.template.containers[0].env}
        if server.get("RP_RESOURCE_CONFIG"):
            effective["RP_RESOURCE_CONFIG"] = server["RP_RESOURCE_CONFIG"]
        operation = self.jobs.run_job(
            request={
                "name": name,
                "overrides": {
                    "container_overrides": [
                        {
                            "args": arguments(request),
                            "env": [
                                {"name": key, "value": value}
                                for key, value in environment(request, effective).items()
                            ],
                        }
                    ],
                    "task_count": 1,
                    "timeout": f"{shape['timeout_seconds'] + 30}s",
                },
            },
            timeout=30,
        )
        execution = operation.metadata.name
        if not execution or not execution.startswith(name + "/executions/"):
            raise ResearchError(
                "submission has no resolved execution ID; inspect provider operation"
            )
        return execution

    def status(self, identifier: str) -> str:
        execution = self.executions.get_execution(name=identifier, timeout=30)
        if execution.cancelled_count:
            return "cancelled"
        if execution.completion_time:
            return (
                "succeeded"
                if execution.succeeded_count and not execution.failed_count
                else "failed"
            )
        return "running"

    def logs(self, identifier: str) -> str:
        from google.cloud import logging_v2

        project = self.config["RP_PROJECT_ID"]
        entries = logging_v2.Client(project=project).list_entries(
            resource_names=[self.config["RP_RESEARCH_LOG_VIEW"]],
            filter_=(
                'resource.type="cloud_run_job" AND '
                f'labels."run.googleapis.com/execution_name"="{identifier.rsplit("/", 1)[-1]}"'
            ),
            max_results=100,
            order_by=logging_v2.DESCENDING,
        )
        return "\n".join(str(entry.payload) for entry in entries)

    def cancel(self, identifier: str) -> None:
        self.executions.cancel_execution(name=identifier, timeout=30)


class AWS:
    def __init__(self, config: dict[str, str]):
        import boto3

        self.config = config
        self.client = boto3.client("batch", region_name=config["RP_REGION"])

    def submit(self, request: ResearchRequest, image: str) -> str:
        definitions = self.client.describe_job_definitions(
            jobDefinitionName=self.config["RP_RESEARCH_JOB_NAME"], status="ACTIVE"
        )["jobDefinitions"]
        if not definitions:
            raise ResearchError("no active research Batch definition")
        definition = max(definitions, key=lambda value: value["revision"])
        if definition["containerProperties"]["image"] != image:
            raise ResearchError("research Batch definition differs from requested image")
        shape = resource_class(request.resource_class)
        effective = dict(self.config)
        server = {
            item["name"]: item["value"]
            for item in definition["containerProperties"].get("environment", [])
        }
        if server.get("RP_RESOURCE_CONFIG"):
            effective["RP_RESOURCE_CONFIG"] = server["RP_RESOURCE_CONFIG"]
        result = self.client.submit_job(
            jobName="research-" + request.run_id,
            jobDefinition=definition["jobDefinitionArn"],
            jobQueue=self.config["RP_BATCH_JOB_QUEUE"],
            containerOverrides={
                "command": arguments(request),
                "environment": [
                    {"name": key, "value": value}
                    for key, value in environment(request, effective).items()
                ],
                "resourceRequirements": [
                    {"type": "VCPU", "value": str(shape["cpu"])},
                    {"type": "MEMORY", "value": str(shape["memory_gib"] * 1024)},
                ],
            },
            timeout={"attemptDurationSeconds": shape["timeout_seconds"] + 30},
            retryStrategy={"attempts": 1},
            tags=cost_labels(request.resource_class, environment(request, effective))
            | {"component": "research-analysis"},
        )
        return result["jobId"]

    def describe(self, identifier: str) -> dict:
        jobs = self.client.describe_jobs(jobs=[identifier])["jobs"]
        if len(jobs) != 1:
            raise ResearchError("research Batch job not found")
        return jobs[0]

    def timing(self, identifier: str) -> tuple:
        value = self.describe(identifier)
        return tuple(
            datetime.fromtimestamp(value[key] / 1000, UTC) if value.get(key) else None
            for key in ("createdAt", "startedAt", "stoppedAt")
        )

    def status(self, identifier: str) -> str:
        job = self.describe(identifier)
        status = job["status"]
        if status == "FAILED" and "research user cancellation" in job.get("statusReason", ""):
            return "cancelled"
        return {"SUCCEEDED": "succeeded", "FAILED": "failed", "RUNNING": "running"}.get(
            status, "pending"
        )

    def logs(self, identifier: str) -> str:
        import boto3

        stream = self.describe(identifier).get("container", {}).get("logStreamName")
        if not stream:
            return ""
        logs = boto3.client("logs", region_name=self.config["RP_REGION"])
        return "\n".join(
            item["message"]
            for item in logs.get_log_events(
                logGroupName=self.config["RP_RESEARCH_LOG_GROUP"],
                logStreamName=stream,
                limit=100,
                startFromHead=False,
            )["events"]
        )

    def cancel(self, identifier: str) -> None:
        if self.describe(identifier)["status"] in {"STARTING", "RUNNING"}:
            self.client.terminate_job(jobId=identifier, reason="research user cancellation")
        else:
            self.client.cancel_job(jobId=identifier, reason="research user cancellation")


class Azure:
    def __init__(self, config: dict[str, str]):
        from azure.identity import DefaultAzureCredential
        from azure.mgmt.containerinstance import ContainerInstanceManagementClient

        self.config = config
        self.client = ContainerInstanceManagementClient(
            DefaultAzureCredential(), config["RP_SUBSCRIPTION_ID"]
        )

    def submit(self, request: ResearchRequest, image: str) -> str:
        from azure.mgmt.containerinstance import models

        shape = resource_class(request.resource_class)
        name = "research-" + request.run_id
        identity = self.config["RP_AZURE_RESEARCH_IDENTITY_ID"]
        effective = dict(self.config)
        effective.pop("RP_AZURE_MANAGED_IDENTITY_CLIENT_ID", None)
        if self.config.get("RP_AZURE_RESEARCH_IDENTITY_CLIENT_ID"):
            effective["RP_AZURE_MANAGED_IDENTITY_CLIENT_ID"] = self.config[
                "RP_AZURE_RESEARCH_IDENTITY_CLIENT_ID"
            ]
        group = models.ContainerGroup(
            location=self.config["RP_REGION"],
            os_type="Linux",
            restart_policy="Never",
            containers=[
                models.Container(
                    name="research",
                    image=image,
                    command=arguments(request),
                    resources=models.ResourceRequirements(
                        requests=models.ResourceRequests(
                            cpu=shape["cpu"], memory_in_gb=shape["memory_gib"]
                        )
                    ),
                    environment_variables=[
                        models.EnvironmentVariable(name=key, value=value)
                        for key, value in environment(request, effective).items()
                    ],
                )
            ],
            identity=models.ContainerGroupIdentity(
                type="UserAssigned",
                user_assigned_identities={identity: models.UserAssignedIdentities()},
            ),
            subnet_ids=[models.ContainerGroupSubnetId(id=self.config["RP_AZURE_ACI_SUBNET_ID"])],
            image_registry_credentials=[
                models.ImageRegistryCredential(server=image.split("/")[0], identity=identity)
            ],
            tags=cost_labels(request.resource_class, environment(request, self.config)),
        )
        self.client.container_groups.begin_create_or_update(
            self.config["RP_RESOURCE_GROUP"], name, group
        )
        return name

    def status(self, identifier: str) -> str:
        group = self.client.container_groups.get(self.config["RP_RESOURCE_GROUP"], identifier)
        if group.instance_view and group.instance_view.state == "Stopped":
            return "cancelled"
        if group.provisioning_state == "Failed":
            return "failed"
        state = (
            group.containers[0].instance_view.current_state
            if group.containers[0].instance_view
            else None
        )
        if state and state.state == "Terminated":
            return "succeeded" if state.exit_code == 0 else "failed"
        return "running"

    def logs(self, identifier: str) -> str:
        return (
            self.client.containers.list_logs(
                self.config["RP_RESOURCE_GROUP"], identifier, "research", tail=100
            ).content
            or ""
        )

    def cancel(self, identifier: str) -> None:
        self.client.container_groups.stop(self.config["RP_RESOURCE_GROUP"], identifier)


class AzureApps:
    """Research keeps its own image, policy, ledger identity and artifact scope."""

    def __init__(self, config: dict[str, str]):
        from ctl.azure_jobs import controller_environment

        self.config = controller_environment(config)

    def submit(self, request: ResearchRequest, image: str) -> str:
        from ctl.azure_jobs import connected

        # The reviewed server policy owns readers, audit, storage and admission.
        # A native caller supplies pinned request metadata, not worker credentials.
        dynamic = {
            "RP_RESEARCH_REQUEST": request.model_dump_json(),
            "RP_IMAGE_DIGEST": request.image_digest,
            "RP_ANALYSIS_MODE": "governed",
            "RP_COST_OWNER": request.actor.lower(),
            "RP_COST_PROJECT": request.project.lower(),
        }
        with connected(self.config, request.resource_class, kind="research") as jobs:
            if jobs.accepted.image != image:
                raise ResearchError("research image differs from accepted Azure job")
            return jobs.start(arguments(request), dynamic)

    def _class(self, identifier: str) -> str:
        from ctl.azure_jobs import accepted_job

        for name in ("small", "medium", "large-memory"):
            try:
                accepted = accepted_job(self.config, name, kind="research")
                accepted.execution_id(identifier)
                return name
            except ValueError:
                continue
            except RuntimeError:
                continue
        raise ResearchError("execution does not belong to an accepted research job")

    def status(self, identifier: str) -> str:
        from ctl.azure_jobs import connected

        with connected(self.config, self._class(identifier), kind="research") as jobs:
            return jobs.status(identifier)

    def logs(self, identifier: str) -> str:
        from ctl.azure_jobs import connected

        with connected(self.config, self._class(identifier), kind="research") as jobs:
            return jobs.logs(identifier)

    def cancel(self, identifier: str) -> None:
        from ctl.azure_jobs import connected

        with connected(self.config, self._class(identifier), kind="research") as jobs:
            jobs.cancel(identifier)


def backend(name: str, config: dict[str, str]) -> Any:
    try:
        cls = {"local": Local, "gcp": GCP, "aws": AWS, "azure": Azure}[name]
    except KeyError:
        raise ResearchError("unsupported research backend") from None
    if name == "azure":
        from ctl.azure_jobs import service

        if service(config) == "container-apps-jobs":
            return AzureApps(config)
    return cls(config)
