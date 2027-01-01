"""Read-only fresh original/prior/new-namespace guard; no mutation interface."""

import hashlib
import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import diagnostic_policy as policy


def observe(p, ledger, *, observe_inflight=False):
    policy.validate(p)
    for path, expected in p["borrowed_read_asset_sha256"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen read guard asset differs")
    original_root = Path(p["source_baseline_directory"])
    sys.path.insert(0, str(original_root))
    sys.path.insert(0, "/Users/josh/jarvis-maintenance-publication-retry-20270101")
    previous = importlib.import_module("cleanup_observer")
    reader_module = importlib.import_module("readonly_originals")
    for module in [
        previous,
        reader_module,
        importlib.import_module("rehearsal_policy"),
        importlib.import_module("original_guard"),
    ]:
        if str(Path(module.__file__).resolve()) not in p["borrowed_read_asset_sha256"]:
            raise ValueError("Read guard imported an unexpected source")
    baseline = json.loads((original_root / "plan-private.json").read_text())
    failure = json.loads((original_root / "FIRST-REQUIRED-FAILURE.json").read_text())
    prior = previous.observe(baseline, failure)
    if not prior["acceptable_observed_state"] or prior["helper_operations"].get(
        "items"
    ):
        raise ValueError(
            "Prior unknown helper/resource acceptance must be reconciled before new forward work"
        )
    reader = reader_module.Reader()
    names = policy.ids(p)
    compute = "compute/v1/projects/" + p["project"]
    zonal = compute + "/zones/" + p["zone"]
    targets = []
    for kind, collection in [("vm", "instances"), ("disk", "disks")]:
        targets.extend(
            (
                kind + "/" + name,
                "compute.googleapis.com",
                zonal + "/" + collection + "/" + name,
            )
            for name in names["vms"].values()
        )
    targets.extend(
        (
            "firewall/" + p["prefix"] + suffix,
            "compute.googleapis.com",
            compute + "/global/firewalls/" + p["prefix"] + suffix,
        )
        for suffix in ["-allow-google", "-deny-egress"]
    )
    targets.append(
        (
            "sa/" + names["sa"],
            "iam.googleapis.com",
            "v1/projects/" + p["project"] + "/serviceAccounts/" + names["sa"],
        )
    )
    states = {}
    unowned = []
    for label, host, path in targets:
        value = reader.get(host, path, optional=True)
        states[label] = value
        if value is not None:
            identifier = str(
                value.get("uniqueId" if label.startswith("sa/") else "id", "")
            )
            if (
                identifier
                in p["protected_original_vm_ids"] + p["protected_original_disk_ids"]
            ):
                raise ValueError("Original ID appeared in diagnostic namespace")
            if not identifier or ledger.get(label) != identifier:
                unowned.append(label)
                if observe_inflight:
                    continue
                raise ValueError(
                    "Namespace is occupied without exact new task ownership: " + label
                )
    pending = []
    own_operations = []
    phase_path = Path(__file__).parent / "phase-intent.json"
    if phase_path.exists():
        phase = json.loads(phase_path.read_text())
        if phase["plan_sha256"] != policy.sha(p):
            raise ValueError("Existing phase belongs to a different plan")
        request_ids = set()
        for intent_path in (Path(__file__).parent / "transactions").glob(
            "*/intent.json"
        ):
            intent = json.loads(intent_path.read_text())
            if intent.get("request_id"):
                request_ids.add(intent["request_id"])
        for collection in [zonal + "/operations", compute + "/global/operations"]:
            response = reader.get(
                "compute.googleapis.com",
                collection,
                query={
                    "filter": 'insertTime >= "' + phase["started_at"] + '"',
                    "maxResults": 500,
                },
            )
            if response.get("nextPageToken"):
                raise ValueError("Operation inventory is incomplete")
            owned = [
                v
                for v in response.get("items", [])
                if v.get("clientOperationId") in request_ids
            ]
            own_operations.extend(owned)
            pending.extend(v["name"] for v in owned if v.get("status") != "DONE")
        if pending and not observe_inflight:
            raise ValueError("Owned operation is still pending")
    return {
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "complete": True,
        "fresh_originals_and_old_namespace_guard_passed": not unowned and not pending,
        "unowned_new_namespace": unowned,
        "pending_owned_operations": pending,
        "owned_operations": own_operations,
        "prior": prior,
        "new_namespace": states,
        "ledger": ledger,
        "mutations": 0,
        "prior_acceptance_unresolved": True,
    }
