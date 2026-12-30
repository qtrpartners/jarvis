"""Read-only verification recovery for one frozen maintenance publication.

This emits a distinct recovery record. It does not relabel the failed producer,
build/pull/sign/push an image, obtain cloud credentials, or deploy anything.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path

from scripts import maintenance_publication as policy
from scripts.maintenance_bundle import verify_bundle

PRODUCER = 52795592386
PRODUCER_COMMIT = "7e861cb9d35f0b849642ba58662c138eca64f464"
ARTIFACT = 18260458255
ARCHIVE_SHA256 = "01468e9d2da9418decff7790489280893821f845e8445bf45692d83bf2d66ee1"
ARTIFACT_NAME = f"gcp-maintenance-release-{policy.SOURCE}-{PRODUCER}-1"
DIGEST = "sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d"
WORKFLOW = ".github/workflows/maintenance-recovery.yml"
FAILED_STEP = "Sign and independently verify image and explicit-source provenance"
CI_PATHS = {
    ".github/workflows/" + name + ".yml"
    for name in (
        "research-integration",
        "research-profiles",
        "research-tenancy",
        "ci",
        "tracking",
        "research-governance",
        "lineage",
        "marimo-operations",
        "azure-private-jobs",
        "host-cli",
        "research-publication",
        "research-collaboration",
    )
}
PASSED_STEPS = {
    "Require frozen source, merged owner review, exact CI and protected staging",
    "Validate the existing staging publication boundary",
    "Authenticate only after the maintenance gates pass",
    "Build the legacy-source candidate once",
    "Bound the image before publishing its unique candidate tag",
    "Test the actual immutable digest against its legacy runtime contract",
    "Generate the exact-digest SBOM",
    "Enforce existing HIGH and CRITICAL vulnerability gates",
    "Remove only this job's source worktree",
}
FILES = {
    "arrow-runtime.json": "01683079468b59c7cb2797562a3e7da8adc38faf7fd95525a927a22a8e73fbdd",
    "maintenance-source.json": "00aa3dbca4d575e2be1a20a169a63e56a4fbee5522a6c43941aabb2cab3c9f95",
    "provenance-predicate.json": "93d9629747367b900bd920c61933a623677157e1e1f6577bc67e7abcf6c2827c",
    "provenance.sigstore.json": "803a3cb2003d819b7a91834b1d703f658109d5167f96299e7a100c65f923f5da",
    "runtime-versions.json": "65a5cf386432c5af9a4d4bf50abfaf01ddc02b44ef48447ca946b160b5298bcd",
    "sbom.spdx.json": "315ecd712c3c1be9fc730e9ac6042b1240ce3a8cd67305832fbf9a84c5dc46f4",
    "signature-verification.json": (
        "251cefa17235d2524a4d31412741a7fe037b6895bf7cb2aa31051fe67e2c585b"
    ),
    "smoke.log": "1a04b08acc89d1b2405a92e3f9e735e9e0766d0dfeb61a47dd20d843d38281ac",
    "trivy.json": "e062eb9aae7b5a935f9c732acdfccd9b80d374df69900488ea818b21eeee0d4c",
    "verified-provenance.json": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
}


def require(condition, message):
    policy.require(condition, message)


def validate_push_ci(runs, commit):
    require(
        len(runs) == len(CI_PATHS)
        and {r.get("path") for r in runs} == CI_PATHS
        and all(
            r.get("head_sha") == commit
            and r.get("head_branch") == "main"
            and r.get("event") == "push"
            and r.get("status") == "completed"
            and r.get("conclusion") == "success"
            for r in runs
        ),
        "The complete frozen main CI workflow set must pass",
    )


def validate_caller(context, current_main, main_runs, environment):
    require(
        context.get("repository") == policy.REPOSITORY
        and context.get("ref") == "refs/heads/main"
        and context.get("event") == "workflow_dispatch"
        and context.get("workflow_ref") == f"{policy.REPOSITORY}/{WORKFLOW}@refs/heads/main"
        and bool(policy.COMMIT.fullmatch(context.get("commit", "")))
        and context["commit"] == current_main,
        "Recovery requires the current trusted main dispatcher",
    )
    validate_push_ci(main_runs, context["commit"])
    reviewers = {
        r.get("reviewer", {}).get("login")
        for rule in environment.get("protection_rules", [])
        if rule.get("type") == "required_reviewers"
        for r in rule.get("reviewers", [])
    }
    require(
        environment.get("name") == "staging"
        and policy.OWNER in reviewers
        and environment.get("can_admins_bypass") is False,
        "Recovery must retain named staging review without bypass",
    )


def validate_origin(run, artifact, jobs, approvals):
    require(
        run.get("id") == PRODUCER
        and run.get("head_sha") == PRODUCER_COMMIT
        and run.get("head_branch") == "main"
        and run.get("event") == "workflow_dispatch"
        and run.get("path") == policy.WORKFLOW
        and run.get("run_attempt") == 1
        and run.get("status") == "completed"
        and run.get("conclusion") == "failure"
        and run.get("repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("head_repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("actor", {}).get("login") == policy.OWNER,
        "Producer is not the frozen owner-approved failed publication",
    )
    require(
        artifact.get("id") == ARTIFACT
        and artifact.get("name") == ARTIFACT_NAME
        and artifact.get("digest") == "sha256:" + ARCHIVE_SHA256
        and artifact.get("expired") is False
        and 0 < artifact.get("size_in_bytes", 0) <= 4 * 1024**2
        and artifact.get("workflow_run", {}).get("id") == PRODUCER
        and artifact.get("workflow_run", {}).get("head_sha") == PRODUCER_COMMIT
        and artifact.get("workflow_run", {}).get("repository_id") == policy.REPOSITORY_ID
        and artifact.get("workflow_run", {}).get("head_repository_id") == policy.REPOSITORY_ID,
        "Unexpected original evidence artifact",
    )
    require(
        len(jobs) == 1 and jobs[0].get("conclusion") == "failure", "Unexpected producer job history"
    )
    steps = jobs[0].get("steps", [])
    require(
        {s["name"] for s in steps if s.get("conclusion") == "failure"} == {FAILED_STEP}
        and {s["name"] for s in steps if s.get("conclusion") == "success"} >= PASSED_STEPS,
        "Producer did not pass all prerequisite gates or failed elsewhere",
    )
    require(
        any(
            a.get("state") == "approved"
            and a.get("user", {}).get("login") == policy.OWNER
            and any(e.get("name") == "staging" for e in a.get("environments", []))
            for a in approvals
        ),
        "Producer lacks named staging approval",
    )


def validate_invocation(context, run, approvals):
    require(
        str(run.get("id")) == context.get("run_id")
        and run.get("head_sha") == context.get("commit")
        and run.get("path") == WORKFLOW
        and run.get("head_branch") == "main"
        and run.get("event") == "workflow_dispatch"
        and run.get("run_attempt") == 1
        and context.get("attempt") == "1"
        and run.get("status") == "in_progress"
        and run.get("repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("head_repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("actor", {}).get("login") == policy.OWNER,
        "Recovery invocation is not the actual protected owner run",
    )
    require(
        any(
            a.get("state") == "approved"
            and a.get("user", {}).get("login") == policy.OWNER
            and any(e.get("name") == "staging" for e in a.get("environments", []))
            for a in approvals
        ),
        "Recovery lacks actual named staging approval",
    )


def unpack(data: bytes, destination: Path):
    require(
        len(data) <= 4 * 1024**2 and hashlib.sha256(data).hexdigest() == ARCHIVE_SHA256,
        "Original evidence archive hash or size differs",
    )
    require(not destination.exists(), "Recovery input directory already exists")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        require(
            len(members) == len(FILES) and {m.filename for m in members} == set(FILES),
            "Original evidence archive inventory differs",
        )
        require(
            sum(m.file_size for m in members) <= 20 * 1024**2,
            "Evidence archive exceeds extraction budget",
        )
        checked = {}
        for member in members:
            require(
                member.file_size <= 16 * 1024**2 and not stat.S_ISLNK(member.external_attr >> 16),
                "Unsafe evidence member",
            )
            with archive.open(member) as stream:
                value = stream.read(16 * 1024**2 + 1)
            require(
                len(value) == member.file_size
                and hashlib.sha256(value).hexdigest() == FILES[member.filename],
                "Original evidence member hash differs",
            )
            checked[member.filename] = value
    destination.mkdir(parents=True)
    for name, value in checked.items():
        (destination / name).write_bytes(value)


def validate_retained(input_directory):
    record = json.loads((input_directory / "maintenance-source.json").read_text())
    require(
        record.get("commit") == policy.SOURCE
        and record.get("tree") == policy.SOURCE_TREE
        and record.get("builder_commit") == PRODUCER_COMMIT
        and record.get("invocation")
        == f"https://github.com/{policy.REPOSITORY}/actions/runs/{PRODUCER}/attempts/1",
        "Original source or builder differs",
    )
    expected = policy.predicate(record, policy.IMAGE, DIGEST)
    require(
        json.loads((input_directory / "provenance-predicate.json").read_text()) == expected,
        "Retained predicate differs from frozen producer",
    )
    policy.validate_runtime_evidence(input_directory)
    signature = json.loads((input_directory / "signature-verification.json").read_text())
    require(
        isinstance(signature, list)
        and len(signature) == 1
        and signature[0].get("critical", {}).get("image", {}).get("docker-manifest-digest")
        == DIGEST
        and signature[0].get("critical", {}).get("identity", {}).get("docker-reference")
        == policy.IMAGE + "@" + DIGEST,
        "Retained image-signature result differs",
    )
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--input-directory", required=True, type=Path)
    args = parser.parse_args()
    require(
        os.environ.get("GITHUB_ACTIONS") == "true", "Recovery runs only in its protected workflow"
    )
    require(not args.output.exists(), "Recovery output already exists")
    context = {
        "repository": os.environ.get("GITHUB_REPOSITORY"),
        "ref": os.environ.get("GITHUB_REF"),
        "event": os.environ.get("GITHUB_EVENT_NAME"),
        "workflow_ref": os.environ.get("GITHUB_WORKFLOW_REF"),
        "commit": os.environ.get("GITHUB_SHA"),
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
    }
    require(
        context["run_id"]
        and context["run_id"].isascii()
        and context["run_id"].isdigit()
        and len(context["run_id"]) <= 20,
        "Invalid recovery run identity",
    )
    api = policy.api
    base = f"repos/{policy.REPOSITORY}"
    environment = api(base + "/environments/staging")
    runs = api(
        base
        + "/actions/runs?branch=main&event=push&per_page=100&head_sha="
        + str(context["commit"])
    )["workflow_runs"]
    validate_caller(context, api(base + "/git/ref/heads/main")["object"]["sha"], runs, environment)
    validate_invocation(
        context,
        api(base + "/actions/runs/" + context["run_id"]),
        api(base + "/actions/runs/" + context["run_id"] + "/approvals"),
    )
    run = api(f"{base}/actions/runs/{PRODUCER}")
    artifact = api(f"{base}/actions/artifacts/{ARTIFACT}")
    jobs = api(f"{base}/actions/runs/{PRODUCER}/jobs?per_page=100")["jobs"]
    approvals = api(f"{base}/actions/runs/{PRODUCER}/approvals")
    validate_origin(run, artifact, jobs, approvals)
    data = subprocess.check_output(["gh", "api", f"{base}/actions/artifacts/{ARTIFACT}/zip"])
    unpack(data, args.input_directory)
    record = validate_retained(args.input_directory)
    rollup = json.loads(
        policy.capture(
            "gh",
            "pr",
            "view",
            "164",
            "--repo",
            policy.REPOSITORY,
            "--json",
            "headRefOid,statusCheckRollup",
        )
    )
    require(rollup["headRefOid"] == policy.SOURCE, "Legacy source changed")
    producer_ci = api(
        base + "/actions/runs?branch=main&event=push&per_page=100&head_sha=" + PRODUCER_COMMIT
    )["workflow_runs"]
    validate_push_ci(producer_ci, PRODUCER_COMMIT)
    # Validate the original context as historical producer evidence, never as
    # this recovery workflow's identity or current builder.
    policy.validate_gate(
        record["builder_context"],
        api(base + "/pulls/164"),
        rollup["statusCheckRollup"],
        environment,
        producer_ci,
    )
    args.output.mkdir(parents=True)
    for name in FILES:
        if name != "verified-provenance.json":
            shutil.copyfile(args.input_directory / name, args.output / name)
    verify_bundle(args.output, policy.IMAGE, DIGEST, record)
    artifacts = {
        p.name: {"sha256": policy.sha(p), "bytes": p.stat().st_size}
        for p in sorted(args.output.iterdir())
        if p.is_file()
    }
    result = {
        "schema_version": 3,
        "kind": "production-pyarrow-maintenance-verification-recovery",
        "result": "pass",
        "image": {"name": policy.IMAGE, "digest": DIGEST},
        "source": record,
        "producer": {
            "commit": PRODUCER_COMMIT,
            "run": PRODUCER,
            "conclusion": "failure",
            "failed_step": FAILED_STEP,
            "artifact": ARTIFACT,
            "archive_sha256": ARCHIVE_SHA256,
        },
        "verifier": {
            "commit": context["commit"],
            "workflow": WORKFLOW,
            "run": os.environ["GITHUB_RUN_ID"],
            "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
        },
        "artifacts": artifacts,
        "rebuilt": False,
        "republished": False,
        "resigned": False,
        "deployed": False,
    }
    (args.output / "maintenance-recovery.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
