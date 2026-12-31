"""Prepare and inspect one real staging IAM plan; this program cannot apply it."""

import hashlib
import json
import os
import shlex
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("/Users/josh/jarvis-maintenance-recovery-readiness-20261231")
SOURCE = Path("/Users/josh/Projects/jarvis-maintenance-iam-plan-20261231")
STACK = SOURCE / "terraform/live/gcp/stage"
PRIVATE = ROOT / "iam-plan-private"
TERRAFORM = "/Users/josh/.local/share/jarvis-bootstrap/tools/terraform-1.13.3/terraform"
MERGE = "930e52366ae4a17515d07bbf91c2f188c06c8fc3"
TARGET = (
    "module.platform.google_artifact_registry_repository_iam_member.recovery_reader[0]"
)
EXPECTED = {
    "project": "qtr-jarvis-stage",
    "location": "us-central1",
    "repository": "research",
    "role": "roles/artifactregistry.reader",
    "member": "serviceAccount:research-stage-recovery@qtr-jarvis-stage.iam.gserviceaccount.com",
}


def private_json(name, value):
    path = PRIVATE / name
    path.write_text(json.dumps(value, indent=2) + "\n")
    path.chmod(0o600)


def main():
    approval = json.loads((ROOT / "owner-source-merge-approval.json").read_text())
    assert (
        approval["actual_merge"] == MERGE
        and approval["normal_source_merge_authorized"] is True
    )
    assert (ROOT / "merged-main-ci-final.json").is_file(), (
        "Exact merged-main CI must finish before live planning"
    )
    ci = json.loads((ROOT / "merged-main-ci-final.json").read_text())
    assert ci["sha"] == MERGE and len(ci["checks"]) == 50 and len(ci["workflows"]) == 12
    assert all(c["conclusion"] == "success" for c in ci["checks"])
    assert (
        subprocess.check_output(
            ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True
        ).strip()
        == MERGE
    )
    sys.path.insert(0, str(SOURCE))
    from scripts.maintenance_publication import api
    from scripts.maintenance_subject import require_complete_ci

    assert api("repos/qtrpartners/jarvis/git/ref/heads/main")["object"]["sha"] == MERGE
    require_complete_ci(MERGE)
    values = {}
    for line in (STACK / ".env.live").read_text().splitlines():
        words = shlex.split(line, comments=True)
        if words and words[0] == "export":
            words = words[1:]
        if not words:
            continue
        if len(words) != 1 or "=" not in words[0]:
            raise ValueError("Only literal private inputs are supported")
        key, value = words[0].split("=", 1)
        values[key] = value
    assert (
        values["JARVIS_ENVIRONMENT"] == "stage"
        and values["TF_VAR_project_id"] == "qtr-jarvis-stage"
    )
    assert values["JARVIS_TFSTATE_BUCKET"] == "qtr-jarvis-stage-tfstate-793552056690"
    assert (
        values["TF_VAR_region"] == "us-central1"
        and values["TF_VAR_zone"] == "us-central1-a"
    )
    env = os.environ.copy()
    assert not env.get("GOOGLE_IMPERSONATE_SERVICE_ACCOUNT"), (
        "Global impersonation is outside this root contract"
    )
    env.update(
        {
            k: v
            for k, v in values.items()
            if k.startswith("TF_VAR_")
            or k
            in (
                "GOOGLE_BACKEND_IMPERSONATE_SERVICE_ACCOUNT",
                "GOOGLE_APPLICATION_CREDENTIALS",
            )
        }
    )
    override = json.loads((PRIVATE / "plan-input-overrides.json").read_text())
    assert (
        override["planning_only"] is True
        and override["workload_changes_allowed"] is False
    )
    env["TF_VAR_application_image"] = override["TF_VAR_application_image"]
    env["TF_IN_AUTOMATION"] = "1"
    commands = [
        [
            "init",
            "-input=false",
            "-lockfile=readonly",
            "-backend-config=bucket=" + values["JARVIS_TFSTATE_BUCKET"],
        ],
        ["workspace", "show"],
        [
            "plan",
            "-input=false",
            "-lock-timeout=30s",
            "-target=" + TARGET,
            "-out=" + str(PRIVATE / "registry-reader.tfplan"),
        ],
    ]
    for index, args in enumerate(commands):
        path = PRIVATE / f"command-{index}.log"
        result = subprocess.run(
            [TERRAFORM, "-chdir=" + str(STACK), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        path.write_text(result.stdout + result.stderr)
        path.chmod(0o600)
        private_json(
            "latest-command.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "index": index,
                "verb": args[0],
                "exit": result.returncode,
                "apply_executed": False,
            },
        )
        if result.returncode:
            raise RuntimeError(
                "Planning command failed; inspect private log " + str(path)
            )
        if args[0] == "workspace":
            assert result.stdout.strip() == "default"
    binary = PRIVATE / "registry-reader.tfplan"
    binary.chmod(0o600)
    raw = subprocess.check_output(
        [TERRAFORM, "-chdir=" + str(STACK), "show", "-json", str(binary)],
        env=env,
        timeout=120,
    )
    plan = json.loads(raw)
    changed = [
        r
        for r in plan.get("resource_changes", [])
        if r["mode"] == "managed" and r["change"]["actions"] != ["no-op"]
    ]
    summary = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "source_merge": MERGE,
        "project": "qtr-jarvis-stage",
        "backend_bucket": values["JARVIS_TFSTATE_BUCKET"],
        "backend_prefix": "environments/stage",
        "target": TARGET,
        "plan_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "managed_changes": [
            {"address": r["address"], "actions": r["change"]["actions"]}
            for r in changed
        ],
        "apply_executed": False,
        "live_iam_apply_approval": "pending",
        "sensitive_plan_contents": "retained privately; never publish raw plan/state",
    }
    private_json("plan-scope-summary.json", summary)
    assert (
        len(changed) == 1
        and changed[0]["address"] == TARGET
        and changed[0]["change"]["actions"] == ["create"]
    ), "Plan includes unreviewed changes; do not apply"
    after = changed[0]["change"]["after"]
    assert all(after.get(k) == v for k, v in EXPECTED.items()), (
        "IAM scope differs from the exact staged reader"
    )
    assert not after.get("condition"), (
        "Unexpected conditional IAM binding; review required"
    )
    summary["exact_binding"] = EXPECTED
    summary["scope_validation"] = "pass: one addition, zero updates or destroys"
    summary["partial_targeted_plan"] = True
    private_json("plan-scope-summary.json", summary)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
