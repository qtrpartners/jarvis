"""Apply only the separately owner-approved, hashed staging IAM plan once."""

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime

from prepare_registry_plan import EXPECTED, TARGET, TERRAFORM
from qualification_controller import MERGE, ROOT, SOURCE, require_main, save

GCLOUD = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
BUCKET = "qtr-jarvis-stage-tfstate-793552056690"


def generation():
    data = json.loads(
        subprocess.check_output(
            [
                GCLOUD,
                "storage",
                "objects",
                "describe",
                f"gs://{BUCKET}/environments/stage/default.tfstate",
                "--format=json(generation)",
            ],
            text=True,
            timeout=30,
        )
    )
    return str(data["generation"])


def binding_readback():
    data = json.loads(
        subprocess.check_output(
            [
                GCLOUD,
                "artifacts",
                "repositories",
                "get-iam-policy",
                "research",
                "--project=qtr-jarvis-stage",
                "--location=us-central1",
                "--format=json",
            ],
            text=True,
            timeout=30,
        )
    )
    found = any(
        b.get("role") == EXPECTED["role"]
        and not b.get("condition")
        and EXPECTED["member"] in b.get("members", [])
        for b in data.get("bindings", [])
    )
    return {"expected_membership_present": found, "etag": data.get("etag")}


def apply(root=ROOT):
    private = root / "iam-plan-private"
    approval = json.loads((root / "owner-iam-apply-approval.json").read_text())
    summary = json.loads((private / "plan-scope-summary.json").read_text())
    binary = private / "registry-reader.tfplan"
    if not (
        approval.get("owner") == "joshuamyers22"
        and approval.get("explicit_iam_apply_approval") is True
        and approval.get("source_merge") == MERGE
        and datetime.now(UTC)
        < datetime.fromisoformat(approval["apply_not_after"].replace("Z", "+00:00"))
        and approval.get("plan_sha256")
        == summary["plan_sha256"]
        == hashlib.sha256(binary.read_bytes()).hexdigest()
        and summary["managed_changes"] == [{"address": TARGET, "actions": ["create"]}]
        and summary["exact_binding"] == EXPECTED
        and summary["apply_executed"] is False
    ):
        raise ValueError(
            "Exact saved-plan IAM approval is absent or differs from review"
        )
    if (private / "apply-intent.json").exists():
        raise ValueError("Apply authority consumed; do not repeat")
    require_main()
    state = json.loads((private / "post-plan-state-object-metadata.json").read_text())
    if generation() != str(state["generation"]):
        raise ValueError("Canonical state changed after review; prepare a fresh plan")
    with (private / "apply-intent.json").open("x") as out:
        json.dump(
            {
                "requested_at": datetime.now(UTC).isoformat(),
                "plan_sha256": summary["plan_sha256"],
                "source_merge": MERGE,
                "apply_calls_allowed": 1,
                "automatic_retry": False,
            },
            out,
            indent=2,
        )
    result = subprocess.run(
        [
            TERRAFORM,
            "-chdir=" + str(SOURCE / "terraform/live/gcp/stage"),
            "apply",
            "-input=false",
            "-lock-timeout=30s",
            str(binary),
        ],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    log = private / "apply.log"
    log.write_text(result.stdout + result.stderr)
    log.chmod(0o600)
    if result.returncode:
        save(
            private / "apply-outcome-uncertain.json",
            {
                "exit": result.returncode,
                "repeat_forbidden": True,
                "qualification_blocked": True,
            },
        )
        raise RuntimeError(
            "IAM apply failed or uncertain; inspect the private log and do not retry"
        )
    policy = binding_readback()
    if not policy["expected_membership_present"]:
        raise RuntimeError(
            "Repository reader membership is unverified; no qualification start"
        )
    receipt = {
        "completed_at": datetime.now(UTC).isoformat(),
        "source_merge": MERGE,
        "plan_sha256": summary["plan_sha256"],
        "applied_binding": EXPECTED,
        "repository_readback": policy,
        "new_state_generation": generation(),
        "production_change": False,
        "new_resource_start": False,
    }
    save(private / "apply-verified.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-approved", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(apply()), flush=True)


if __name__ == "__main__":
    main()
