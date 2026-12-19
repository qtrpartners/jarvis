"""One-time staging bootstrap using the existing live-root resource addresses.

The saved plan is checked before both apply and presentation. Target selection
alone is insufficient: Terraform may include transitive workload dependencies.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

PLATFORM_RESOURCES = (
    "google_project_service.required",
    "google_service_account.roles",
    "google_project_iam_member.deployer",
    "google_service_account_iam_member.deployer_act_as",
    "google_service_account_iam_member.deployer_impersonators",
    "google_project_iam_member.deployer_iap_ssh",
    "google_project_iam_member.vm_observability",
    "google_project_iam_custom_role.instance_power_operator",
    "google_project_iam_member.operator_instance_power",
    "google_project_iam_member.operator_os_login",
    "google_project_iam_member.operator_iap_ssh",
    "google_service_account_iam_member.operator_act_as",
    "google_iam_workload_identity_pool.github",
    "google_iam_workload_identity_pool_provider.github",
    "google_service_account_iam_member.ci_workload_identity",
    "google_service_account_iam_member.recovery_workload_identity",
    "google_service_account_iam_member.integration_workload_identity",
    "google_project_iam_custom_role.staging_integration",
    "google_project_iam_member.integration_cloud_run",
    "google_service_account_iam_member.integration_act_as_job",
    "google_project_iam_member.recovery",
    "google_service_account_iam_member.recovery_act_as_control",
    "google_artifact_registry_repository.images",
    "google_artifact_registry_repository_iam_member.ci_writer",
    "google_artifact_registry_repository_iam_member.runtime_readers",
    "google_artifact_registry_repository_iam_member.integration_reader",
    "google_project_iam_member.control_sql_client",
    "google_storage_bucket.data",
    "google_storage_bucket.airflow_logs",
    "google_storage_bucket.scratch",
    "google_storage_bucket.backup",
    "google_storage_bucket_iam_member.control_logs",
    "google_storage_bucket_iam_member.integration_data",
    "google_project_iam_custom_role.staging_integration_logs",
    "google_storage_bucket_iam_member.integration_logs",
    "google_storage_bucket_iam_member.job_data",
    "google_storage_bucket_iam_member.feed_write",
    "google_storage_bucket_iam_member.notebook_read",
    "google_storage_bucket_iam_member.job_scratch",
    "google_storage_bucket_iam_member.notebook_scratch",
    "google_storage_bucket_iam_member.recovery_data_canary",
    "google_storage_bucket_iam_member.recovery_evidence",
)
TARGETS = tuple(f"module.platform.{resource}" for resource in PLATFORM_RESOURCES) + (
    "module.network.google_project_service.required",
)


def validate_plan(plan: dict[str, Any], project: str) -> list[str]:
    """Reject unexpected resources, destruction, or a different cloud project."""
    if not project.endswith("-stage"):
        raise ValueError("foundation bootstrap is restricted to staging")
    if plan.get("errored"):
        raise ValueError("Terraform reported a plan error")
    if plan.get("variables", {}).get("project_id", {}).get("value") != project:
        raise ValueError("saved plan does not match the requested staging project")
    changes = []
    for resource in plan.get("resource_changes", []):
        if resource.get("mode") == "data":
            continue
        actions = resource["change"]["actions"]
        if actions == ["no-op"]:
            continue
        address = resource["address"]
        base = address.split("[", 1)[0]
        if base not in TARGETS or actions not in (["create"], ["update"]):
            raise ValueError(
                f"foundation plan contains an unauthorized change: {address} {actions}"
            )
        after = resource["change"].get("after") or {}
        if after.get("project") not in (None, project):
            raise ValueError(f"foundation resource targets another project: {address}")
        changes.append(address)
    return changes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "apply"))
    parser.add_argument("stack", type=Path)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    if not args.project.endswith("-stage"):
        parser.error("foundation bootstrap is restricted to staging")
    stack = args.stack.resolve()
    saved = stack / "foundation.tfplan"
    command = ["terraform", f"-chdir={stack}"]
    if args.action == "plan":
        subprocess.run(
            [
                *command,
                "plan",
                "-input=false",
                "-lock-timeout=5m",
                *(f"-target={target}" for target in TARGETS),
                f"-out={saved}",
            ],
            check=True,
        )
    plan = json.loads(subprocess.check_output([*command, "show", "-json", str(saved)]))
    changes = validate_plan(plan, args.project)
    print(f"Validated {len(changes)} identity, federation, storage, registry and API changes.")
    if args.action == "apply":
        subprocess.run(
            [*command, "apply", "-input=false", "-lock-timeout=5m", str(saved)], check=True
        )


if __name__ == "__main__":
    main()
