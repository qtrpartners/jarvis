"""Bind actual maintenance integration and physical-restore evidence to one subject."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import subprocess
from pathlib import Path

from scripts import gcp_promotion as promotion
from scripts import maintenance_publication as policy
from scripts import maintenance_subject as subject

RUNTIME = {"apache-airflow": "3.3.2", "pyarrow": "26.0.1"}
LEGACY_HARNESS_SHA256 = "9c7dbd3c9cf62636d84c8bfc53493b88ec87617895e2f86c15af89d56c487516"


def check_source(root: Path) -> None:
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    policy.require(
        git("rev-parse", "HEAD") == policy.SOURCE
        and git("rev-parse", "HEAD^{tree}") == policy.SOURCE_TREE,
        "Configuration must use the exact frozen maintenance source",
    )
    subprocess.run(
        ["git", "-C", str(root), "diff", "--exit-code", "HEAD", "--"],
        check=True,
        capture_output=True,
    )
    policy.require(
        policy.sha(root / "scripts/gcp_staging_integration.py") == LEGACY_HARNESS_SHA256,
        "Legacy staging harness differs from frozen source",
    )


def check_runtime() -> dict:
    versions = {name: importlib.metadata.version(name) for name in RUNTIME}
    policy.require(versions == RUNTIME, "Maintenance runner dependencies differ from frozen source")
    return versions


def validate_payload(mode: str, run: dict, payload: dict) -> None:
    if mode == "integration":
        promotion.validate_integration_payload(
            run,
            payload,
            policy.SOURCE,
            subject.REFERENCE,
            str(subject.VERIFICATION_RUN),
        )
    else:
        policy.require(mode == "recovery", "Unknown maintenance qualification")
        promotion.validate_recovery_payload(payload, f"maintenance-{run['id']}")
        policy.require(
            payload.get("image") == subject.REFERENCE,
            "Physical restore must validate with the exact maintenance image",
        )
        sql = payload.get("exercises", {}).get("cloud_sql", {})
        policy.require(
            sql.get("source_instance") == "research-stage-airflow"
            and isinstance(sql.get("target_instance"), str)
            and sql["target_instance"].startswith("recovery-")
            and sql["target_instance"] != sql["source_instance"]
            and sql.get("validation", {}).get("sql_query") == "passed"
            and sql.get("validation", {}).get("airflow_db_check") == "passed"
            and sql.get("instance_state") == "RUNNABLE",
            "Fresh physical SQL restore and application validation are required",
        )
        policy.require(
            sql.get("rpo_seconds") == 300
            and type(sql.get("rto_seconds")) is int
            and 0 <= sql["rto_seconds"] <= 7200,
            "Physical SQL restore must retain measured RPO/RTO objectives",
        )


def validate_qualification(mode: str, run: dict, record: dict) -> None:
    subject.validate_lease_reference(record.get("lease_review", ""))
    promotion.passing_run(run, "maintenance-staging" + ("-recovery" if mode == "recovery" else ""))
    policy.require(
        run.get("event") == "workflow_dispatch"
        and run.get("run_attempt") == 1
        and run.get("actor", {}).get("login") == policy.OWNER
        and run.get("repository", {}).get("id") == policy.REPOSITORY_ID,
        "Qualification must be an actual owner-dispatched first attempt",
    )
    policy.require(
        record.get("schema_version") == 1
        and record.get("result") == "pass"
        and record.get("kind") == f"pyarrow-maintenance-staging-{mode}"
        and record.get("run_id") == f"{run['id']}-1"
        and record.get("harness_commit") == run.get("head_sha")
        and bool(policy.COMMIT.fullmatch(record.get("harness_commit", "")))
        and record.get("configuration_commit") == policy.SOURCE
        and record.get("source_commit") == policy.SOURCE
        and record.get("image_reference") == subject.REFERENCE
        and record.get("verification_run") == subject.VERIFICATION_RUN
        and record.get("verification_artifact") == subject.VERIFICATION_ARTIFACT
        and record.get("runner_runtime") == RUNTIME,
        "Qualification identity, source, runtime or subject differs",
    )
    if mode == "integration":
        policy.require(
            record.get("application_harness_commit") == policy.SOURCE
            and record.get("application_harness_sha256") == LEGACY_HARNESS_SHA256
            and record.get("resource_contract") == "legacy-p43-bounded",
            "Legacy application harness or resource contract differs",
        )
        from scripts.maintenance_legacy_staging import LIMITS

        policy.require(record.get("execution_limits") == LIMITS, "Legacy execution limits differ")
    validate_payload(mode, run, record.get("evidence", {}))


def finalize(mode: str, evidence_dir: Path) -> dict:
    run_id = os.environ["GITHUB_RUN_ID"]
    policy.require(os.environ["GITHUB_RUN_ATTEMPT"] == "1", "No automatic qualification retry")
    pattern = f"staging-integration-{run_id}-1.json" if mode == "integration" else "*.json"
    paths = list(evidence_dir.glob(pattern))
    policy.require(len(paths) == 1, "Expected one actual qualification payload")
    payload = json.loads(paths[0].read_text())
    run = {"id": int(run_id), "run_attempt": 1}
    validate_payload(mode, run, payload)
    result = {
        "schema_version": 1,
        "kind": f"pyarrow-maintenance-staging-{mode}",
        "result": "pass",
        "run_id": f"{run_id}-1",
        "harness_commit": os.environ["GITHUB_SHA"],
        "configuration_commit": policy.SOURCE,
        "source_commit": policy.SOURCE,
        "image_reference": subject.REFERENCE,
        "verification_run": subject.VERIFICATION_RUN,
        "verification_artifact": subject.VERIFICATION_ARTIFACT,
        "runner_runtime": check_runtime(),
        "lease_review": subject.validate_lease_reference(
            os.environ.get("MAINTENANCE_LEASE_REVIEW", "")
        ),
        "evidence": payload,
    }
    if mode == "integration":
        from scripts.maintenance_legacy_staging import LIMITS

        result.update(
            {
                "application_harness_commit": policy.SOURCE,
                "application_harness_sha256": policy.sha(
                    Path.cwd() / "scripts/gcp_staging_integration.py"
                ),
                "resource_contract": "legacy-p43-bounded",
                "execution_limits": LIMITS,
            }
        )
    (evidence_dir / "maintenance-qualification.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check-source")
    check.add_argument("--source", type=Path, required=True)
    finish = sub.add_parser("finalize")
    finish.add_argument("--mode", choices=["integration", "recovery"], required=True)
    finish.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "check-source":
        check_source(args.source)
        print(json.dumps(check_runtime()))
    else:
        finalize(args.mode, args.evidence_dir)


if __name__ == "__main__":
    main()
