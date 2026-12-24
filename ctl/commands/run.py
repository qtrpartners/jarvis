"""Run a governed batch attempt locally or on a cloud batch service."""

from __future__ import annotations

import json
import shlex
import subprocess
import uuid
from pathlib import Path

import typer

from ctl.commands._util import (
    deployment_env,
    detect_cloud,
    eprint,
    load_env,
    resolve_tag,
    sh,
)
from ctl.host_platform import container_user, local_runtime
from ctl.release import resolve_digest
from jobs.common.resources import (
    AdmissionConfig,
    cloud_job_name,
    cost_labels,
    resource_class,
    select_class,
)


def run(
    module: str = typer.Argument(..., help="Job module name, e.g. pull_ohlcv"),
    date: str = typer.Option(..., "--date", help="Logical date, YYYY-MM-DD."),
    remote: bool = typer.Option(False, help="Execute on the batch service instead of locally."),
    force: bool = typer.Option(False, help="Recompute even if the partition is complete."),
    tag: str | None = typer.Option(None, help="Image tag. Defaults to the short git SHA."),
    resource: str | None = typer.Option(
        None, "--resource-class", help="Reviewed named sizing class."
    ),
) -> None:
    """One resource policy covers manual runs and scheduled jobs."""
    env = load_env()
    name = select_class(module, resource)
    shape, labels = resource_class(name), cost_labels(name, env)
    if remote and detect_cloud(env) == "azure":
        from ctl.azure_jobs import BATCH_PARAMETER_KEYS, connected, service, start_recorded

        if service(env) == "container-apps-jobs":
            args = ["job", module, "--date", date] + (["--force"] if force else [])
            receipt = Path(env.get("RP_AZURE_INTENT_DIRECTORY", ".runtime/azure-intents")) / (
                uuid.uuid4().hex + ".json"
            )
            eprint(f"Azure submission intent: {receipt.resolve()}")
            parameters = {key: value for key, value in env.items() if key in BATCH_PARAMETER_KEYS}
            with connected(env, name) as jobs:
                identifier = start_recorded(jobs, args, parameters, receipt)
            typer.echo(identifier)
            return
    config = AdmissionConfig.from_env(env)
    args = ["job", module, "--date", date] + (["--force"] if force else [])
    overrides = {
        key: value
        for key, value in deployment_env(env).items()
        if key.startswith(("RP_DATA_", "RP_DERIVED_", "RP_VAR_", "RP_RESOURCE_", "RP_COST_"))
    }
    overrides["RP_RESOURCE_CLASS"] = name
    duration = shape["timeout_seconds"] + 30
    if remote:
        cloud = detect_cloud(env)
        job = env.get("RP_BATCH_JOB_NAME", "research-job")
        if config.state.plugin != "postgresql":
            raise ValueError("remote runs require shared PostgreSQL admission")
        if cloud == "gcp":
            separator = "~"
            if any(separator in value for value in overrides.values()):
                raise ValueError("runtime configuration cannot contain the gcloud delimiter '~'")
            sh(
                [
                    "gcloud",
                    "run",
                    "jobs",
                    "execute",
                    cloud_job_name(job, name),
                    "--region",
                    env["RP_REGION"],
                    "--project",
                    env["RP_PROJECT_ID"],
                    "--args",
                    ",".join(args),
                    "--tasks",
                    "1",
                    "--task-timeout",
                    f"{duration}s",
                    "--update-env-vars",
                    "^~^" + "~".join(f"{k}={v}" for k, v in overrides.items()),
                    "--wait",
                ]
            )
        elif cloud == "aws":
            sh(
                [
                    "aws",
                    "batch",
                    "submit-job",
                    "--job-name",
                    f"{job}-{module}-{date}",
                    "--job-definition",
                    job,
                    "--job-queue",
                    env["RP_BATCH_JOB_QUEUE"],
                    "--region",
                    env["RP_REGION"],
                    "--container-overrides",
                    json.dumps(
                        {
                            "command": args,
                            "environment": [{"name": k, "value": v} for k, v in overrides.items()],
                            "resourceRequirements": [
                                {"type": "VCPU", "value": str(shape["cpu"])},
                                {"type": "MEMORY", "value": str(shape["memory_gib"] * 1024)},
                            ],
                        }
                    ),
                    "--timeout",
                    json.dumps({"attemptDurationSeconds": duration}),
                    "--retry-strategy",
                    '{"attempts":1}',
                    "--tags",
                    json.dumps(labels),
                ]
            )
        elif cloud == "azure":
            release = resolve_digest(env, resolve_tag(tag, allow_dirty=True))
            values = deployment_env(env) | overrides
            sh(
                [
                    "az",
                    "container",
                    "create",
                    "--resource-group",
                    env["RP_RESOURCE_GROUP"],
                    "--name",
                    f"rp-{module.replace('_', '-')}-{date.replace('-', '')}",
                    "--image",
                    release.reference(env["IMAGE"]),
                    "--restart-policy",
                    "Never",
                    "--cpu",
                    str(shape["cpu"]),
                    "--memory",
                    str(shape["memory_gib"]),
                    "--subnet",
                    env["RP_AZURE_ACI_SUBNET_ID"],
                    "--assign-identity",
                    env["RP_AZURE_JOB_IDENTITY_ID"],
                    "--acr-identity",
                    env["RP_AZURE_JOB_IDENTITY_ID"],
                    "--environment-variables",
                    *[f"{k}={v}" for k, v in values.items()],
                    "--tags",
                    *[f"{k}={v}" for k, v in labels.items()],
                    "--command-line",
                    shlex.join(args),
                ]
            )
        else:
            raise ValueError(f"cannot run remotely on cloud={cloud!r}")
        return

    resolved = resolve_tag(tag, allow_dirty=True)
    eprint(f"running jobs.{module} for {date} locally on {resolved} ({name})")
    identifier = "jarvis-local-" + uuid.uuid4().hex
    with local_runtime(env) as (runtime, mounts):
        try:
            sh(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--name",
                    identifier,
                    "--cpus",
                    str(shape["cpu"]),
                    "--memory",
                    f"{shape['memory_gib']}g",
                    "--memory-swap",
                    f"{shape['memory_gib']}g",
                    "--stop-timeout",
                    "30",
                    "--user",
                    container_user(),
                    *mounts,
                    "--env-file",
                    str(runtime),
                    "--env",
                    f"RP_RESOURCE_CLASS={name}",
                    *[part for k, v in labels.items() for part in ("--label", f"{k}={v}")],
                    f"{env['IMAGE']}:{resolved}",
                    *args,
                ]
            )
        except KeyboardInterrupt:
            # Only the foreground container owned by this invocation is stopped.
            # Detached research and remote submissions retain their durable IDs.
            subprocess.run(
                ["docker", "stop", "--time", "30", identifier],
                capture_output=True,
                timeout=40,
                check=False,
            )
            raise typer.Exit(130) from None
