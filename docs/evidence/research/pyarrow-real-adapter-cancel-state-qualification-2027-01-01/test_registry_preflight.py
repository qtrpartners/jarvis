"""Refuse missing images/identity drift before any resource dispatch."""

import json
from pathlib import Path

import pytest

# isort: split
import lease_policy as policy
import registry_preflight as registry

ROOT = Path(__file__).resolve().parent


@pytest.fixture
def plan():
    return json.loads((ROOT / "plan-private.json").read_text())


def inputs(plan):
    member = "serviceAccount:" + plan["managed_run_agent"]
    image = {
        "image_summary": {
            "fully_qualified_digest": plan["image"],
            "digest": plan["image"].rsplit("@", 1)[1],
        }
    }
    project = {"bindings": [{"role": "roles/run.serviceAgent", "members": [member]}]}
    repo = {"bindings": []}
    if plan["managed_run_agent_reader_preexisting"]:
        repo["bindings"] = [{"role": "roles/artifactregistry.reader", "members": [member]}]
    return image, project, repo, {"permissions": sorted(registry.PERMISSIONS)}


def test_exact_existing_staged_subject_and_capabilities(plan):
    result = registry.check(plan, *inputs(plan))
    assert result["manifest_exists"] and not result["publication_or_promotion_performed"]
    assert not result["runtime_or_pull_identity_qualified"]


@pytest.mark.parametrize("field", ["image", "agent", "preexisting", "permissions"])
def test_prerequisite_drift_prevents_acquisition(plan, field):
    image, project, repo, permissions = inputs(plan)
    if field == "image":
        image = {}
    elif field == "agent":
        project = {}
    elif field == "preexisting":
        repo = (
            {
                "bindings": [
                    {
                        "role": "roles/artifactregistry.reader",
                        "members": ["serviceAccount:" + plan["managed_run_agent"]],
                    }
                ]
            }
            if not plan["managed_run_agent_reader_preexisting"]
            else {}
        )
    else:
        permissions = {}
    with pytest.raises(ValueError):
        registry.check(plan, image, project, repo, permissions)


def test_existing_reader_may_never_be_revoked_by_this_lease(plan):
    plan["managed_run_agent_reader_preexisting"] = True
    with pytest.raises(ValueError):
        policy.allowed_binding(
            plan,
            "repository",
            "roles/artifactregistry.reader",
            "serviceAccount:" + plan["managed_run_agent"],
        )
