"""Reviewed desired state for the one verified PyArrow maintenance subject."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from scripts import gcp_promotion as normal
from scripts import maintenance_publication as policy
from scripts import maintenance_recovery as recovery
from scripts import maintenance_staging as staging
from scripts import maintenance_subject as subject

TAG = f"maintenance-{policy.SOURCE}-{subject.VERIFICATION_RUN}"
KIND = "production-pyarrow-maintenance"


def validate_manifest(m: dict) -> None:
    normal.require(
        set(m)
        == {
            "schema_version",
            "kind",
            "environment",
            "project",
            "group",
            "source_commit",
            "image",
            "maintenance",
            "integration_run_id",
            "recovery_run_id",
            "qualification_commit",
            "reason",
            "requested_by",
            "created_at",
            "operation",
            "expected_current_digest",
            "execution_lease",
        },
        "Unexpected maintenance desired-state fields",
    )
    normal.require(
        m["schema_version"] == 2
        and m["kind"] == KIND
        and m["environment"] == "prod"
        and m["project"] == "qtr-jarvis-prod"
        and m["group"] == "production-validation"
        and m["source_commit"] == policy.SOURCE,
        "Unexpected maintenance deployment boundary or source",
    )
    normal.require(
        m["image"]
        == {
            "source": normal.SOURCE_IMAGE,
            "destination": normal.TARGET_IMAGE,
            "digest": recovery.DIGEST,
            "tag": TAG,
        },
        "Maintenance image must be the one frozen verified subject",
    )
    normal.require(
        m["maintenance"]
        == {
            "verification_run": subject.VERIFICATION_RUN,
            "verification_artifact": subject.VERIFICATION_ARTIFACT,
            "producer_run": recovery.PRODUCER,
        },
        "Maintenance verifier and failed producer must remain distinct",
    )
    normal.require(
        all(type(m[k]) is int and m[k] > 0 for k in ["integration_run_id", "recovery_run_id"])
        and m["integration_run_id"] != m["recovery_run_id"]
        and isinstance(m["qualification_commit"], str)
        and bool(policy.COMMIT.fullmatch(m["qualification_commit"])),
        "Distinct actual qualification runs and a pinned harness are required",
    )
    normal.require(m["operation"] == "promote", "This one-subject repair supports promotion only")
    normal.require(
        m["expected_current_digest"] == policy.BASE_IMAGE,
        "Maintenance repair requires the reviewed deployed baseline",
    )
    normal.require(
        isinstance(m["reason"], str)
        and 1 <= len(m["reason"].strip()) <= 1000
        and m["requested_by"] == policy.OWNER,
        "A bounded owner change reason is required",
    )
    created = datetime.fromisoformat(m["created_at"].replace("Z", "+00:00"))
    normal.require(created.tzinfo is not None, "Manifest creation time needs a timezone")
    subject.validate_lease_reference(m["execution_lease"])


def qualification(run_id: int, mode: str, target: Path) -> tuple[dict, dict]:
    workflow = "maintenance-staging" + ("-recovery" if mode == "recovery" else "")
    run = normal.api(f"{subject.BASE}/actions/runs/{run_id}")
    normal.passing_run(run, workflow)
    subject.named_approval(normal.api(f"{subject.BASE}/actions/runs/{run_id}/approvals"), "staging")
    recovery.validate_push_ci(
        normal.api(
            f"{subject.BASE}/actions/runs?branch=main&event=push&per_page=100&head_sha={run['head_sha']}"
        )["workflow_runs"],
        run["head_sha"],
    )
    artifacts = normal.api(f"{subject.BASE}/actions/runs/{run_id}/artifacts?per_page=100")[
        "artifacts"
    ]
    name = f"{workflow}-{run_id}-{run['run_attempt']}"
    matches = [a for a in artifacts if a.get("name") == name]
    normal.require(
        len(artifacts) < 100 and len(matches) == 1, "Expected one exact qualification artifact"
    )
    artifact = normal.api(f"{subject.BASE}/actions/artifacts/{matches[0]['id']}")
    normal.require(
        artifact.get("expired") is False
        and artifact.get("name") == name
        and artifact.get("workflow_run", {}).get("id") == run_id
        and artifact.get("workflow_run", {}).get("head_sha") == run["head_sha"]
        and artifact.get("workflow_run", {}).get("repository_id") == policy.REPOSITORY_ID
        and artifact.get("workflow_run", {}).get("head_repository_id") == policy.REPOSITORY_ID
        and 0 < artifact.get("size_in_bytes", 0) <= 64 * 1024**2,
        "Qualification artifact is foreign, expired or excessive",
    )
    data = subprocess.check_output(
        ["gh", "api", f"{subject.BASE}/actions/artifacts/{artifact['id']}/zip"]
    )
    normal.require(
        artifact.get("digest") == "sha256:" + hashlib.sha256(data).hexdigest(),
        "Qualification archive digest differs",
    )
    subject.unpack_archive(data, target)
    record = normal.one_json(target, "maintenance-qualification.json")
    staging.validate_qualification(mode, run, record)
    return run, record


def verify_evidence(m: dict, root: Path) -> None:
    validate_manifest(m)
    subject.fetch(root / "subject")
    for key, mode in [("integration_run_id", "integration"), ("recovery_run_id", "recovery")]:
        run, _ = qualification(m[key], mode, root / mode)
        normal.require(
            run["head_sha"] == m["qualification_commit"],
            "Qualification harness differs from reviewed desired state",
        )
        frozen = normal.api(f"{subject.BASE}/actions/runs/{subject.VERIFICATION_RUN}")
        normal.require(
            run["created_at"] >= frozen["updated_at"],
            "Qualification must follow the frozen successful verifier",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    proposal = sub.add_parser("proposal")
    for key in ("integration-run-id", "recovery-run-id"):
        proposal.add_argument("--" + key, required=True, type=int)
    proposal.add_argument("--reason", required=True)
    proposal.add_argument("--qualification-commit", required=True)
    proposal.add_argument("--lease-review", required=True)
    reviewed = sub.add_parser("reviewed")
    reviewed.add_argument("--pull-request", type=int, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--manifest", type=Path, required=True)
    for command in (proposal, reviewed, verify):
        command.add_argument("--evidence-dir", type=Path, default=Path("promotion-evidence"))
    args = parser.parse_args()
    root = args.evidence_dir
    root.mkdir(parents=True, exist_ok=True)
    if args.action == "proposal":
        m = {
            "schema_version": 2,
            "kind": KIND,
            "environment": "prod",
            "project": "qtr-jarvis-prod",
            "group": "production-validation",
            "source_commit": policy.SOURCE,
            "image": {
                "source": normal.SOURCE_IMAGE,
                "destination": normal.TARGET_IMAGE,
                "digest": recovery.DIGEST,
                "tag": TAG,
            },
            "maintenance": {
                "verification_run": subject.VERIFICATION_RUN,
                "verification_artifact": subject.VERIFICATION_ARTIFACT,
                "producer_run": recovery.PRODUCER,
            },
            "integration_run_id": args.integration_run_id,
            "recovery_run_id": args.recovery_run_id,
            "qualification_commit": args.qualification_commit,
            "reason": args.reason,
            "requested_by": os.environ["GITHUB_ACTOR"],
            "created_at": datetime.now(UTC).isoformat(),
            "operation": "promote",
            "expected_current_digest": policy.BASE_IMAGE,
            "execution_lease": args.lease_review,
        }
        verify_evidence(m, root / "verified")
        description = (
            f"Verified maintenance evidence: https://github.com/{policy.REPOSITORY}/actions/runs/{subject.VERIFICATION_RUN}\n\n"
            f"Originally failed producer (not relabelled): {recovery.PRODUCER}\n\n"
            f"Passing maintenance integration: {m['integration_run_id']}\n\n"
            f"Passing physical restore: {m['recovery_run_id']}\n\n"
        )
        result = normal.open_proposal(m, evidence_description=description)
        (root / "proposal.json").write_text(json.dumps(result, indent=2) + "\n")
    else:
        m = (
            normal.load_reviewed_manifest(args.pull_request, root)
            if args.action == "reviewed"
            else json.loads(args.manifest.read_text())
        )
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
