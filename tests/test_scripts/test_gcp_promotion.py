from copy import deepcopy

import pytest

from scripts.gcp_promotion import (
    LIVE_PATH,
    LIVE_REPO_ID,
    REVIEWER,
    SOURCE_IMAGE,
    TARGET_IMAGE,
    PromotionError,
    reviewed_pull_request,
    validate_integration,
    validate_manifest,
    validate_recovery,
)


def manifest():
    return {
        "schema_version": 1,
        "environment": "prod",
        "project": "qtr-jarvis-prod",
        "group": "production-validation",
        "source_commit": "a" * 40,
        "image": {
            "source": SOURCE_IMAGE,
            "destination": TARGET_IMAGE,
            "digest": "sha256:" + "b" * 64,
            "tag": "a" * 40 + "-1",
        },
        "publication_run_id": 1,
        "integration_run_id": 2,
        "recovery_run_id": 3,
        "reason": "Initial approved validation",
        "requested_by": REVIEWER,
        "created_at": "2026-12-20T00:00:00Z",
        "operation": "promote",
        "expected_current_digest": None,
    }


def run(workflow, run_id):
    return {
        "status": "completed",
        "conclusion": "success",
        "path": f".github/workflows/{workflow}.yml",
        "head_branch": "main",
        "head_repository": {"full_name": "qtrpartners/jarvis", "id": 1345495849},
        "id": run_id,
        "run_attempt": 2,
    }


def test_manifest_rejects_cross_environment_and_mutable_subjects():
    good = manifest()
    validate_manifest(good)
    mutations = [("project", "qtr-jarvis-stage"), ("group", "default"), ("operation", "shell")]
    for key, value in mutations:
        bad = deepcopy(good)
        bad[key] = value
        with pytest.raises(PromotionError):
            validate_manifest(bad)
    for key, value in [
        ("digest", "latest"),
        ("source", TARGET_IMAGE),
        ("destination", SOURCE_IMAGE),
        ("tag", "latest"),
    ]:
        bad = deepcopy(good)
        bad["image"][key] = value
        with pytest.raises(PromotionError):
            validate_manifest(bad)
    bad = deepcopy(good)
    bad["extra_command"] = "unreviewed"
    with pytest.raises(PromotionError):
        validate_manifest(bad)


def test_rollback_requires_a_distinct_expected_current_digest():
    m = manifest()
    m["operation"] = "rollback"
    with pytest.raises(PromotionError, match="distinct"):
        validate_manifest(m)
    m["expected_current_digest"] = m["image"]["digest"]
    with pytest.raises(PromotionError, match="distinct"):
        validate_manifest(m)
    m["expected_current_digest"] = "sha256:" + "c" * 64
    validate_manifest(m)


def test_only_the_final_reviewed_private_manifest_commit_can_deploy():
    head = "d" * 40
    pull = {
        "merged": True,
        "base": {"ref": "main", "repo": {"id": LIVE_REPO_ID}},
        "head": {"sha": head, "repo": {"id": LIVE_REPO_ID}},
    }
    files = [{"filename": LIVE_PATH, "status": "modified"}]
    approval = {"id": 1, "user": {"login": REVIEWER}, "state": "APPROVED", "commit_id": head}
    assert reviewed_pull_request(pull, [approval], files) == head
    for change in (
        {**approval, "commit_id": "e" * 40},
        {**approval, "user": {"login": "release-app[bot]"}},
        {**approval, "state": "DISMISSED"},
    ):
        with pytest.raises(PromotionError, match="exact final"):
            reviewed_pull_request(pull, [change], files)
    revoked = {**approval, "id": 2, "state": "CHANGES_REQUESTED"}
    with pytest.raises(PromotionError):
        reviewed_pull_request(pull, [approval, revoked], files)
    with pytest.raises(PromotionError):
        reviewed_pull_request({**pull, "merged": False}, [approval], files)
    with pytest.raises(PromotionError):
        reviewed_pull_request(
            pull, [approval], files + [{"filename": ".github/workflows/untrusted.yml"}]
        )
    cross = deepcopy(pull)
    cross["head"]["repo"]["id"] = 999
    with pytest.raises(PromotionError):
        reviewed_pull_request(cross, [approval], files)


def test_integration_must_bind_attempt_source_digest_and_success_failure_cleanup():
    m = manifest()
    r = run("staging-integration", 2)
    evidence = {
        "schema_version": 1,
        "result": "pass",
        "run_id": "2-2",
        "project": "qtr-jarvis-stage",
        "source_commit": m["source_commit"],
        "release_run_id": "1",
        "image_reference": SOURCE_IMAGE + "@" + m["image"]["digest"],
        "success": {
            "dag_state": "success",
            "completion_marker": {"rows": 1},
            "airflow_remote_logs": ["remote"],
        },
        "controlled_failure": {
            "dag_state": "failed",
            "partition_absent": True,
            "airflow_remote_logs": ["remote"],
        },
        "cleanup": {"status": "pass"},
    }
    validate_integration(r, evidence, m)
    for key, value in [
        ("run_id", "2-1"),
        ("release_run_id", "99"),
        ("image_reference", SOURCE_IMAGE + "@sha256:" + "0" * 64),
        ("cleanup", {"status": "failed"}),
    ]:
        bad = deepcopy(evidence)
        bad[key] = value
        with pytest.raises(PromotionError):
            validate_integration(r, bad, m)
    bad = deepcopy(evidence)
    bad["controlled_failure"]["partition_absent"] = False
    with pytest.raises(PromotionError):
        validate_integration(r, bad, m)
    foreign = deepcopy(r)
    foreign["head_repository"]["id"] = 999
    with pytest.raises(PromotionError):
        validate_integration(foreign, evidence, m)


def test_recovery_cannot_pass_with_a_skipped_exercise_or_failed_cleanup():
    r = run("recovery-drill", 3)
    evidence = {
        "status": "passed",
        "environment": "stage",
        "project": "qtr-jarvis-stage",
        "ticket": "quarterly-3",
        "exercises": {
            key: {"status": "passed"}
            for key in (
                "preflight",
                "cloud_sql",
                "object_version",
                "terraform_state",
                "notebook_volume",
            )
        },
        "cleanup": {
            key: {"status": "passed"}
            for key in ("cloud_sql", "object_version", "terraform_state", "notebook_volume")
        },
    }
    validate_recovery(r, evidence)
    for group, key in [
        ("exercises", "cloud_sql"),
        ("exercises", "notebook_volume"),
        ("cleanup", "object_version"),
    ]:
        bad = deepcopy(evidence)
        bad[group][key]["status"] = "skipped"
        with pytest.raises(PromotionError):
            validate_recovery(r, bad)
