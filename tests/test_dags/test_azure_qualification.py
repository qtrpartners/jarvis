"""The acceptance matrix cannot schedule itself or silently use another provider."""

import importlib.util
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "cloud,environment,service,enabled",
    [
        ("azure", "stage", "container-apps-jobs", True),
        ("azure", "prod", "container-apps-jobs", False),
        ("azure", "stage", "aci", False),
        ("gcp", "stage", "container-apps-jobs", False),
    ],
)
def test_native_azure_matrix_is_manual_stage_only(
    monkeypatch, cloud, environment, service, enabled
):
    monkeypatch.setenv("RP_CLOUD", cloud)
    monkeypatch.setenv("RP_ENV", environment)
    monkeypatch.setenv("RP_AZURE_BATCH_SERVICE", service)
    path = Path(__file__).resolve().parents[2] / "dags/azure_release_qualification.py"
    spec = importlib.util.spec_from_file_location("azure_qualification_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "dag") == enabled
    if enabled:
        dag = module.dag
        assert dag.schedule is None
        assert dag.is_paused_upon_creation and dag.max_active_runs == dag.max_active_tasks == 1
        assert len(dag.tasks) == 6
        assert {task.class_name for task in dag.tasks} == {"small", "medium", "large-memory"}
        assert dag.get_task("known_failure_retry").retries == 1
        assert dag.get_task("started_timeout").execution_timeout.total_seconds() == 120
