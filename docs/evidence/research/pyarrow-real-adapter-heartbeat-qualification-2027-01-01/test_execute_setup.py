"""Exercise the exact frozen setup helper against reordered server readbacks."""

from copy import deepcopy
from datetime import datetime
from importlib import import_module

import pytest

setup = import_module("execute_setup")


@pytest.mark.parametrize("permission_drift", [False, True])
@pytest.mark.parametrize("omit_default_false", [False, True])
def test_exact_setup_reordered_readback_and_drift_stop(
    monkeypatch, permission_drift, omit_default_false
):
    p = setup.m.P
    ids = setup.policy.identities(p)
    policies = {
        resource: {
            "etag": "old",
            "version": 3,
            "bindings": [
                {
                    "role": "roles/artifactregistry.reader"
                    if resource == "repository"
                    else "roles/viewer",
                    "members": ["group:a@example.test", "group:b@example.test"],
                }
            ],
        }
        for resource in ["project", "repository", "bucket", "job"]
    }
    files = {}
    creates = []
    grants = []
    job = deepcopy(
        setup.policy.create_requests(
            p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
        )["create-job"]["data"]
    )
    job.update(
        name=ids["job"],
        uid="11111111-2222-3333-4444-555555555555",
        reconciling=False,
        terminalCondition={"state": "CONDITION_SUCCEEDED"},
        generation="1",
        observedGeneration="1",
    )
    if omit_default_false:
        job.pop("reconciling")

    def create(step, current):
        creates.append(step)
        if step == "create-job":
            return {
                "name": "projects/"
                + setup.policy.PROJECT
                + "/locations/us-central1/operations/test",
                "metadata": job,
            }
        return {"name": step}

    def change(resource, role, member):
        grants.append(resource)
        before = deepcopy(policies[resource])
        stem = "add-" + resource + "-" + setup.policy.sha([role, member])[:16]
        files[stem + "-before-private.json"] = before
        after = setup.policy.policy_change(p, before, resource, role, member, p["cleanup_before"])
        after["etag"] = "new"
        after["bindings"].reverse()
        for binding in after["bindings"]:
            binding["members"].reverse()
        if resource == "repository" and permission_drift:
            after["bindings"][0]["members"].append("allUsers")
        policies[resource] = deepcopy(after)
        return after

    def read(host, path, **kwargs):
        if "/operations/" in path:
            return {"done": True}
        if path.endswith("/executions"):
            return {}
        assert path == "v2/" + ids["job"]
        return deepcopy(job)

    monkeypatch.setattr(setup, "current", lambda: {"originals_unchanged_stopped": True})
    monkeypatch.setattr(setup.m, "create", create)
    monkeypatch.setattr(setup.m, "ledger_add", lambda *args: None)
    monkeypatch.setattr(setup.m, "change_policy", change)
    monkeypatch.setattr(setup.m, "load", lambda name: deepcopy(files[name]))
    monkeypatch.setattr(setup.m, "save", lambda name, value, **kwargs: files.update({name: value}))
    monkeypatch.setattr(setup.m, "read", read)
    monkeypatch.setattr(
        setup.schema_preflight, "collect", lambda: {"accepted": True, "job_absent": True}
    )
    if permission_drift:
        with pytest.raises(ValueError, match="permission content differs"):
            setup.main()
        assert "create-job" not in creates and grants == [
            "bucket",
            "bucket",
            "project",
            "repository",
        ]
        assert "setup-ready-result.json" not in files
    else:
        setup.main()
        assert len(creates) == 9 and creates.count("create-job") == 1
        assert grants == ["bucket", "bucket", "project", "repository", "repository", "job"]
        assert files["setup-ready-result.json"]["same_UID_job_ready"] is True
        assert files["setup-ready-result.json"]["VMs_created"] == 0
