"""Real retained evidence and negative authority/transport regression controls."""

import copy
import io
import json
import os
import shutil
import stat
import zipfile
from pathlib import Path

import pytest

from scripts import maintenance_subject as module
from tests.test_scripts.test_maintenance_recovery import caller, origin

FIXTURE = Path(__file__).parents[1] / "fixtures/maintenance-verification-52819616152"
LEASE = "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/execution-review.md"


def metadata():
    return [
        json.loads((FIXTURE / (name + ".json")).read_text())
        for name in ["run", "artifact", "approvals"]
    ]


@pytest.fixture
def evidence(tmp_path):
    target = tmp_path / "original"
    module.unpack_archive(
        (FIXTURE / "evidence.zip").read_bytes(),
        target,
        names=set(module.recovery.FILES)
        | {
            "bundle-verification.json",
            "maintenance-recovery.json",
        },
    )
    return target


def test_actual_retained_record_preserves_failed_producer_and_exact_subject(evidence):
    module.validate_verification(*metadata())
    source = module.validate_record(evidence)
    assert source["commit"] == module.policy.SOURCE
    assert not (evidence / "release.json").exists()


@pytest.mark.parametrize(
    "case",
    [
        "failed",
        "retry",
        "source",
        "fork",
        "actor",
        "artifact",
        "archive",
        "expired",
        "foreign_artifact",
        "no_approval",
        "bot_approval",
    ],
)
def test_actual_verifier_metadata_requires_every_frozen_gate(case):
    run, artifact, approvals = metadata()
    if case == "failed":
        run["conclusion"] = "failure"
    elif case == "retry":
        run["run_attempt"] = 2
    elif case == "source":
        run["head_sha"] = "0" * 40
    elif case == "fork":
        run["head_repository"]["id"] = 1
    elif case == "actor":
        run["actor"]["login"] = "bot"
    elif case == "artifact":
        artifact["id"] += 1
    elif case == "archive":
        artifact["digest"] = "sha256:" + "0" * 64
    elif case == "expired":
        artifact["expired"] = True
    elif case == "foreign_artifact":
        artifact["workflow_run"]["head_sha"] = "0" * 40
    elif case == "no_approval":
        approvals.clear()
    else:
        approvals[0]["user"]["login"] = "bot"
    with pytest.raises(ValueError):
        module.validate_verification(run, artifact, approvals)


@pytest.mark.parametrize(
    "case",
    [
        "schema",
        "image",
        "successful_producer",
        "other_verifier",
        "rebuilt",
        "missing_hash",
        "changed_hash",
        "source",
    ],
)
def test_record_cannot_relabel_the_failed_producer_or_substitute_evidence(evidence, case):
    path = evidence / "maintenance-recovery.json"
    record = json.loads(path.read_text())
    if case == "schema":
        record["schema_version"] = 1
    elif case == "image":
        record["image"]["digest"] = "sha256:" + "0" * 64
    elif case == "successful_producer":
        record["producer"]["conclusion"] = "success"
    elif case == "other_verifier":
        record["verifier"]["run"] = "1"
    elif case == "rebuilt":
        record["rebuilt"] = True
    elif case == "missing_hash":
        record["artifacts"].pop("sbom.spdx.json")
    elif case == "changed_hash":
        record["artifacts"]["sbom.spdx.json"]["sha256"] = "0" * 64
    else:
        record["source"]["commit"] = "0" * 40
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        module.validate_record(evidence)


def test_rebinding_a_changed_original_file_still_fails_the_frozen_hash(evidence):
    path = evidence / "runtime-versions.json"
    path.write_text('{"pyarrow":"25.0.1","apache-airflow":"3.3.2"}')
    record_path = evidence / "maintenance-recovery.json"
    record = json.loads(record_path.read_text())
    record["artifacts"][path.name] = {
        "sha256": module.policy.sha(path),
        "bytes": path.stat().st_size,
    }
    record_path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="Original producer evidence changed"):
        module.validate_record(evidence)


@pytest.mark.parametrize("case", ["traversal", "absolute", "symlink", "duplicate"])
def test_archive_members_cannot_escape_or_replace_the_target(tmp_path, case):
    value = io.BytesIO()
    with zipfile.ZipFile(value, "w") as archive:
        if case == "symlink":
            member = zipfile.ZipInfo("link")
            member.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(member, "outside")
        elif case == "duplicate":
            archive.writestr("same", "one")
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr("same", "two")
        else:
            archive.writestr("../outside" if case == "traversal" else "/outside", "one")
    target = tmp_path / "download"
    with pytest.raises(ValueError):
        module.unpack_archive(value.getvalue(), target)
    assert not target.exists() and not (tmp_path / "outside").exists()


@pytest.fixture
def guard_context(monkeypatch):
    context, _, runs, environment = caller()
    workflow = "maintenance-staging"
    run_id = "123"
    values = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": module.policy.REPOSITORY,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_WORKFLOW_REF": (
            f"{module.policy.REPOSITORY}/.github/workflows/{workflow}.yml@refs/heads/main"
        ),
        "GITHUB_SHA": context["commit"],
        "GITHUB_RUN_ID": run_id,
        "GITHUB_RUN_ATTEMPT": "1",
        "MAINTENANCE_LEASE_REVIEW": LEASE,
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    run = {
        "id": 123,
        "head_sha": context["commit"],
        "path": f".github/workflows/{workflow}.yml",
        "event": "workflow_dispatch",
        "status": "in_progress",
        "run_attempt": 1,
        "head_branch": "main",
        "actor": {"login": module.policy.OWNER},
        "repository": {"id": module.policy.REPOSITORY_ID},
        "head_repository": {"id": module.policy.REPOSITORY_ID},
    }
    environment["deployment_branch_policy"] = {
        "protected_branches": False,
        "custom_branch_policies": True,
    }
    approvals = copy.deepcopy(metadata()[2])
    responses = {
        module.BASE + "/git/ref/heads/main": {"object": {"sha": context["commit"]}},
        module.BASE
        + "/actions/runs?branch=main&event=push&per_page=100&head_sha="
        + context["commit"]: {"workflow_runs": runs},
        module.BASE + "/actions/runs/123": run,
        module.BASE + "/environments/staging": environment,
        module.BASE + "/environments/staging/deployment-branch-policies": {
            "branch_policies": [{"name": "main", "type": "branch"}]
        },
        module.BASE + "/actions/runs/123/approvals": approvals,
    }
    for index, item in enumerate(runs):
        item["id"] = 1000 + index
        count = 39 if index == 0 else 1
        jobs = [
            {"id": 10000 + index * 100 + n, "status": "completed", "conclusion": "success"}
            for n in range(count)
        ]
        responses[f"{module.BASE}/actions/runs/{item['id']}/jobs?per_page=100"] = {
            "total_count": count,
            "jobs": jobs,
        }
    monkeypatch.setattr(module, "api", lambda path: responses[path])
    return run, runs, environment, approvals, responses


def test_actual_dispatcher_guard_requires_complete_ci_and_real_approval(guard_context):
    module.guard("maintenance-staging", "staging")


@pytest.mark.parametrize(
    "case",
    [
        "retry",
        "actor",
        "fork",
        "missing_ci",
        "failed_ci",
        "bypass",
        "reviewer",
        "no_approval",
        "branch",
        "lease",
        "no_environment",
        "skipped_job",
        "missing_job",
    ],
)
def test_guard_stops_before_any_cloud_credential_when_a_gate_is_missing(
    guard_context, monkeypatch, case
):
    run, runs, environment, approvals, responses = guard_context
    if case == "retry":
        run["run_attempt"] = 2
    elif case == "actor":
        run["actor"]["login"] = "bot"
    elif case == "fork":
        run["head_repository"]["id"] = 1
    elif case == "missing_ci":
        runs.pop()
    elif case == "failed_ci":
        runs[0]["conclusion"] = "failure"
    elif case == "bypass":
        environment["can_admins_bypass"] = True
    elif case == "reviewer":
        environment["protection_rules"] = []
    elif case == "no_approval":
        approvals.clear()
    elif case == "branch":
        monkeypatch.setenv("GITHUB_REF", "refs/heads/other")
    elif case == "lease":
        monkeypatch.delenv("MAINTENANCE_LEASE_REVIEW")
    elif case in {"skipped_job", "missing_job"}:
        jobs = next(v for key, v in responses.items() if "/jobs?" in key)
        if case == "skipped_job":
            jobs["jobs"][0]["conclusion"] = "skipped"
        else:
            jobs["jobs"].pop()
    with pytest.raises(ValueError):
        module.guard("maintenance-staging", None if case == "no_environment" else "staging")


def test_fetch_uses_actual_frozen_archive_and_fresh_standard_cli(evidence, tmp_path, monkeypatch):
    run, artifact, approvals = metadata()
    original_run, original_artifact, jobs, original_approvals = origin()
    _, _, ci, environment = caller()
    from tests.test_scripts.test_maintenance_publication import gate

    _, pull, checks, _, _ = gate()
    mapping = {
        f"{module.BASE}/actions/runs/{module.VERIFICATION_RUN}": run,
        f"{module.BASE}/actions/artifacts/{module.VERIFICATION_ARTIFACT}": artifact,
        f"{module.BASE}/actions/runs/{module.VERIFICATION_RUN}/approvals": approvals,
        f"{module.BASE}/actions/runs/{module.recovery.PRODUCER}": original_run,
        f"{module.BASE}/actions/artifacts/{module.recovery.ARTIFACT}": original_artifact,
        f"{module.BASE}/actions/runs/{module.recovery.PRODUCER}/jobs?per_page=100": {"jobs": jobs},
        f"{module.BASE}/actions/runs/{module.recovery.PRODUCER}/approvals": original_approvals,
        f"{module.BASE}/pulls/164": pull,
        f"{module.BASE}/environments/staging": environment,
    }
    for commit in [module.VERIFICATION_COMMIT, module.recovery.PRODUCER_COMMIT]:
        runs = copy.deepcopy(ci)
        for item in runs:
            item["head_sha"] = commit
        mapping[
            f"{module.BASE}/actions/runs?branch=main&event=push&per_page=100&head_sha={commit}"
        ] = {"workflow_runs": runs}
    monkeypatch.setattr(module, "api", lambda path: mapping[path])
    monkeypatch.setattr(
        module.policy,
        "capture",
        lambda *args: json.dumps({"headRefOid": module.policy.SOURCE, "statusCheckRollup": checks}),
    )
    monkeypatch.setattr(
        module.subprocess,
        "check_output",
        lambda *args, **kwargs: (FIXTURE / "evidence.zip").read_bytes(),
    )
    calls = []
    monkeypatch.setattr(module, "verify_bundle", lambda *args: calls.append(args))
    release = module.fetch(tmp_path / "fetched")
    assert release.reference == module.REFERENCE and release.commit == module.policy.SOURCE
    assert (
        calls[0][0].name == "reverified"
        and calls[0][3]["builder_commit"] == module.recovery.PRODUCER_COMMIT
    )


def test_real_cosign_reverifies_the_actual_recovery_bundle(evidence):
    if not shutil.which("cosign"):
        if os.environ.get("JARVIS_TEST_REQUIRE_COSIGN") == "1":
            pytest.fail("Required pinned Cosign is missing")
        pytest.skip("Pinned real CLI is required by the Ubuntu host gate")
    fresh = evidence / "fresh"
    fresh.mkdir()
    shutil.copyfile(evidence / "provenance.sigstore.json", fresh / "provenance.sigstore.json")
    receipt = module.verify_bundle(
        fresh, module.policy.IMAGE, module.recovery.DIGEST, module.validate_record(evidence)
    )
    assert receipt["result"] == "pass" and receipt["trust_or_transparency_bypasses"] is False
