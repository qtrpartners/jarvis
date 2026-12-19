"""Safety boundaries for a partial apply in the live staging state."""

import pytest

from scripts.gcp_foundation import DATABASE_TARGETS, validate_plan


def plan(address: str, actions: list[str], project: str = "jarvis-stage") -> dict:
    return {
        "variables": {"project_id": {"value": "jarvis-stage"}},
        "resource_changes": [
            {
                "address": address,
                "mode": "managed",
                "change": {
                    "actions": actions,
                    "after": {"project": project},
                },
            },
        ],
    }


def test_transitive_compute_dependency_is_rejected() -> None:
    candidate = plan("module.platform.google_compute_instance.notebook", ["create"])
    with pytest.raises(ValueError, match="unauthorized"):
        validate_plan(candidate, "jarvis-stage")


def test_replacement_and_destroy_of_existing_storage_are_rejected() -> None:
    for actions in (["delete"], ["delete", "create"], ["create", "delete"]):
        candidate = plan("module.platform.google_storage_bucket.data", actions)
        with pytest.raises(ValueError, match="unauthorized"):
            validate_plan(candidate, "jarvis-stage")


def test_cross_project_resource_and_saved_plan_are_rejected() -> None:
    candidate = plan("module.platform.google_storage_bucket.data", ["create"], "jarvis-prod")
    with pytest.raises(ValueError, match="another project"):
        validate_plan(candidate, "jarvis-stage")
    with pytest.raises(ValueError, match="does not match"):
        validate_plan(candidate, "other-stage")
    with pytest.raises(ValueError, match="restricted"):
        validate_plan(candidate, "jarvis-prod")


def test_existing_workload_noop_and_new_identity_can_coexist() -> None:
    candidate = plan('module.platform.google_service_account.roles["job"]', ["create"])
    candidate["resource_changes"].extend(
        plan("module.platform.google_compute_instance.notebook", ["no-op"])["resource_changes"]
    )
    assert validate_plan(candidate, "jarvis-stage") == [
        'module.platform.google_service_account.roles["job"]'
    ]


def test_database_phase_allows_sql_but_rejects_vm_and_job_creation() -> None:
    candidate = plan("module.platform.google_sql_database_instance.airflow", ["create"])
    assert validate_plan(candidate, "jarvis-stage", DATABASE_TARGETS)
    for address in (
        "module.platform.google_compute_instance.control",
        "module.platform.google_cloud_run_v2_job.research",
    ):
        with pytest.raises(ValueError, match="unauthorized"):
            validate_plan(plan(address, ["create"]), "jarvis-stage", DATABASE_TARGETS)
