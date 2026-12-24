"""Per-provider batch dispatch.

One function per cloud, all with the same signature. ``dags/_common.dispatch``
picks one; no DAG ever imports from here directly.

Honest note on maturity: the GCP and AWS operators below are long-standing and
stable. Azure selects the reviewed Container Apps Jobs client explicitly; legacy
ACI remains the default until private environment qualification is accepted.
Read ``docs/azure-container-apps-jobs.md`` before enabling the new service.
"""

from __future__ import annotations

import os
from datetime import timedelta

from airflow.models import BaseOperator

from jobs.common.cloud import Cloud
from jobs.common.resources import cloud_job_name, cost_labels, resource_class

SECRET_VALUE_KEYS = frozenset(
    {
        "AIRFLOW_DB_PASSWORD",
        "AIRFLOW_FERNET_KEY",
        "RP_FEED_CREDENTIAL",
        "RP_VENDOR_CREDENTIAL",
    }
)


def _env_pairs(env: dict[str, str] | None) -> list[dict[str, str]]:
    prohibited = SECRET_VALUE_KEYS.intersection(env or {})
    if prohibited:
        names = ", ".join(sorted(prohibited))
        raise ValueError(f"DAG task overrides cannot contain secret values: {names}")
    return [{"name": k, "value": v} for k, v in (env or {}).items()]


# --- GCP: Cloud Run Jobs -----------------------------------------------------


def dispatch_gcp(
    task_id: str,
    args: list[str],
    env: dict[str, str] | None,
    class_name: str,
) -> BaseOperator:
    from airflow.providers.google.cloud.operators.cloud_run import (
        CloudRunExecuteJobOperator,
    )

    shape = resource_class(class_name)
    return CloudRunExecuteJobOperator(
        task_id=task_id,
        project_id=os.environ["RP_PROJECT_ID"],
        region=os.environ["RP_REGION"],
        job_name=cloud_job_name(os.environ.get("RP_BATCH_JOB_NAME", "research-job"), class_name),
        overrides={
            "container_overrides": [{"args": args, "env": _env_pairs(env)}],
            "task_count": 1,
            "timeout": f"{shape['timeout_seconds'] + 30}s",
        },
        # Synchronous: holds a slot until the execution finishes and fails if
        # the job fails. Neither mode checks whether output was produced --
        # that is what the verify task is for.
        deferrable=False,
        execution_timeout=timedelta(seconds=shape["timeout_seconds"] + 600),
    )


# --- AWS: Batch --------------------------------------------------------------


def _memory_mib(memory: str) -> int:
    """'4Gi' -> 4096. AWS Batch wants integer MiB, not a k8s quantity string."""
    value = memory.strip()
    if value.endswith("Gi"):
        return int(float(value[:-2]) * 1024)
    if value.endswith("Mi"):
        return int(float(value[:-2]))
    if value.endswith("G"):
        return int(float(value[:-1]) * 1024)
    return int(float(value))


def dispatch_aws(
    task_id: str,
    args: list[str],
    env: dict[str, str] | None,
    class_name: str,
) -> BaseOperator:
    from airflow.providers.amazon.aws.operators.batch import BatchOperator

    from ctl.aws_batch import exact_definition

    shape = resource_class(class_name)
    return BatchOperator(
        task_id=task_id,
        job_name=f"{os.environ.get('RP_BATCH_JOB_NAME', 'research-job')}-{task_id}",
        job_definition=exact_definition(
            os.environ.get("RP_BATCH_JOB_DEFINITION", ""),
            region=os.environ.get("RP_REGION") or None,
        ),
        job_queue=os.environ["RP_BATCH_JOB_QUEUE"],
        region_name=os.environ.get("RP_REGION") or None,
        container_overrides={
            "command": args,
            "environment": _env_pairs(env),
            # Fargate sizing: vCPU as a string, memory as integer MiB.
            "resourceRequirements": [
                {"type": "VCPU", "value": str(shape["cpu"])},
                {"type": "MEMORY", "value": str(shape["memory_gib"] * 1024)},
            ],
        },
        # Airflow owns retries; two retry layers is one too many.
        retry_strategy={"attempts": 1},
        wait_for_completion=True,
        deferrable=False,
        # AWS Batch calls this attemptDurationSeconds.
        parameters={},
        waiters=None,
        max_retries=4200,
        submit_job_timeout=shape["timeout_seconds"] + 30,
        execution_timeout=timedelta(seconds=shape["timeout_seconds"] + 600),
        tags=cost_labels(class_name),
        status_retries=10,
    )


# --- Azure: Container Instances ----------------------------------------------


def dispatch_azure(
    task_id: str,
    args: list[str],
    env: dict[str, str] | None,
    class_name: str,
) -> BaseOperator:
    from ctl.azure_jobs import batch_parameters, service

    if service(dict(os.environ)) == "container-apps-jobs":
        from dags.azure_jobs_operator import AzureJobsOperator

        _env_pairs(env)
        return AzureJobsOperator(
            task_id=task_id,
            args=args,
            overrides=batch_parameters(env or {}, dict(os.environ), class_name),
            class_name=class_name,
            execution_timeout=timedelta(
                seconds=resource_class(class_name)["timeout_seconds"] + 600
            ),
        )
    from airflow.providers.microsoft.azure.operators.container_instances import (
        AzureContainerInstancesOperator,
    )

    _env_pairs(env)  # Apply the same secret-value restriction on every provider.
    digest = os.environ.get("RP_IMAGE_DIGEST", "")
    digest_suffix = f"@{digest}" if digest else ""
    image = f"{os.environ['RP_IMAGE']}:{os.environ['RP_IMAGE_TAG']}{digest_suffix}"
    shape = resource_class(class_name)
    memory_gb = shape["memory_gib"]

    base_env = {
        "RP_ENV": os.environ.get("RP_ENV", "prod"),
        "RP_STORAGE_URI": os.environ["RP_STORAGE_URI"],
        "RP_SCRATCH_URI": os.environ["RP_SCRATCH_URI"],
        "RP_CLOUD": "azure",
        "RP_REGION": os.environ["RP_REGION"],
        "RP_RESOURCE_GROUP": os.environ["RP_RESOURCE_GROUP"],
        "RP_VENDOR_CREDENTIAL_SECRET_ID": os.environ.get("RP_VENDOR_CREDENTIAL_SECRET_ID", ""),
        "RP_AZURE_KEY_VAULT_URI": os.environ.get("RP_AZURE_KEY_VAULT_URI", ""),
        "RP_AZURE_MANAGED_IDENTITY_CLIENT_ID": os.environ.get(
            "RP_AZURE_MANAGED_IDENTITY_CLIENT_ID", ""
        ),
    }
    base_env.update(env or {})
    identity_id = os.environ["RP_AZURE_JOB_IDENTITY_ID"]

    return AzureContainerInstancesOperator(
        task_id=task_id,
        ci_conn_id="azure_container_instances_default",
        registry_conn_id="azure_registry_default",
        resource_group=os.environ["RP_RESOURCE_GROUP"],
        # ACI names must be unique per run, lowercase, and DNS-safe.
        name=f"rp-{task_id}-{{{{ ti.try_number }}}}-{{{{ ts_nodash | lower }}}}",
        image=image,
        region=os.environ["RP_REGION"],
        environment_variables=base_env,
        command=args,
        cpu=float(shape["cpu"]),
        memory_in_gb=memory_gb,
        fail_if_exists=True,
        remove_on_error=True,
        tags=cost_labels(class_name),
        execution_timeout=timedelta(seconds=shape["timeout_seconds"] + 600),
        subnet_ids=[{"id": os.environ["RP_AZURE_ACI_SUBNET_ID"]}],
        identity={
            "type": "UserAssigned",
            "user_assigned_identities": {identity_id: {}},
        },
        # ACI has no native timeout; the operator polls until the container
        # terminates. Guard long jobs with execution_timeout on the task.
    )


DISPATCHERS = {
    Cloud.GCP: dispatch_gcp,
    Cloud.AWS: dispatch_aws,
    Cloud.AZURE: dispatch_azure,
}
