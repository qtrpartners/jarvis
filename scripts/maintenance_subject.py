"""Consume one actual, owner-approved maintenance verification through standard Cosign."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

from scripts import maintenance_publication as policy
from scripts import maintenance_recovery as recovery
from scripts.gcp_staging_integration import ReleaseSubject, write_github_output
from scripts.maintenance_bundle import ISSUER, verify_bundle

VERIFICATION_RUN = 52819616152
VERIFICATION_COMMIT = "3de573c729be59abd2415a752c8fb89b599c8c8a"
VERIFICATION_ARTIFACT = 18269616400
VERIFICATION_ARCHIVE = "00a83f0db55f55946316a38eff608113bbe7d7987c4ef84e6a14688a2574bb80"
REFERENCE = policy.IMAGE + "@" + recovery.DIGEST
WORKFLOWS = {
    "maintenance-staging",
    "maintenance-staging-recovery",
    "maintenance-production-proposal",
    "maintenance-production-promotion",
}
BASE = "repos/" + policy.REPOSITORY
require = policy.require
api = policy.api


def validate_lease_reference(value: str) -> str:
    """Record a review reference; the actual owner approval remains a separate gate."""
    require(
        isinstance(value, str)
        and bool(
            re.fullmatch(
                r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
                value,
            )
        )
        and ".." not in PurePosixPath(value).parts,
        "A pinned execution-lease review is required",
    )
    return value


def validate_verification(run: dict, artifact: dict, approvals: list) -> None:
    require(
        run.get("id") == VERIFICATION_RUN
        and run.get("head_sha") == VERIFICATION_COMMIT
        and run.get("path") == recovery.WORKFLOW
        and run.get("head_branch") == "main"
        and run.get("event") == "workflow_dispatch"
        and run.get("run_attempt") == 1
        and run.get("status") == "completed"
        and run.get("conclusion") == "success"
        and run.get("repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("head_repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("actor", {}).get("login") == policy.OWNER,
        "Expected the actual frozen successful maintenance verifier",
    )
    require(
        artifact.get("id") == VERIFICATION_ARTIFACT
        and artifact.get("name") == f"maintenance-evidence-recovery-{VERIFICATION_RUN}-1"
        and artifact.get("digest") == "sha256:" + VERIFICATION_ARCHIVE
        and artifact.get("expired") is False
        and artifact.get("workflow_run", {}).get("id") == VERIFICATION_RUN
        and artifact.get("workflow_run", {}).get("head_sha") == VERIFICATION_COMMIT
        and artifact.get("workflow_run", {}).get("repository_id") == policy.REPOSITORY_ID
        and artifact.get("workflow_run", {}).get("head_repository_id") == policy.REPOSITORY_ID
        and 0 < artifact.get("size_in_bytes", 0) <= 4 * 1024**2,
        "Frozen maintenance verification artifact differs",
    )
    named_approval(approvals, "staging")


def named_approval(approvals: list, environment: str) -> None:
    require(
        any(
            a.get("state") == "approved"
            and a.get("user", {}).get("login") == policy.OWNER
            and any(e.get("name") == environment for e in a.get("environments", []))
            for a in approvals
        ),
        "Actual named environment approval is required",
    )


def require_complete_ci(commit: str) -> None:
    runs = api(f"{BASE}/actions/runs?branch=main&event=push&per_page=100&head_sha={commit}")[
        "workflow_runs"
    ]
    recovery.validate_push_ci(runs, commit)
    jobs = []
    for run in runs:
        result = api(f"{BASE}/actions/runs/{run['id']}/jobs?per_page=100")
        require(
            result.get("total_count") == len(result.get("jobs", [])) and len(result["jobs"]) < 100,
            "CI job set is incomplete or excessive",
        )
        jobs.extend(result["jobs"])
    require(
        len(jobs) == 50
        and len({job.get("id") for job in jobs}) == 50
        and all(
            job.get("status") == "completed" and job.get("conclusion") == "success" for job in jobs
        ),
        "All50 exact-main CI jobs must pass without skips",
    )


def unpack_archive(data: bytes, target: Path, *, names: set | None = None) -> None:
    require(not target.exists() and not target.is_symlink(), "Artifact target already exists")
    require(0 < len(data) <= 64 * 1024**2, "Artifact download exceeds budget")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        files = [m for m in members if not m.is_dir()]
        require(
            len(members) <= 2048 and len({m.filename for m in members}) == len(members),
            "Duplicate or excessive archive members",
        )
        if names is not None:
            require(
                len(files) == len(names) and {m.filename for m in files} == names,
                "Frozen artifact inventory differs",
            )
        require(
            sum(m.file_size for m in files) <= 256 * 1024**2, "Expanded artifact exceeds budget"
        )
        for member in members:
            path = PurePosixPath(member.filename)
            require(
                not path.is_absolute()
                and ".." not in path.parts
                and "\\" not in member.filename
                and not stat.S_ISLNK(member.external_attr >> 16)
                and len(path.parts) <= 8
                and member.file_size <= 32 * 1024**2,
                "Unsafe artifact member",
            )
            require(path.as_posix() == member.filename.rstrip("/"), "Non-canonical artifact path")
        target.mkdir(parents=True)
        for member in files:
            destination = target / member.filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as stream:
                value = stream.read(32 * 1024**2 + 1)
            require(len(value) == member.file_size, "Expanded artifact member differs")
            destination.write_bytes(value)
            destination.chmod(0o600)


def validate_record(folder: Path) -> dict:
    record = json.loads((folder / "maintenance-recovery.json").read_text())
    require(
        record.get("schema_version") == 3
        and record.get("result") == "pass"
        and record.get("kind") == "production-pyarrow-maintenance-verification-recovery",
        "Expected a distinct passing maintenance recovery record",
    )
    require(
        record.get("image") == {"name": policy.IMAGE, "digest": recovery.DIGEST}
        and record.get("producer")
        == {
            "commit": recovery.PRODUCER_COMMIT,
            "run": recovery.PRODUCER,
            "conclusion": "failure",
            "failed_step": recovery.FAILED_STEP,
            "artifact": recovery.ARTIFACT,
            "archive_sha256": recovery.ARCHIVE_SHA256,
        }
        and record.get("verifier")
        == {
            "commit": VERIFICATION_COMMIT,
            "workflow": recovery.WORKFLOW,
            "run": str(VERIFICATION_RUN),
            "attempt": "1",
        }
        and all(record.get(k) is False for k in ["rebuilt", "republished", "resigned", "deployed"]),
        "Maintenance source, producer or verifier identity differs",
    )
    expected = set(recovery.FILES) | {"bundle-verification.json"}
    artifacts = record.get("artifacts", {})
    require(set(artifacts) == expected, "Maintenance evidence inventory differs")
    for name in expected:
        path = folder / name
        require(
            path.is_file()
            and not path.is_symlink()
            and artifacts[name] == {"sha256": policy.sha(path), "bytes": path.stat().st_size},
            "Maintenance evidence hash differs",
        )
        if name in recovery.FILES and name != "verified-provenance.json":
            require(policy.sha(path) == recovery.FILES[name], "Original producer evidence changed")
    source = recovery.validate_retained(folder)
    require(record.get("source") == source, "Recovery source differs from original source")
    receipt = json.loads((folder / "bundle-verification.json").read_text())
    require(
        receipt
        == {
            "result": "pass",
            "method": "cosign verify-blob-attestation",
            "image": policy.IMAGE,
            "digest": recovery.DIGEST,
            "predicate_type": policy.PREDICATE_TYPE,
            "certificate_identity": policy.IDENTITY,
            "certificate_issuer": ISSUER,
            "claims_checked": True,
            "trust_or_transparency_bypasses": False,
            "bundle_sha256": policy.sha(folder / "provenance.sigstore.json"),
            "verified_envelope_sha256": policy.sha(folder / "verified-provenance.json"),
        },
        "Retained strict-bundle verification contract differs",
    )
    policy.validate_verified_attestation(
        json.loads((folder / "verified-provenance.json").read_text()),
        policy.predicate(source, policy.IMAGE, recovery.DIGEST),
        policy.IMAGE,
        recovery.DIGEST,
    )
    return source


def fetch(target: Path) -> ReleaseSubject:
    run = api(f"{BASE}/actions/runs/{VERIFICATION_RUN}")
    artifact = api(f"{BASE}/actions/artifacts/{VERIFICATION_ARTIFACT}")
    approvals = api(f"{BASE}/actions/runs/{VERIFICATION_RUN}/approvals")
    validate_verification(run, artifact, approvals)
    for commit in (VERIFICATION_COMMIT, recovery.PRODUCER_COMMIT):
        recovery.validate_push_ci(
            api(f"{BASE}/actions/runs?branch=main&event=push&per_page=100&head_sha={commit}")[
                "workflow_runs"
            ],
            commit,
        )
    recovery.validate_origin(
        api(f"{BASE}/actions/runs/{recovery.PRODUCER}"),
        api(f"{BASE}/actions/artifacts/{recovery.ARTIFACT}"),
        api(f"{BASE}/actions/runs/{recovery.PRODUCER}/jobs?per_page=100")["jobs"],
        api(f"{BASE}/actions/runs/{recovery.PRODUCER}/approvals"),
    )
    data = subprocess.check_output(
        ["gh", "api", f"{BASE}/actions/artifacts/{VERIFICATION_ARTIFACT}/zip"]
    )
    require(
        len(data) <= 4 * 1024**2 and hashlib.sha256(data).hexdigest() == VERIFICATION_ARCHIVE,
        "Frozen verification archive differs",
    )
    unpack_archive(
        data,
        target,
        names=set(recovery.FILES)
        | {
            "bundle-verification.json",
            "maintenance-recovery.json",
        },
    )
    source = validate_record(target)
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
    require(rollup["headRefOid"] == policy.SOURCE, "Maintenance source changed")
    policy.validate_gate(
        source["builder_context"],
        api(f"{BASE}/pulls/164"),
        rollup["statusCheckRollup"],
        api(f"{BASE}/environments/staging"),
        api(
            f"{BASE}/actions/runs?branch=main&event=push&per_page=100&head_sha="
            + recovery.PRODUCER_COMMIT
        )["workflow_runs"],
    )
    fresh = target / "reverified"
    fresh.mkdir()
    shutil.copyfile(target / "provenance.sigstore.json", fresh / "provenance.sigstore.json")
    verify_bundle(fresh, policy.IMAGE, recovery.DIGEST, source)
    return ReleaseSubject(
        policy.SOURCE,
        policy.IMAGE,
        recovery.DIGEST,
        REFERENCE,
        target / "maintenance-recovery.json",
        policy.IDENTITY,
    )


def guard(workflow: str, environment: str | None = None) -> None:
    require(
        workflow in WORKFLOWS and os.environ.get("GITHUB_ACTIONS") == "true",
        "Maintenance execution requires its trusted manual workflow",
    )
    path = f".github/workflows/{workflow}.yml"
    commit = os.environ.get("GITHUB_SHA", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    require(
        os.environ.get("GITHUB_REPOSITORY") == policy.REPOSITORY
        and os.environ.get("GITHUB_REF") == "refs/heads/main"
        and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and os.environ.get("GITHUB_WORKFLOW_REF") == f"{policy.REPOSITORY}/{path}@refs/heads/main"
        and policy.COMMIT.fullmatch(commit)
        and run_id.isascii()
        and run_id.isdigit()
        and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
        "Untrusted maintenance dispatcher",
    )
    require(api(f"{BASE}/git/ref/heads/main")["object"]["sha"] == commit, "Main changed")
    require_complete_ci(commit)
    run = api(f"{BASE}/actions/runs/{run_id}")
    require(
        run.get("head_sha") == commit
        and run.get("path") == path
        and run.get("id") == int(run_id)
        and run.get("event") == "workflow_dispatch"
        and run.get("status") == "in_progress"
        and run.get("run_attempt") == 1
        and run.get("head_branch") == "main"
        and run.get("actor", {}).get("login") == policy.OWNER
        and run.get("repository", {}).get("id") == policy.REPOSITORY_ID
        and run.get("head_repository", {}).get("id") == policy.REPOSITORY_ID,
        "Actual maintenance invocation differs",
    )
    if workflow in {"maintenance-staging", "maintenance-staging-recovery"}:
        require(environment == "staging", "Staging execution needs protected staging review")
    if environment is not None:
        validate_lease_reference(os.environ.get("MAINTENANCE_LEASE_REVIEW", ""))
        require(environment in {"staging", "production"}, "Unexpected maintenance environment")
        env = api(f"{BASE}/environments/{environment}")
        reviewers = {
            v.get("reviewer", {}).get("login")
            for rule in env.get("protection_rules", [])
            if rule.get("type") == "required_reviewers"
            for v in rule.get("reviewers", [])
        }
        require(
            env.get("can_admins_bypass") is False and policy.OWNER in reviewers,
            "Named review without administrator bypass is required",
        )
        branches = api(f"{BASE}/environments/{environment}/deployment-branch-policies")
        require(
            env.get("deployment_branch_policy")
            == {
                "protected_branches": False,
                "custom_branch_policies": True,
            }
            and [(b.get("name"), b.get("type")) for b in branches.get("branch_policies", [])]
            == [("main", "branch")],
            "Main-only deployment policy is required",
        )
        named_approval(api(f"{BASE}/actions/runs/{run_id}/approvals"), environment)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    resolve = sub.add_parser("resolve")
    resolve.add_argument("--output", type=Path, required=True)
    resolve.add_argument("--github-output", type=Path)
    check = sub.add_parser("guard")
    check.add_argument("--workflow", choices=sorted(WORKFLOWS), required=True)
    check.add_argument("--environment", choices=["staging", "production"])
    args = parser.parse_args()
    if args.action == "guard":
        guard(args.workflow, args.environment)
    else:
        subject = fetch(args.output)
        if args.github_output:
            write_github_output(args.github_output, subject)
        print(
            json.dumps(
                {
                    "result": "pass",
                    "source": subject.commit,
                    "image": subject.reference,
                    "verification_run": VERIFICATION_RUN,
                }
            )
        )


if __name__ == "__main__":
    main()
