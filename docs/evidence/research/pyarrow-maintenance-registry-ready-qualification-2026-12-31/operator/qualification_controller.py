"""One-use, owner-approved dispatch controls; importing this module performs no action."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from lease_observer import APPROVED_HEAD, LEASE, run_proof, validate_merge
from recovery_dispatch_gate import verify_ready
from staging_pause import metadata

ROOT = Path("/Users/josh/jarvis-maintenance-recovery-readiness-20261231")
SOURCE = Path("/Users/josh/Projects/jarvis-maintenance-iam-plan-20261231")
MERGE = "930e52366ae4a17515d07bbf91c2f188c06c8fc3"
BASE = "repos/qtrpartners/jarvis/"
WORKFLOWS = {
    "integration": "maintenance-staging.yml",
    "recovery": "maintenance-staging-recovery.yml",
}


def save(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(value, out, indent=2)
        out.write("\n")
        temporary = Path(out.name)
    temporary.replace(path)


def gh(path, payload=None):
    args = ["gh", "api", path]
    if payload is not None:
        args += ["--method", "POST", "--input", "-"]
    p = subprocess.run(
        args,
        input=None if payload is None else json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=40,
        check=False,
    )
    if p.returncode:
        raise RuntimeError(
            "GitHub operation failed; inspect private error without repeating a dispatch: "
            + p.stderr[-1000:]
        )
    return json.loads(p.stdout) if p.stdout.strip() else None


def approval(root):
    value = json.loads((root / "owner-execution-approval.json").read_text())
    if not (
        value.get("owner") == "joshuamyers22"
        and value.get("new_execution_lease_authorized") is True
        and value.get("approved_source_head") == APPROVED_HEAD
        and value.get("actual_harness_merge_sha") == MERGE
        and LEASE.fullmatch(value.get("lease_review", ""))
        and Decimal(str(value.get("total_incremental_cap_usd", "Infinity")))
        <= Decimal("5.00")
        and datetime.now(UTC)
        < datetime.fromisoformat(value["phase_start_cutoff"].replace("Z", "+00:00"))
    ):
        raise ValueError(
            "Fresh exact-source execution approval required; source-only approval grants no start"
        )
    return value


def require_main():
    if (
        subprocess.check_output(
            ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True
        ).strip()
        != MERGE
    ):
        raise ValueError("Trusted planning checkout differs from the approved merge")
    if gh(BASE + "git/ref/heads/main")["object"]["sha"] != MERGE:
        raise ValueError("Current main drift; stop before a new phase")
    validate_merge(gh(BASE + "git/commits/" + MERGE))
    sys.path.insert(0, str(SOURCE))
    from scripts.maintenance_subject import require_complete_ci

    require_complete_ci(MERGE)


def require_registry(root, value):
    from apply_registry_reader import binding_readback
    from prepare_registry_plan import EXPECTED

    receipt = json.loads(
        (root / "iam-plan-private" / "apply-verified.json").read_text()
    )
    if not (
        receipt.get("source_merge") == MERGE
        and receipt.get("plan_sha256") == value["iam_plan_sha256"]
        and receipt.get("applied_binding") == EXPECTED
        and receipt.get("repository_readback", {}).get("expected_membership_present")
        is True
        and binding_readback()["expected_membership_present"] is True
    ):
        raise ValueError(
            "The exact reviewed registry grant is not freshly verified; no start"
        )


def require_integration(root, value):
    proof = json.loads((root / "phase-a" / "qualification-verified.json").read_text())
    cleanup = json.loads(
        (root / "phase-a" / "active-resources-absent.json").read_text()
    )
    if not (
        proof.get("trusted_qualification_validation") == "pass"
        and str(proof.get("run")) == str(value.get("integration_run"))
        and proof.get("harness") == MERGE
        and str(cleanup.get("run_id")) == str(value.get("integration_run"))
        and cleanup.get("repeated_absence_observation_window_seconds", 0) >= 180
    ):
        raise ValueError(
            "Fresh same-harness integration and independent cleanup are required"
        )


def require_paused(root, value, requested_at):
    folder = root / "phase-b"
    marker = json.loads((folder / "source-pause.json").read_text())
    if str(marker["identity"]) != str(value["source_notebook_identity"]):
        raise ValueError("Source notebook differs from the reviewed lease identity")
    heartbeat = json.loads((folder / "pause-supervisor-heartbeat.json").read_text())
    age = (requested_at - datetime.fromisoformat(heartbeat["at"])).total_seconds()
    if (
        age < 0
        or age > 15
        or heartbeat["source_pause_verified_at"] != marker["paused_verified_at"]
    ):
        raise ValueError("Pre-dispatch restoration supervisor is not freshly armed")
    os.kill(int(heartbeat["pid"]), 0)
    return verify_ready(value, marker, metadata(), requested_at)


def recent_runs(workflow):
    result = gh(BASE + "actions/workflows/" + workflow + "/runs?per_page=100")
    if result["total_count"] > len(result["workflow_runs"]):
        raise ValueError(
            "Incomplete workflow history; inspect concurrency before dispatch"
        )
    return result["workflow_runs"]


def arm_observer(root, phase, run_id):
    folder = root / ("phase-a" if phase == "integration" else "phase-b")
    with (folder / "observer.log").open("ab") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-u",
                str(root / "start_phase_observer.py"),
                phase,
                str(run_id),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    save(
        folder / "observer-session.json",
        {
            "pid": process.pid,
            "run_id": str(run_id),
            "phase": phase,
            "armed_at": datetime.now(UTC).isoformat(),
        },
    )


def dispatch(phase, root=ROOT):
    value = approval(root)
    if (
        value.get(phase + "_dispatches_allowed") != 1
        or value.get(phase + "_dispatches_used") != 0
    ):
        raise ValueError("This one-start authority is absent or consumed")
    folder = root / ("phase-a" if phase == "integration" else "phase-b")
    if not (folder / "baseline.json").is_file():
        raise ValueError("Fresh baseline required")
    if (folder / "dispatch-intent.json").exists():
        raise ValueError("No repeated dispatch after an issued intent")
    require_main()
    require_registry(root, value)
    if gh("user")["login"] != "joshuamyers22":
        raise ValueError("Named owner dispatcher required")
    before = recent_runs(WORKFLOWS[phase])
    peer = recent_runs(
        "staging-integration.yml" if phase == "integration" else "recovery-drill.yml"
    )
    if any(r["status"] != "completed" for r in before + peer):
        raise ValueError("Existing shared-concurrency work requires review")
    requested = datetime.now(UTC)
    ready = {}
    if phase == "recovery":
        require_integration(root, value)
        ready = require_paused(root, value, requested)
    intent = {
        "phase": phase,
        "head_sha": MERGE,
        "requested_at": requested.isoformat(),
        "lease_review": value["lease_review"],
        "prior_run_ids": [r["id"] for r in before],
        "dispatch_calls_allowed": 1,
        "automatic_retry": False,
        **ready,
    }
    with (folder / "dispatch-intent.json").open("x") as out:
        json.dump(intent, out, indent=2)
    value[phase + "_dispatches_used"] = 1
    save(root / "owner-execution-approval.json", value)
    try:
        gh(
            BASE + "actions/workflows/" + WORKFLOWS[phase] + "/dispatches",
            {"ref": "main", "inputs": {"lease_review": value["lease_review"]}},
        )
    except RuntimeError as error:
        save(
            folder / "dispatch-uncertainty.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "error": str(error),
                "dispatch_consumed": True,
                "repeat_forbidden": True,
            },
        )
    # Resolve a possibly accepted request using reads only. Never repeat the POST.
    for _ in range(60):
        new = [
            r
            for r in recent_runs(WORKFLOWS[phase])
            if r["id"] not in intent["prior_run_ids"]
        ]
        if new:
            if len(new) != 1:
                raise ValueError("Ambiguous new run ownership; no retry")
            candidate = new[0]
            verified = run_proof(phase, str(candidate["id"]))
            save(folder / "run.json", verified)
            value[phase + "_run"] = verified["id"]
            save(root / "owner-execution-approval.json", value)
            try:
                arm_observer(root, phase, verified["id"])
            except BaseException:
                subprocess.run(
                    [
                        "gh",
                        "run",
                        "cancel",
                        str(verified["id"]),
                        "--repo",
                        "qtrpartners/jarvis",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                raise
            return verified
        time.sleep(2)
    raise RuntimeError(
        "Dispatch consumed, outcome unresolved; inspect reads only and preserve source restoration"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=WORKFLOWS)
    parser.add_argument("--execute-approved", action="store_true", required=True)
    args = parser.parse_args()
    print(json.dumps(dispatch(args.phase)), flush=True)


if __name__ == "__main__":
    main()
