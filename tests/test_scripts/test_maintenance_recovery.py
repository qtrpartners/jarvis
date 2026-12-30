"""Only the frozen failed producer can receive a distinct verification record."""

import copy
import hashlib
import io
import json
import stat
import zipfile
from pathlib import Path

import pytest

from scripts import maintenance_publication as policy
from scripts import maintenance_recovery as module


def origin():
    run = {
        "id": module.PRODUCER,
        "head_sha": module.PRODUCER_COMMIT,
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": policy.WORKFLOW,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "failure",
        "repository": {"id": policy.REPOSITORY_ID},
        "head_repository": {"id": policy.REPOSITORY_ID},
        "actor": {"login": policy.OWNER},
    }
    artifact = {
        "id": module.ARTIFACT,
        "name": module.ARTIFACT_NAME,
        "digest": "sha256:" + module.ARCHIVE_SHA256,
        "expired": False,
        "size_in_bytes": 100,
        "workflow_run": {
            "id": module.PRODUCER,
            "head_sha": module.PRODUCER_COMMIT,
            "repository_id": policy.REPOSITORY_ID,
            "head_repository_id": policy.REPOSITORY_ID,
        },
    }
    jobs = [
        {
            "conclusion": "failure",
            "steps": [
                *({"name": name, "conclusion": "success"} for name in module.PASSED_STEPS),
                {"name": module.FAILED_STEP, "conclusion": "failure"},
            ],
        }
    ]
    approvals = [
        {
            "state": "approved",
            "user": {"login": policy.OWNER},
            "environments": [{"name": "staging"}],
        }
    ]
    return run, artifact, jobs, approvals


def test_exact_original_history_is_eligible_for_verification_only():
    module.validate_origin(*origin())


@pytest.mark.parametrize(
    "change",
    [
        "run",
        "commit",
        "fork",
        "retry",
        "successful_producer",
        "artifact",
        "archive",
        "expired",
        "foreign_artifact",
        "failed_scan",
        "other_failure",
        "no_approval",
    ],
)
def test_other_origins_never_gain_recovery_authority(change):
    run, artifact, jobs, approvals = origin()
    if change == "run":
        run["id"] += 1
    elif change == "commit":
        run["head_sha"] = "a" * 40
    elif change == "fork":
        run["head_repository"]["id"] = 1
    elif change == "retry":
        run["run_attempt"] = 2
    elif change == "successful_producer":
        run["conclusion"] = "success"
    elif change == "artifact":
        artifact["id"] += 1
    elif change == "archive":
        artifact["digest"] = "sha256:" + "0" * 64
    elif change == "expired":
        artifact["expired"] = True
    elif change == "foreign_artifact":
        artifact["workflow_run"]["repository_id"] = 1
    elif change == "failed_scan":
        next(
            s
            for s in jobs[0]["steps"]
            if s["name"] == "Enforce existing HIGH and CRITICAL vulnerability gates"
        )["conclusion"] = "failure"
    elif change == "other_failure":
        jobs[0]["steps"].append({"name": "unreviewed", "conclusion": "failure"})
    else:
        approvals.clear()
    with pytest.raises(ValueError):
        module.validate_origin(run, artifact, jobs, approvals)


def caller():
    context = {
        "repository": policy.REPOSITORY,
        "ref": "refs/heads/main",
        "event": "workflow_dispatch",
        "workflow_ref": f"{policy.REPOSITORY}/{module.WORKFLOW}@refs/heads/main",
        "commit": "a" * 40,
        "run_id": "123",
        "attempt": "1",
    }
    runs = [
        {
            "path": path,
            "head_sha": context["commit"],
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
        }
        for path in module.CI_PATHS
    ]
    environment = {
        "name": "staging",
        "can_admins_bypass": False,
        "protection_rules": [
            {"type": "required_reviewers", "reviewers": [{"reviewer": {"login": policy.OWNER}}]}
        ],
    }
    return context, context["commit"], runs, environment


def test_current_protected_dispatcher_accepts_its_successful_ci():
    module.validate_caller(*caller())


@pytest.mark.parametrize("change", ["missing", "extra", "pending", "zero_job_failure"])
def test_complete_ci_rejects_partial_or_rejected_workflows(change):
    context, _, runs, _ = caller()
    if change == "missing":
        runs.pop()
    elif change == "extra":
        runs.append(runs[0].copy())
    elif change == "pending":
        runs[0]["status"] = "in_progress"
    else:
        runs.append({"path": ".github/workflows/rejected.yml", "conclusion": "failure"})
    with pytest.raises(ValueError):
        module.validate_push_ci(runs, context["commit"])


@pytest.mark.parametrize(
    "change", ["branch", "event", "workflow", "main", "ci", "reviewer", "bypass"]
)
def test_recovery_dispatcher_has_no_authority_without_each_gate(change):
    args = list(caller())
    if change == "branch":
        args[0]["ref"] = "refs/heads/work"
    elif change == "event":
        args[0]["event"] = "pull_request"
    elif change == "workflow":
        args[0]["workflow_ref"] = "unapproved"
    elif change == "main":
        args[1] = "b" * 40
    elif change == "ci":
        args[2][0]["conclusion"] = "failure"
    elif change == "reviewer":
        args[3]["protection_rules"] = []
    else:
        args[3]["can_admins_bypass"] = True
    with pytest.raises(ValueError):
        module.validate_caller(*args)


def test_invocation_metadata_must_be_the_actual_approved_recovery_run():
    context = caller()[0]
    run, _, _, approvals = origin()
    run.update(
        id=123,
        head_sha=context["commit"],
        path=module.WORKFLOW,
        status="in_progress",
        conclusion=None,
    )
    module.validate_invocation(context, run, approvals)
    for field, value in (
        ("id", 124),
        ("path", policy.WORKFLOW),
        ("run_attempt", 2),
        ("head_sha", "b" * 40),
    ):
        changed = copy.deepcopy(run)
        changed[field] = value
        with pytest.raises(ValueError):
            module.validate_invocation(context, changed, approvals)
    with pytest.raises(ValueError):
        module.validate_invocation(context, run, [])


def archive(monkeypatch, entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    data = buffer.getvalue()
    monkeypatch.setattr(module, "ARCHIVE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(module, "FILES", {"one.json": hashlib.sha256(b"{}").hexdigest()})
    return data


def test_archive_inventory_and_content_are_frozen_before_extraction(tmp_path, monkeypatch):
    data = archive(monkeypatch, [("one.json", b"{}")])
    destination = tmp_path / "input"
    module.unpack(data, destination)
    assert json.loads((destination / "one.json").read_text()) == {}
    with pytest.raises(ValueError):
        module.unpack(data, destination)


@pytest.mark.parametrize(
    "change", ["traversal", "extra", "changed_content", "archive_hash", "symlink"]
)
def test_archive_rejections_leave_no_extracted_files(tmp_path, monkeypatch, change):
    entries = [("one.json", b"{}")]
    if change == "traversal":
        entries = [("../one.json", b"{}")]
    elif change == "extra":
        entries.append(("extra.json", b"{}"))
    elif change == "changed_content":
        entries = [("one.json", b"changed")]
    elif change == "symlink":
        name = zipfile.ZipInfo("one.json")
        name.external_attr = (stat.S_IFLNK | 0o777) << 16
        entries = [(name, b"{}")]
    data = archive(monkeypatch, entries)
    if change == "archive_hash":
        monkeypatch.setattr(module, "ARCHIVE_SHA256", "0" * 64)
    destination = tmp_path / "input"
    with pytest.raises(ValueError):
        module.unpack(data, destination)
    assert not destination.exists()


def test_recovery_workflow_has_no_cloud_or_repository_write_authority():
    import yaml

    document = yaml.safe_load(Path(".github/workflows/maintenance-recovery.yml").read_text())
    assert set(document.get("on", document.get(True))) == {"workflow_dispatch"}
    job = document["jobs"]["verify"]
    assert job["environment"] == "staging" and job["timeout-minutes"] == 10
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert set(job["permissions"]) == {"contents", "actions", "deployments"}
    assert all(value == "read" for value in job["permissions"].values())
    assert all(value == "read" for value in document["permissions"].values())
    assert not any(
        step.get("uses", "").startswith(("google-github-actions/", "docker/"))
        for step in job["steps"]
    )


def test_recovery_contract_does_not_enter_normal_promotion(tmp_path):
    from scripts.gcp_staging_integration import IntegrationError, resolve_release

    (tmp_path / "release.json").write_text(
        json.dumps(
            {
                "schema_version": 3,
                "kind": "production-pyarrow-maintenance-verification-recovery",
                "result": "pass",
                "image": {"name": policy.IMAGE, "digest": module.DIGEST},
                "producer": {"conclusion": "failure"},
                "deployed": False,
            }
        )
    )
    with pytest.raises(IntegrationError, match="schema v1"):
        resolve_release(tmp_path, policy.REPOSITORY)
