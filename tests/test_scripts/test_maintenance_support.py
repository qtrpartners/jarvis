"""Maintenance keeps normal release rejection, exact review and physical restore gates."""

import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts import gcp_promotion as normal
from scripts import maintenance_legacy_staging as legacy
from scripts import maintenance_promotion as promotion
from scripts import maintenance_runner as runner
from scripts import maintenance_staging as staging
from scripts import maintenance_subject as subject
from tests.test_scripts.test_maintenance_subject import LEASE


def test_legacy_dag_file_is_absolute_without_changing_execution_arguments(tmp_path):
    dag = tmp_path / "dags" / "staging_integration.py"
    dag.parent.mkdir()
    dag.write_text("# frozen DAG fixture\n")
    command = [
        "airflow",
        "dags",
        "test",
        "--use-executor",
        "staging_integration",
        "2026-12-31T01:44:50+00:00",
        "--dagfile-path",
        "dags/staging_integration.py",
        "--conf",
        '{"mode":"success"}',
    ]
    normalized = legacy.absolute_dag_file(command, tmp_path)
    assert normalized[command.index("--dagfile-path") + 1] == str(dag.resolve())
    assert [(a, b) for a, b in zip(command, normalized, strict=True) if a != b] == [
        ("dags/staging_integration.py", str(dag.resolve()))
    ]
    assert command[command.index("--dagfile-path") + 1] == "dags/staging_integration.py"
    assert legacy.absolute_dag_file(["airflow", "db", "migrate"], tmp_path) == [
        "airflow",
        "db",
        "migrate",
    ]


@pytest.mark.parametrize(
    "value",
    [
        [],
        ["--dagfile-path"],
        ["--dagfile-path", "/other.py"],
        ["--dagfile-path", "../other.py"],
        [
            "--dagfile-path",
            "dags/staging_integration.py",
            "--dagfile-path",
            "dags/staging_integration.py",
        ],
    ],
)
def test_legacy_dag_path_normalization_rejects_changed_scope(tmp_path, value):
    with pytest.raises(ValueError):
        legacy.absolute_dag_file(["airflow", "dags", "test", *value], tmp_path)


def test_legacy_dag_path_requires_a_real_file_inside_the_frozen_source(tmp_path):
    command = ["airflow", "dags", "test", "--dagfile-path", "dags/staging_integration.py"]
    with pytest.raises(ValueError):
        legacy.absolute_dag_file(command, tmp_path)
    external = tmp_path.parent / (tmp_path.name + "-outside.py")
    external.write_text("# outside\n")
    (tmp_path / "dags").mkdir()
    (tmp_path / "dags" / "staging_integration.py").symlink_to(external)
    with pytest.raises(ValueError):
        legacy.absolute_dag_file(command, tmp_path)


def manifest():
    return {
        "schema_version": 2,
        "kind": promotion.KIND,
        "environment": "prod",
        "project": "qtr-jarvis-prod",
        "group": "production-validation",
        "source_commit": subject.policy.SOURCE,
        "image": {
            "source": normal.SOURCE_IMAGE,
            "destination": normal.TARGET_IMAGE,
            "digest": subject.recovery.DIGEST,
            "tag": promotion.TAG,
        },
        "maintenance": {
            "verification_run": subject.VERIFICATION_RUN,
            "verification_artifact": subject.VERIFICATION_ARTIFACT,
            "producer_run": subject.recovery.PRODUCER,
        },
        "integration_run_id": 40,
        "recovery_run_id": 41,
        "qualification_commit": "a" * 40,
        "reason": "Reviewed critical PyArrow repair",
        "requested_by": subject.policy.OWNER,
        "created_at": "2026-12-30T20:00:00Z",
        "operation": "promote",
        "expected_current_digest": subject.policy.BASE_IMAGE,
        "execution_lease": LEASE,
    }


def qualification(mode):
    identifier = 41 if mode == "recovery" else 40
    run = {
        "id": identifier,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "success",
        "head_branch": "main",
        "head_sha": "a" * 40,
        "event": "workflow_dispatch",
        "actor": {"login": subject.policy.OWNER},
        "repository": {"id": subject.policy.REPOSITORY_ID},
        "head_repository": {
            "full_name": subject.policy.REPOSITORY,
            "id": subject.policy.REPOSITORY_ID,
        },
        "path": ".github/workflows/maintenance-staging"
        + ("-recovery" if mode == "recovery" else "")
        + ".yml",
    }
    if mode == "integration":
        payload = {
            "schema_version": 1,
            "result": "pass",
            "run_id": "40-1",
            "project": "qtr-jarvis-stage",
            "source_commit": subject.policy.SOURCE,
            "release_run_id": str(subject.VERIFICATION_RUN),
            "image_reference": subject.REFERENCE,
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
    else:
        payload = {
            "status": "passed",
            "environment": "stage",
            "project": "qtr-jarvis-stage",
            "ticket": "maintenance-41",
            "image": subject.REFERENCE,
            "exercises": {
                k: {"status": "passed"}
                for k in [
                    "preflight",
                    "cloud_sql",
                    "object_version",
                    "terraform_state",
                    "notebook_volume",
                ]
            },
            "cleanup": {
                k: {"status": "passed"}
                for k in ["cloud_sql", "object_version", "terraform_state", "notebook_volume"]
            },
        }
        payload["exercises"]["cloud_sql"].update(
            {
                "source_instance": "research-stage-airflow",
                "target_instance": "recovery-temporary-sql",
                "instance_state": "RUNNABLE",
                "rpo_seconds": 300,
                "rto_seconds": 120,
                "validation": {"sql_query": "passed", "airflow_db_check": "passed"},
            }
        )
    wrapper = {
        "schema_version": 1,
        "kind": f"pyarrow-maintenance-staging-{mode}",
        "result": "pass",
        "run_id": f"{identifier}-1",
        "harness_commit": "a" * 40,
        "configuration_commit": subject.policy.SOURCE,
        "source_commit": subject.policy.SOURCE,
        "image_reference": subject.REFERENCE,
        "verification_run": subject.VERIFICATION_RUN,
        "verification_artifact": subject.VERIFICATION_ARTIFACT,
        "runner_runtime": staging.RUNTIME,
        "lease_review": LEASE,
        "evidence": payload,
    }
    if mode == "integration":
        wrapper.update(
            {
                "application_harness_commit": subject.policy.SOURCE,
                "application_harness_sha256": staging.LEGACY_HARNESS_SHA256,
                "resource_contract": "legacy-p43-bounded",
                "execution_limits": legacy.LIMITS,
            }
        )
    return run, wrapper


def test_maintenance_manifest_is_distinct_and_normal_promotion_still_rejects_it():
    value = manifest()
    promotion.validate_manifest(value)
    with pytest.raises(normal.PromotionError):
        normal.validate_manifest(value)


@pytest.mark.parametrize(
    "case",
    [
        "source",
        "image",
        "tag",
        "destination",
        "producer",
        "verifier",
        "baseline",
        "rollback",
        "owner",
        "lease",
        "extra",
        "same_runs",
    ],
)
def test_only_the_frozen_patch_and_reviewed_production_baseline_can_be_proposed(case):
    m = manifest()
    if case == "source":
        m["source_commit"] = "0" * 40
    elif case == "image":
        m["image"]["digest"] = "sha256:" + "0" * 64
    elif case == "tag":
        m["image"]["tag"] = "latest"
    elif case == "destination":
        m["image"]["destination"] = normal.SOURCE_IMAGE
    elif case == "producer":
        m["maintenance"]["producer_run"] = subject.VERIFICATION_RUN
    elif case == "verifier":
        m["maintenance"]["verification_run"] = subject.recovery.PRODUCER
    elif case == "baseline":
        m["expected_current_digest"] = None
    elif case == "rollback":
        m["operation"] = "rollback"
    elif case == "owner":
        m["requested_by"] = "bot"
    elif case == "lease":
        m["execution_lease"] = "https://github.com/qtrpartners/jarvis/blob/main/docs/review.md"
    elif case == "extra":
        m["command"] = "unreviewed"
    else:
        m["recovery_run_id"] = m["integration_run_id"]
    with pytest.raises((ValueError, normal.PromotionError)):
        promotion.validate_manifest(m)


@pytest.mark.parametrize("mode", ["integration", "recovery"])
def test_actual_success_and_failure_or_physical_restore_are_bound_to_runtime_and_harness(mode):
    staging.validate_qualification(mode, *qualification(mode))


@pytest.mark.parametrize(
    "mode,case",
    [
        ("integration", "wrong_source"),
        ("integration", "wrong_image"),
        ("integration", "no_failure"),
        ("integration", "no_cleanup"),
        ("integration", "retry"),
        ("integration", "harness"),
        ("recovery", "wrong_image"),
        ("recovery", "no_cleanup"),
        ("recovery", "no_restore"),
        ("recovery", "original_database"),
        ("recovery", "no_db_check"),
        ("recovery", "wrong_runtime"),
        ("recovery", "missing_rto"),
        ("recovery", "managed_target"),
    ],
)
def test_incomplete_or_unrelated_qualification_never_admits_production(mode, case):
    run, wrapper = qualification(mode)
    payload = wrapper["evidence"]
    if case == "wrong_source":
        payload["source_commit"] = "0" * 40
    elif case == "wrong_image":
        payload["image" if mode == "recovery" else "image_reference"] = "other"
    elif case == "no_failure":
        payload["controlled_failure"]["partition_absent"] = False
    elif case == "no_cleanup":
        payload["cleanup"] = {}
    elif case == "retry":
        run["run_attempt"] = 2
    elif case == "harness":
        wrapper["harness_commit"] = "0" * 40
    elif case == "no_restore":
        payload["exercises"]["cloud_sql"]["status"] = "skipped"
    elif case == "original_database":
        payload["exercises"]["cloud_sql"]["target_instance"] = "research-stage-airflow"
    elif case == "no_db_check":
        payload["exercises"]["cloud_sql"]["validation"] = {}
    elif case == "missing_rto":
        payload["exercises"]["cloud_sql"].pop("rto_seconds")
    elif case == "managed_target":
        payload["exercises"]["cloud_sql"]["target_instance"] = "research-stage-another"
    else:
        wrapper["runner_runtime"] = {"apache-airflow": "3.4.0", "pyarrow": "26.0.1"}
    with pytest.raises((ValueError, normal.PromotionError)):
        staging.validate_qualification(mode, run, wrapper)


def test_failed_upstream_verification_cannot_open_a_private_proposal(tmp_path, monkeypatch):
    calls = []

    def reject(*args):
        raise ValueError("upstream failed")

    monkeypatch.setattr(promotion, "verify_evidence", reject)
    monkeypatch.setattr(normal, "open_proposal", lambda *a, **kw: calls.append(a))
    monkeypatch.setenv("GITHUB_ACTOR", subject.policy.OWNER)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "promotion",
            "proposal",
            "--integration-run-id",
            "40",
            "--recovery-run-id",
            "41",
            "--reason",
            "repair",
            "--qualification-commit",
            "a" * 40,
            "--lease-review",
            LEASE,
            "--evidence-dir",
            str(tmp_path),
        ],
    )
    with pytest.raises(ValueError):
        promotion.main()
    assert calls == [] and not (tmp_path / "release.json").exists()


def test_cleanup_survives_source_ci_or_dependency_failure(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(runner.deploy, "cleanup", lambda path: calls.append(path))
    monkeypatch.setattr(
        runner.staging, "check_source", lambda *a: pytest.fail("cleanup rechecked source")
    )
    monkeypatch.setattr(runner.subject, "guard", lambda *a: pytest.fail("cleanup rechecked CI"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "runner",
            "cleanup",
            "--manifest",
            str(tmp_path / "manifest"),
            "--evidence-dir",
            str(tmp_path),
        ],
    )
    runner.main()
    assert calls == [tmp_path]


def test_scripts_only_entrypoint_imports_configuration_ctl_from_runtime_checkout(tmp_path):
    source = Path(__file__).parents[2]
    harness = tmp_path / "harness"
    shutil.copytree(
        source / "scripts", harness / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    runtime = tmp_path / "runtime"
    (runtime / "ctl").mkdir(parents=True)
    (runtime / "ctl/__init__.py").write_text("")
    marker = runtime / "imported-legacy-ctl"
    (runtime / "ctl/release.py").write_text(
        "from pathlib import Path\nPath('imported-legacy-ctl').write_text('legacy')\n"
        "def parse_release_env(value):return value\n"
    )
    result = subprocess.run(
        [sys.executable, str(harness / "scripts/maintenance_runner.py"), "--help"],
        cwd=runtime,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert marker.read_text() == "legacy"


def test_deployed_runtime_probe_accepts_only_the_frozen_production_subject():
    value = f"{normal.TARGET_IMAGE}:{promotion.TAG}@{subject.recovery.DIGEST}"
    command = runner.runtime_command(value)
    assert "docker" in command and "26.0.1" in command and "3.3.2" in command
    with pytest.raises(ValueError):
        runner.runtime_command(subject.REFERENCE)


def test_workflows_are_manual_pinned_and_gate_credentials_after_evidence():
    root = Path(__file__).parents[2]
    for name in subject.WORKFLOWS:
        path = root / ".github/workflows" / (name + ".yml")
        value = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        assert set(value["on"]) == {"workflow_dispatch"}
        for job in value["jobs"].values():
            for step in job["steps"]:
                if "uses" in step:
                    assert re.fullmatch(r"[^@]+@[a-f0-9]{40}", step["uses"])
                if "run" in step:
                    shell = re.sub(r"\$\{\{.*?\}\}", "fixture-value", step["run"])
                    result = subprocess.run(
                        ["bash", "-n"], input=shell, text=True, capture_output=True
                    )
                    assert result.returncode == 0, f"{name}: {result.stderr}"
            auth = next(
                (
                    i
                    for i, s in enumerate(job["steps"])
                    if "google-github-actions/auth@" in s.get("uses", "")
                ),
                None,
            )
            if auth is not None:
                before = "\n".join(s.get("run", "") for s in job["steps"][:auth])
                assert "maintenance_subject guard" in before
                assert "maintenance_subject guard" in job["steps"][auth - 1].get("run", "")
                assert (
                    "maintenance_subject resolve" in before
                    or "maintenance_promotion verify" in before
                )
                assert "check-source" in before or name == "maintenance-production-promotion"


@pytest.mark.parametrize("drift", [False, True])
def test_shared_private_resolver_keeps_exact_review_and_current_blob_boundary(
    tmp_path, monkeypatch, drift
):
    head = "c" * 40
    prefix = f"repos/{normal.LIVE_REPO}"
    encoded = base64.b64encode(json.dumps(manifest()).encode()).decode()
    responses = {
        prefix + "/pulls/5": {
            "merged": True,
            "html_url": "https://fixture/pull/5",
            "base": {"ref": "main", "repo": {"id": normal.LIVE_REPO_ID}},
            "head": {"sha": head, "repo": {"id": normal.LIVE_REPO_ID}},
        },
        prefix + "/pulls/5/reviews?per_page=100": [
            {"id": 1, "state": "APPROVED", "commit_id": head, "user": {"login": normal.REVIEWER}}
        ],
        prefix + "/pulls/5/files?per_page=2": [
            {"filename": normal.LIVE_PATH, "status": "modified"}
        ],
        prefix + f"/contents/{normal.LIVE_PATH}?ref={head}": {
            "type": "file",
            "size": 1000,
            "sha": "approved",
            "content": encoded,
        },
        prefix + f"/contents/{normal.LIVE_PATH}?ref=main": {
            "sha": "changed" if drift else "approved"
        },
    }

    def read(path, *, private):
        assert private is True
        return responses[path]

    monkeypatch.setattr(normal, "api", read)
    if drift:
        with pytest.raises(normal.PromotionError, match="Live manifest differs"):
            normal.load_reviewed_manifest(5, tmp_path)
        assert not (tmp_path / "review.json").exists()
    else:
        assert normal.load_reviewed_manifest(5, tmp_path) == manifest()
        assert json.loads((tmp_path / "review.json").read_text())["reviewed_commit"] == head


@pytest.mark.parametrize("case", ["valid", "other_harness", "old_qualification"])
def test_qualification_harness_and_fresh_run_bindings_are_required(tmp_path, monkeypatch, case):
    monkeypatch.setattr(subject, "fetch", lambda path: None)

    def qualified(run_id, mode, target):
        run, record = qualification(mode)
        run["created_at"] = "2026-12-30T20:00:00Z"
        if case == "other_harness":
            run["head_sha"] = "b" * 40
        elif case == "old_qualification":
            run["created_at"] = "2026-12-29T20:00:00Z"
        return run, record

    monkeypatch.setattr(promotion, "qualification", qualified)
    monkeypatch.setattr(normal, "api", lambda path: {"updated_at": "2026-12-30T19:06:34Z"})
    if case == "valid":
        promotion.verify_evidence(manifest(), tmp_path)
    else:
        with pytest.raises(normal.PromotionError):
            promotion.verify_evidence(manifest(), tmp_path)


@pytest.mark.parametrize("bad_runtime", [False, True])
def test_maintenance_deployment_success_requires_all_role_runtime_readbacks(
    tmp_path, monkeypatch, bad_runtime
):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest()))
    monkeypatch.setenv("MAINTENANCE_LEASE_REVIEW", LEASE)
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_RUN_ID", "50")
    monkeypatch.setattr(staging, "check_source", lambda root: None)
    monkeypatch.setattr(staging, "check_runtime", lambda: staging.RUNTIME)
    monkeypatch.setattr(subject, "guard", lambda workflow, environment: None)

    def deployed(path, evidence, *, manifest_validator, ssh_entrypoint, batch_validator):
        manifest_validator(json.loads(path.read_text()))
        assert ssh_entrypoint.name == "maintenance_runner.py"
        assert batch_validator is runner.legacy_batch_images
        (evidence / "deployment.json").write_text('{"result":"pass"}')

    monkeypatch.setattr(runner.deploy, "deploy", deployed)
    monkeypatch.setattr(runner, "legacy_batch_images", lambda m, **kw: {"medium": "verified"})
    reference = f"{normal.TARGET_IMAGE}:{promotion.TAG}@{subject.recovery.DIGEST}"

    def read(role, command):
        versions = {**staging.RUNTIME, "arrow_cpp": "26.0.1"}
        if bad_runtime and role == "feed":
            versions["pyarrow"] = "25.0.1"
        return json.dumps({"image_reference": reference, "runtime_versions": [versions]})

    monkeypatch.setattr(runner.deploy, "ssh", read)
    monkeypatch.setattr(
        sys,
        "argv",
        ["runner", "deploy", "--manifest", str(manifest_path), "--evidence-dir", str(tmp_path)],
    )
    path = tmp_path / "maintenance-deployment.json"
    if bad_runtime:
        with pytest.raises(ValueError, match="Deployed runtime versions differ"):
            runner.main()
        assert not path.exists()
    else:
        runner.main()
        assert set(json.loads(path.read_text())["runtime_readback"]) == set(runner.deploy.ROLES)


def test_actual_frozen_staging_client_validates_without_new_jobs_modules(tmp_path):
    source = (
        Path(__file__).parents[1]
        / "fixtures/maintenance-legacy-b36741c/gcp_staging_integration.py.txt"
    )
    target = tmp_path / "legacy.py"
    target.write_bytes(source.read_bytes())
    module = legacy.load_legacy(target)
    from datetime import UTC, datetime

    config = module.IntegrationConfig(
        "qtr-jarvis-stage",
        "us-central1",
        "gs://stage-data",
        "gs://stage-scratch",
        "gs://stage-logs",
        subject.REFERENCE,
        subject.policy.SOURCE,
        str(subject.VERIFICATION_RUN),
        "research-stage-job@qtr-jarvis-stage.iam.gserviceaccount.com",
        "123456789-1",
        datetime.now(UTC),
        tmp_path,
    )
    config.validate()

    class Capture:
        def run(self, command):
            self.command = command

    capture = Capture()
    module.StagingIntegration(config, capture)._create_job()
    command = legacy.bounded_create(capture.command, config.run_id)
    assert command[command.index("--cpu") + 1] == "1"
    assert command[command.index("--memory") + 1] == "1Gi"
    assert command[command.index("--parallelism") + 1] == "1"
    assert command[command.index("--task-timeout") + 1] == "600s"
    assert command[command.index("--max-retries") + 1] == "0"


@pytest.mark.parametrize("change", ["project", "image", "job", "retry", "timeout", "limits"])
def test_legacy_task_wrapper_rejects_any_broader_execution(change):
    command = [
        "gcloud",
        "run",
        "jobs",
        "create",
        "jarvis-p43-123456789-1",
        "--project",
        "qtr-jarvis-stage",
        "--region",
        "us-central1",
        "--image",
        subject.REFERENCE,
        "--service-account",
        "research-stage-job@qtr-jarvis-stage.iam.gserviceaccount.com",
        "--tasks",
        "1",
        "--max-retries",
        "0",
        "--task-timeout",
        "600s",
    ]
    if change == "project":
        command[command.index("--project") + 1] = "qtr-jarvis-prod"
    elif change == "image":
        command[command.index("--image") + 1] = "latest"
    elif change == "job":
        command[4] = "research-job"
    elif change == "retry":
        command[command.index("--max-retries") + 1] = "1"
    elif change == "timeout":
        command[command.index("--task-timeout") + 1] = "3600s"
    else:
        command += ["--memory", "32Gi"]
    with pytest.raises(ValueError):
        legacy.bounded_create(command, "123456789-1")


@pytest.mark.parametrize("case", ["valid", "extra_class", "wrong_digest"])
def test_legacy_production_inventory_is_exact_and_baseline_checked_before_start(monkeypatch, case):
    inventory = [{"metadata": {"name": "research-job"}}]
    if case == "extra_class":
        inventory.append({"metadata": {"name": "research-job-small"}})
    digest = subject.policy.BASE_IMAGE if case != "wrong_digest" else "sha256:" + "0" * 64
    job = {
        "spec": {
            "template": {
                "spec": {
                    "template": {
                        "spec": {
                            "containers": [{"image": normal.TARGET_IMAGE + ":original@" + digest}]
                        }
                    }
                }
            }
        }
    }
    monkeypatch.setattr(
        runner.deploy, "output", lambda args: json.dumps(inventory if "list" in args else job)
    )
    if case == "valid":
        assert set(runner.legacy_batch_images(manifest(), before=True)) == {"medium"}
    else:
        with pytest.raises(ValueError):
            runner.legacy_batch_images(manifest(), before=True)
