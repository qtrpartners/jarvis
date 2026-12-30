"""Resolve reviewed desired state and bind it to passing release evidence.

Only data crosses from jarvis-live. Its code is never executed. This check is
required even where the GitHub plan cannot protect private repository branches.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.gcp_staging_integration import resolve_release

SOURCE_REPO = "qtrpartners/jarvis"
LIVE_REPO = "qtrpartners/jarvis-live"
LIVE_REPO_ID = 1375184011
LIVE_PATH = "environments/prod/release.json"
SOURCE_IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base"
TARGET_IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base"
REVIEWER = "joshuamyers22"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


class PromotionError(RuntimeError):
    """A missing or inconsistent approval or release prerequisite."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise PromotionError(message)


def api(path: str, *, private: bool = False, payload: dict | None = None) -> Any:
    env = os.environ.copy()
    if private:
        env["GH_TOKEN"] = env["GITHUB_APP_TOKEN"]
    command = ["gh", "api", path]
    data = None
    if payload is not None:
        command += ["--method", "POST", "--input", "-"]
        data = json.dumps(payload)
    return json.loads(subprocess.check_output(command, input=data, env=env, text=True))


def open_proposal(m: dict, *, evidence_description: str | None = None) -> dict:
    """Create a proposal; this path never approves or merges the change."""
    repos = api("installation/repositories", private=True)
    require(
        repos.get("total_count") == 1
        and [r.get("id") for r in repos.get("repositories", [])] == [LIVE_REPO_ID],
        "Release App token must select only the private deployment repository",
    )
    prefix = f"repos/{LIVE_REPO}"
    base = api(f"{prefix}/git/ref/heads/main", private=True)["object"]["sha"]
    tree = api(f"{prefix}/git/commits/{base}", private=True)["tree"]["sha"]
    content = json.dumps(m, indent=2, sort_keys=True) + "\n"
    blob = api(
        f"{prefix}/git/blobs", private=True, payload={"content": content, "encoding": "utf-8"}
    )
    updated = api(
        f"{prefix}/git/trees",
        private=True,
        payload={
            "base_tree": tree,
            "tree": [{"path": LIVE_PATH, "mode": "100644", "type": "blob", "sha": blob["sha"]}],
        },
    )
    commit = api(
        f"{prefix}/git/commits",
        private=True,
        payload={
            "message": f"Propose production {m['operation']} of {m['image']['digest']}",
            "tree": updated["sha"],
            "parents": [base],
        },
    )
    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    require(run_id.isdigit() and attempt.isdigit(), "Expected GitHub workflow run coordinates")
    branch = f"promote/prod-{m['image']['digest'][7:19]}-{run_id}-{attempt}"
    api(
        f"{prefix}/git/refs",
        private=True,
        payload={"ref": f"refs/heads/{branch}", "sha": commit["sha"]},
    )
    if evidence_description is None:
        evidence_description = (
            f"Passing publication: https://github.com/{SOURCE_REPO}/actions/runs/{m['publication_run_id']}\n\n"
            f"Passing staging integration: https://github.com/{SOURCE_REPO}/actions/runs/{m['integration_run_id']}\n\n"
            f"Passing staging recovery: https://github.com/{SOURCE_REPO}/actions/runs/{m['recovery_run_id']}\n\n"
        )
    pull = api(
        f"{prefix}/pulls",
        private=True,
        payload={
            "title": f"Propose production {m['operation']}: {m['image']['digest'][:26]}",
            "head": branch,
            "base": "main",
            "body": f"{m['reason']}\n\nSource: `{m['source_commit']}`\n\n"
            f"Digest: `{m['image']['digest']}`\n\n"
            + evidence_description
            + "The release manager must approve this exact commit and merge this PR. "
            "Application deployment requires a separate protected production approval. "
            "The heartbeat fixture emits no market data.",
        },
    )
    return {"number": pull["number"], "url": pull["html_url"], "head_sha": commit["sha"]}


def passing_run(run: dict, workflow: str) -> None:
    require(
        run.get("conclusion") == "success"
        and run.get("status") == "completed"
        and run.get("path") == f".github/workflows/{workflow}.yml"
        and run.get("head_branch") == "main"
        and run.get("head_repository", {}).get("full_name") == SOURCE_REPO
        and run.get("head_repository", {}).get("id") == 1345495849,
        f"Expected a successful {workflow} run from this repository's main branch",
    )


def validate_manifest(m: dict) -> None:
    require(
        set(m)
        == {
            "schema_version",
            "environment",
            "project",
            "group",
            "source_commit",
            "image",
            "publication_run_id",
            "integration_run_id",
            "recovery_run_id",
            "reason",
            "requested_by",
            "created_at",
            "operation",
            "expected_current_digest",
        },
        "Unexpected desired-state fields",
    )
    require(
        m["schema_version"] == 1
        and m["environment"] == "prod"
        and m["project"] == "qtr-jarvis-prod"
        and m["group"] == "production-validation",
        "Desired state must select the approved production validation boundary",
    )
    require(
        isinstance(m["source_commit"], str) and bool(COMMIT.fullmatch(m["source_commit"])),
        "Invalid source commit",
    )
    image = m["image"]
    require(
        isinstance(image, dict) and set(image) == {"source", "destination", "digest", "tag"},
        "Unexpected image fields",
    )
    require(
        image["source"] == SOURCE_IMAGE and image["destination"] == TARGET_IMAGE,
        "Unexpected source or destination repository",
    )
    require(
        isinstance(image["digest"], str) and bool(DIGEST.fullmatch(image["digest"])),
        "A pinned image digest is required",
    )
    for key in ("publication_run_id", "integration_run_id", "recovery_run_id"):
        require(type(m[key]) is int and m[key] > 0, f"Invalid {key}")
    require(
        image["tag"] == f"{m['source_commit']}-{m['publication_run_id']}",
        "Image tag must bind the reviewed source and publication run",
    )
    require(m["operation"] in {"promote", "rollback"}, "Unsupported release operation")
    current = m["expected_current_digest"]
    require(
        current is None or (isinstance(current, str) and bool(DIGEST.fullmatch(current))),
        "Invalid expected current digest",
    )
    if m["operation"] == "rollback":
        require(
            current is not None and current != image["digest"],
            "Rollback must identify two distinct digests",
        )
    require(
        isinstance(m["reason"], str) and 1 <= len(m["reason"].strip()) <= 1000,
        "A bounded change reason is required",
    )
    require(
        isinstance(m["requested_by"], str)
        and bool(re.fullmatch(r"[A-Za-z0-9-]{1,39}", m["requested_by"])),
        "Invalid requesting actor",
    )


def validate_integration(run: dict, evidence: dict, m: dict) -> None:
    passing_run(run, "staging-integration")
    validate_integration_payload(
        run,
        evidence,
        m["source_commit"],
        f"{SOURCE_IMAGE}@{m['image']['digest']}",
        str(m["publication_run_id"]),
    )


def validate_integration_payload(
    run: dict, evidence: dict, source_commit: str, image_reference: str, release_run_id: str
) -> None:
    require(
        evidence.get("schema_version") == 1 and evidence.get("result") == "pass",
        "Staging integration did not pass",
    )
    require(
        evidence.get("run_id") == f"{run['id']}-{run['run_attempt']}"
        and evidence.get("project") == "qtr-jarvis-stage"
        and evidence.get("source_commit") == source_commit
        and evidence.get("release_run_id") == release_run_id
        and evidence.get("image_reference") == image_reference,
        "Staging evidence does not match this publication, digest, and run attempt",
    )
    success = evidence.get("success", {})
    failure = evidence.get("controlled_failure", {})
    require(
        success.get("dag_state") == "success"
        and success.get("completion_marker", {}).get("rows") == 1
        and bool(success.get("airflow_remote_logs"))
        and failure.get("dag_state") == "failed"
        and failure.get("partition_absent") is True
        and bool(failure.get("airflow_remote_logs"))
        and evidence.get("cleanup", {}).get("status") == "pass",
        "Staging output, controlled failure, remote logs, and cleanup are required",
    )


def validate_recovery(run: dict, evidence: dict) -> None:
    passing_run(run, "recovery-drill")
    validate_recovery_payload(evidence, f"quarterly-{run['id']}")


def validate_recovery_payload(evidence: dict, ticket: str) -> None:
    require(
        evidence.get("status") == "passed"
        and evidence.get("environment") == "stage"
        and evidence.get("project") == "qtr-jarvis-stage",
        "Staging recovery has not passed",
    )
    exercises = evidence.get("exercises", {})
    require(
        set(exercises)
        == {"preflight", "cloud_sql", "object_version", "terraform_state", "notebook_volume"}
        and all(v.get("status") == "passed" for v in exercises.values()),
        "Every restore exercise must pass",
    )
    cleanup = evidence.get("cleanup", {})
    require(
        set(cleanup) == {"cloud_sql", "object_version", "terraform_state", "notebook_volume"}
        and all(v.get("status") == "passed" for v in cleanup.values()),
        "Every restore cleanup must pass",
    )
    require(
        evidence.get("ticket") == ticket,
        "Recovery evidence does not belong to this workflow run",
    )


def reviewed_pull_request(pull: dict, reviews: list[dict], files: list[dict]) -> str:
    require(
        pull.get("merged") is True
        and pull.get("base", {}).get("ref") == "main"
        and pull.get("base", {}).get("repo", {}).get("id") == LIVE_REPO_ID
        and pull.get("head", {}).get("repo", {}).get("id") == LIVE_REPO_ID,
        "The desired-state PR must be merged into the private deployment repository",
    )
    head = pull.get("head", {}).get("sha", "")
    require(bool(COMMIT.fullmatch(head)), "Invalid reviewed commit")
    require(
        len(files) == 1
        and files[0].get("filename") == LIVE_PATH
        and files[0].get("status") in {"added", "modified"},
        "Promotion PR may change only the production release manifest",
    )
    decisions = [
        r
        for r in reviews
        if r.get("user", {}).get("login") == REVIEWER
        and r.get("state") in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}
    ]
    decisions.sort(key=lambda r: r["id"])
    require(
        bool(decisions)
        and decisions[-1]["state"] == "APPROVED"
        and decisions[-1].get("commit_id") == head,
        "The release manager must approve the exact final PR commit",
    )
    return head


def download_run(run_id: int, workflow: str, pattern: str, target: Path) -> dict:
    run = api(f"repos/{SOURCE_REPO}/actions/runs/{run_id}")
    passing_run(run, workflow)
    target.mkdir(parents=True, exist_ok=True)
    pattern = pattern.format(attempt=run["run_attempt"])
    subprocess.run(
        [
            "gh",
            "run",
            "download",
            str(run_id),
            "--repo",
            SOURCE_REPO,
            "--pattern",
            pattern,
            "--dir",
            str(target),
        ],
        check=True,
    )
    (target / "run.json").write_text(json.dumps(run))
    return run


def one_json(directory: Path, pattern: str) -> dict:
    paths = list(directory.rglob(pattern))
    require(len(paths) == 1, f"Expected exactly one {pattern} evidence record")
    return json.loads(paths[0].read_text())


def load_reviewed_manifest(pull_request: int, root: Path) -> dict:
    """Share the exact-final-commit/private-blob boundary across release types."""
    prefix = f"repos/{LIVE_REPO}"
    pull = api(f"{prefix}/pulls/{pull_request}", private=True)
    reviews = api(f"{prefix}/pulls/{pull_request}/reviews?per_page=100", private=True)
    files = api(f"{prefix}/pulls/{pull_request}/files?per_page=2", private=True)
    require(len(reviews) < 100, "Review history exceeds bounded resolver; manual review needed")
    head = reviewed_pull_request(pull, reviews, files)
    approved = api(f"{prefix}/contents/{LIVE_PATH}?ref={head}", private=True)
    live = api(f"{prefix}/contents/{LIVE_PATH}?ref=main", private=True)
    require(
        approved.get("type") == "file"
        and approved.get("size", 65537) <= 65536
        and approved.get("sha") == live.get("sha"),
        "Live manifest differs from the reviewed file",
    )
    manifest = json.loads(base64.b64decode(approved["content"], validate=False))
    (root / "review.json").write_text(
        json.dumps(
            {
                "pull_request": pull["html_url"],
                "reviewed_commit": head,
                "manifest_blob": approved["sha"],
                "reviewer": REVIEWER,
            },
            indent=2,
        )
        + "\n"
    )
    return manifest


def verify_evidence(m: dict, root: Path) -> None:
    validate_manifest(m)
    pub = root / "publication"
    download_run(m["publication_run_id"], "staging-publication", "gcp-release-*", pub)
    release = resolve_release(pub, SOURCE_REPO)
    require(
        release.commit == m["source_commit"]
        and release.reference == f"{SOURCE_IMAGE}@{m['image']['digest']}",
        "Publication does not match desired state",
    )
    integration = root / "integration"
    run = download_run(
        m["integration_run_id"],
        "staging-integration",
        f"staging-integration-{m['integration_run_id']}-{{attempt}}",
        integration,
    )
    validate_integration(run, one_json(integration, "staging-integration-*.json"), m)
    recovery = root / "recovery"
    run = download_run(
        m["recovery_run_id"],
        "recovery-drill",
        f"recovery-evidence-{m['recovery_run_id']}",
        recovery,
    )
    paths = [p for p in recovery.rglob("*.json") if p.name != "run.json"]
    require(len(paths) == 1, "Expected one restore evidence record")
    validate_recovery(run, json.loads(paths[0].read_text()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    proposal = sub.add_parser("proposal")
    for flag in ("publication-run-id", "integration-run-id", "recovery-run-id"):
        proposal.add_argument(f"--{flag}", type=int, required=True)
    proposal.add_argument("--reason", required=True)
    proposal.add_argument("--operation", choices=("promote", "rollback"), default="promote")
    proposal.add_argument("--expected-current-digest")
    reviewed = sub.add_parser("reviewed")
    reviewed.add_argument("--pull-request", required=True, type=int)
    verify = sub.add_parser("verify")
    verify.add_argument("--manifest", required=True, type=Path)
    for command in (proposal, reviewed, verify):
        command.add_argument("--evidence-dir", type=Path, default=Path("promotion-evidence"))
    args = parser.parse_args()
    root = args.evidence_dir
    root.mkdir(parents=True, exist_ok=True)
    if args.action == "proposal":
        run = api(f"repos/{SOURCE_REPO}/actions/runs/{args.publication_run_id}")
        passing_run(run, "staging-publication")
        folder = root / "subject"
        download_run(args.publication_run_id, "staging-publication", "gcp-release-*", folder)
        release = resolve_release(folder, SOURCE_REPO)
        m = {
            "schema_version": 1,
            "environment": "prod",
            "project": "qtr-jarvis-prod",
            "group": "production-validation",
            "source_commit": release.commit,
            "image": {
                "source": SOURCE_IMAGE,
                "destination": TARGET_IMAGE,
                "digest": release.digest,
                "tag": f"{release.commit}-{args.publication_run_id}",
            },
            "publication_run_id": args.publication_run_id,
            "integration_run_id": args.integration_run_id,
            "recovery_run_id": args.recovery_run_id,
            "reason": args.reason,
            "requested_by": os.environ["GITHUB_ACTOR"],
            "created_at": datetime.now(UTC).isoformat(),
            "operation": args.operation,
            "expected_current_digest": args.expected_current_digest,
        }
        verify_evidence(m, root / "verified")
        result = open_proposal(m)
        (root / "proposal.json").write_text(json.dumps(result, indent=2) + "\n")
    elif args.action == "reviewed":
        m = load_reviewed_manifest(args.pull_request, root)
        validate_manifest(m)
        verify_evidence(m, root / "verified")
    else:
        m = json.loads(args.manifest.read_text())
        verify_evidence(m, root / "verified")
    (root / "release.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "result": "pass",
                "manifest": str(root / "release.json"),
                "digest": m["image"]["digest"],
            }
        )
    )


if __name__ == "__main__":
    main()
