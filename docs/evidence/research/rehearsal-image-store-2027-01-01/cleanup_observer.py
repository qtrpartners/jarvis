"""Independent local read-only cleanup observations; no mutation capability."""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError

import readonly_originals
import rehearsal_policy as policy

from scripts.maintenance_operation_inventory import (
    reconcile_journal,
    reconcile_runtime_traces,
)

ROOT = Path("/Users/josh/jarvis-rehearsal-image-store-20270101")
OUT = ROOT / "final-cleanup-observer"


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n")


def bindings(value):
    return {
        json.dumps(
            {
                "role": b["role"],
                "members": sorted(b["members"]),
                "condition": b.get("condition") or None,
            },
            sort_keys=True,
        )
        for b in value.get("bindings", [])
    }


def observe(p, failure=None):
    reader = readonly_originals.Reader()
    originals = reader.original_state()
    source = p["source_disks"]["notebook-data"]
    data = reader.get(
        "compute.googleapis.com",
        policy.COMPUTE + "/disks/" + source["name"],
        "name,id,status,sizeGb,type,users,diskEncryptionKey",
    )
    if any(data.get(k) != source.get(k) for k in ["name", "id", "sizeGb", "type", "users"]):
        raise ValueError("Original data identity/attachment changed")
    if data.get("status") != "READY" or data.get("diskEncryptionKey"):
        raise ValueError("Original data state changed")
    ids = policy.identity(p)
    targets = [
        ("vm/" + slot, "compute.googleapis.com", policy.COMPUTE + "/instances/" + name)
        for slot, name in ids["vms"].items()
    ]
    targets += [
        ("disk/" + name, "compute.googleapis.com", policy.COMPUTE + "/disks/" + name)
        for name in list(ids["disks"].values()) + [ids["vms"][s] for s in ["helper", "watch"]]
    ]
    targets += [
        (
            "sa/" + s,
            "iam.googleapis.com",
            "v1/projects/" + policy.PROJECT + "/serviceAccounts/" + e,
        )
        for s, e in ids["sas"].items()
    ]
    targets += [("role/" + s, "iam.googleapis.com", "v1/" + n) for s, n in ids["roles"].items()]
    targets += [
        (
            "firewall/" + suffix,
            "compute.googleapis.com",
            "compute/v1/projects/" + policy.PROJECT + "/global/firewalls/" + p["prefix"] + suffix,
        )
        for suffix in ["-allow-google", "-deny-egress"]
    ]
    targets += [
        ("bucket", "storage.googleapis.com", "storage/v1/b/" + ids["bucket"]),
        ("job", "run.googleapis.com", "v2/" + ids["job"]),
    ]
    if len(targets) != 23:
        raise ValueError("Complete exact namespace required")
    states = {label: reader.get(host, path, optional=True) for label, host, path in targets}
    residue = [
        label
        for label, v in states.items()
        if v is not None and not (label.startswith("role/") and v.get("deleted") is True)
    ]
    project = json.loads(
        subprocess.check_output(
            [
                p["gcloud"],
                "projects",
                "get-iam-policy",
                policy.PROJECT,
                "--format=json",
            ],
            timeout=45,
        )
    )
    repository = reader.get(
        "artifactregistry.googleapis.com",
        "v1/projects/"
        + policy.PROJECT
        + "/locations/"
        + policy.REGION
        + "/repositories/research:getIamPolicy",
        query={"options.requestedPolicyVersion": 3},
    )
    for resource, value in [("project", project), ("repository", repository)]:
        for binding in value.get("bindings", []):
            if binding["role"] in ids["roles"].values() or any(
                email in member for member in binding["members"] for email in ids["sas"].values()
            ):
                residue.append("IAM/" + resource)
    prepared = ROOT
    for resource, value in [("project", project), ("repository", repository)]:
        before = json.loads(
            (
                prepared
                / (
                    "prephase-project-IAM-private.json"
                    if resource == "project"
                    else "prephase-repository-IAM-private.json"
                )
            ).read_text()
        )
        if not bindings(before).issubset(bindings(value)):
            raise ValueError("Preexisting IAM bindings not preserved")
    profile = json.loads(
        subprocess.check_output(
            [
                p["gcloud"],
                "compute",
                "os-login",
                "describe-profile",
                "--project=" + policy.PROJECT,
                "--format=json",
            ],
            timeout=30,
        )
    )
    pair = p["public_key"].split()[:2]
    registered = any(
        v.get("key", "").split()[:2] == pair for v in profile.get("sshPublicKeys", {}).values()
    )
    if registered:
        residue.append("task_key_registered")
    key = Path(p["operator_auth"]["private_key"])
    local_present = key.exists() or Path(str(key) + ".pub").exists()
    if local_present:
        residue.append("local_task_key")
    operations = reconcile_journal(reader, ROOT / "operator-transactions")
    if not operations["complete_reconciliation"]:
        residue.append("incomplete_new_phase_operation_reconciliation")
    runtime = None
    launched = ROOT / "runtime-launched.json"
    if launched.exists():
        scope_sha256 = json.loads(launched.read_text())["scope_sha256"]
        scope = json.loads((ROOT / "scope-private.json").read_text())
        if scope.get("prefix") != p["prefix"] or policy.sha(scope) != scope_sha256:
            raise ValueError("Current disposable runtime scope required")
        runtime = reconcile_runtime_traces(reader, ROOT, scope_sha256)
        if not runtime["complete_reconciliation"]:
            residue.append("incomplete_worker_or_supervisor_operation_reconciliation")
    return {
        "completed_at": datetime.now(UTC).isoformat(),
        "complete": True,
        "acceptable_observed_state": not residue,
        "residue": residue,
        "originals": originals,
        "fourth_disk": data,
        "namespace": states,
        "project_policy": project,
        "repository_policy": repository,
        "task_key_registered": registered,
        "local_task_key_present": local_present,
        "operations": operations,
        "runtime_operations": runtime,
        "prior_helper_acceptance_unresolved": True,
        "new_phase_operations_reconciled": operations["complete_reconciliation"]
        and (runtime is None or runtime["complete_reconciliation"]),
        "supervisor_qualification": False,
    }


def main():
    os.umask(0o077)
    OUT.mkdir(mode=0o700, exist_ok=False)
    p = json.loads((ROOT / "plan-private.json").read_text())
    policy.validate(p)
    if not (ROOT / "FORWARD-CLOSED.json").is_file():
        raise ValueError("Forward work must be durably closed before final observations")
    policy.verify_assets(ROOT, p, final_cleanup=True)
    failure = None
    phase = json.loads((ROOT / "phase-intent.json").read_text())
    if phase["plan_sha256"] != policy.sha(p):
        raise ValueError("Exact phase identity required")
    started = policy.epoch(phase["started_at"])
    deadline = started + timedelta(seconds=7200)
    save(
        "observer.json",
        {
            "pid": os.getpid(),
            "mode": "independent local read-only process",
            "deadline": deadline.isoformat(),
            "mutations": 0,
            "qualification_result": "CLEANUP_ONLY; see actual rehearsal result",
        },
    )
    streak, attempt, last_complete = 0, 0, None
    while streak < 10:
        if datetime.now(UTC) >= deadline:
            raise TimeoutError("Cleanup observation window exhausted")
        if last_complete is not None:
            while time.monotonic() - last_complete < 60:
                time.sleep(min(1, max(0, 60 - (time.monotonic() - last_complete))))
        attempt += 1
        try:
            value = observe(p, failure)
        except (
            HTTPError,
            URLError,
            TimeoutError,
            subprocess.TimeoutExpired,
            OSError,
        ) as error:
            status = getattr(error, "code", None)
            save(
                f"read-gap-{attempt}.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "error_type": type(error).__name__,
                    "status": status,
                    "streak_reset": True,
                },
            )
            if status is not None and status not in {429, 500, 502, 503, 504}:
                raise
            streak, last_complete = 0, time.monotonic()
            print("Read gap; complete observation interval reset", flush=True)
            continue
        save(f"sample-{attempt}.json", value)
        if not value["acceptable_observed_state"]:
            raise RuntimeError("Observed task residue; manual cleanup reconciliation required")
        if datetime.now(UTC) >= deadline:
            raise TimeoutError("Complete sample fell outside cleanup window")
        streak += 1
        last_complete = time.monotonic()
        save(
            "CURRENT.json",
            {
                "complete_consecutive_samples": streak,
                "attempts": attempt,
                "last_completed_at": value["completed_at"],
                "mutations": 0,
                "prior_helper_acceptance_unresolved": True,
            },
        )
        print(
            f"Complete cleanup observation {streak}/10 at {value['completed_at']}",
            flush=True,
        )
    save(
        "RESULT.json",
        {
            "completed_at": datetime.now(UTC).isoformat(),
            "complete_consecutive_samples": 10,
            "spacing_seconds_at_least": 60,
            "mutations": 0,
            "observed_task_residue": False,
            "prior_helper_acceptance_unresolved": True,
            "full_cleanup_certainty_claimed": False,
            "new_phase_cleanup_reconciled": value["new_phase_operations_reconciled"],
            "qualification_result": "CLEANUP_ONLY; application qualification evaluated separately",
        },
    )


if __name__ == "__main__":
    main()
