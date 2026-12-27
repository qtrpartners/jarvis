import json
from types import SimpleNamespace

import pendulum
from airflow.providers.openlineage.utils.utils import get_task_instance_run_id

from dags.lineage_context import inject_parent
from jobs.common.lineage import publication_event
from tests.test_lineage.test_delivery import policy  # noqa: F401


def test_harness_parent_matches_maintained_provider_task_attempt(policy):  # noqa: F811
    task = SimpleNamespace(overrides={"container_overrides": [{}]})
    ti = SimpleNamespace(dag_id="owned", task_id="task", try_number=2, map_index=-1)
    logical_date = pendulum.datetime(2026, 12, 20, tz="UTC")
    inject_parent({"task": task, "ti": ti, "logical_date": logical_date})
    parent = json.loads(task.overrides["container_overrides"][0]["env"][0]["value"])
    assert parent["run"]["runId"] == get_task_instance_run_id(ti, logical_date=logical_date)
    assert parent["job"] == {"namespace": "jarvis://dev/airflow", "name": "owned.task"}


def test_verified_research_manifest_preserves_nested_input_reads(policy):  # noqa: F811
    metadata = {
        "job": "research",
        "run_id": "owned",
        "completed_at": "2026-12-20T12:00:00Z",
        "inputs": [],
        "artifacts": [],
    }
    manifest = {
        "inputs": [
            {
                "dataset": "prices",
                "mapping_hash": "a" * 64,
                "snapshot_id": "owned-version",
                "checksum": "b" * 64,
                "contract_hash": "c" * 64,
                "source_revision": "fixture-v1",
                "published_at": "2026-12-20T00:00:00Z",
                "documentation": {"description": "Owned synthetic fixture", "owner": "research"},
            }
        ]
    }
    raw = publication_event(metadata, "/tmp/owned-output", manifest)
    assert raw["inputs"][0]["facets"]["jarvis_provenance"]["snapshot_id"] == "owned-version"
    assert raw["run"]["facets"]["jarvis_provenance"]["run_manifest_uri"].endswith(
        "/run-manifest.json"
    )
