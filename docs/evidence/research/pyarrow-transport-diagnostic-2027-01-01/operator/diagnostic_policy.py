"""Pure one-phase diagnostic request compiler; no cloud calls or sequencing."""

import hashlib
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path


def sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def epoch(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate(p):
    parent_path = Path(p["source_baseline_directory"]) / "plan-private.json"
    parent = json.loads(parent_path.read_text())
    if sha(
        parent
    ) != "74ab02322a141ac59fcdfa037eeb84ec3da17ab5d7ade4cbbc385d302fd59632" or p[
        "source_baseline_plan_sha256"
    ] != sha(parent):
        raise ValueError("Exact approved parent baseline required")
    for key in [
        "network",
        "subnetwork",
        "iap_tags",
        "protected_original_vm_ids",
        "protected_original_disk_ids",
        "gcloud",
    ]:
        if p[key] != parent[key]:
            raise ValueError("Frozen parent geometry/identity differs: " + key)
    if p["image"] != parent["helper_image"]:
        raise ValueError("Exact clean helper image required")
    if (
        p["prior_helper_acceptance_still_unresolved"] is not True
        or p["prior_possible_VM_maximum"] != 1
    ):
        raise ValueError("Prior uncertainty must remain reserved")
    if not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", p["prefix"]):
        raise ValueError("Exact new diagnostic prefix required")
    if p["project"] != "qtr-jarvis-prod" or p["zone"] != "us-central1-a":
        raise ValueError("Frozen project/zone required")
    if p["resource_bounds"] != {
        "vms": 2,
        "vCPU": 2,
        "boot_GiB": 60,
        "keyless_SAs": 1,
        "firewalls": 2,
        "VM_insert_attempts": 2,
        "metadata_updates": 1,
        "IAM_grants": 0,
        "roles": 0,
        "buckets": 0,
        "jobs": 0,
        "SSH_authentications": 0,
        "key_registrations": 0,
        "disk_clones": 0,
        "registry_copies": 0,
        "workflow_dispatches": 0,
    }:
        raise ValueError("Diagnostic bounds changed")
    if any(
        p[k] is not False
        for k in [
            "production_deployment_authorized",
            "original_changes_authorized",
            "full_rehearsal_authorized",
            "guest_software_installation",
            "automatic_retry",
        ]
    ):
        raise ValueError("No production, full rehearsal, installs or retries")
    if (
        not p["stop_on_first_required_failure"]
        or p["provider_DELETE_seconds"] != 900
        or p["phase_seconds"] != 1800
    ):
        raise ValueError("Full provider/cleanup bounds required")
    if p["phase_cap_USD"] != "0.25" or p["global_cap_USD"] != "27.00":
        raise ValueError("Exact approved ceilings required")
    if Decimal(p["retained_prior_reservations_USD"]) != Decimal("26.5438798050"):
        raise ValueError("Prior reservations cannot be reclaimed")
    if Decimal(p["worst_with_new_reservation_USD"]) != Decimal("26.7938798050"):
        raise ValueError("Retained worst case differs")
    if p["metadata_target_bytes"] != 157547 or p["last_create_seconds"] != 480:
        raise ValueError("Exact diagnostic comparison and reserve required")
    if (
        p["start_before"] != "2027-01-01T17:00:00Z"
        or p["cleanup_before"] != "2027-01-01T17:30:00Z"
    ):
        raise ValueError("No time extension")
    if p["possible_aggregate_with_prior_unknown"] != {
        "vms": 3,
        "vCPU": 3,
        "boot_GiB": 90,
    }:
        raise ValueError("Prior uncertainty cannot be omitted")


def ids(p):
    return {
        "vms": {r: p["prefix"] + "-" + r for r in ["small", "large"]},
        "sa": p["prefix"] + "-sa@" + p["project"] + ".iam.gserviceaccount.com",
    }


def requests(p, started):
    validate(p)
    if started >= epoch(p["start_before"]) or started + timedelta(seconds=1800) > epoch(
        p["cleanup_before"]
    ):
        raise ValueError("Full diagnostic window unavailable")
    names = ids(p)
    zone = "compute/v1/projects/" + p["project"] + "/zones/" + p["zone"]
    metadata = [
        {"key": "enable-oslogin", "value": "TRUE"},
        {"key": "block-project-ssh-keys", "value": "TRUE"},
        {"key": "enable-guest-attributes", "value": "TRUE"},
        {"key": "startup-script", "value": "#!/bin/sh\nexit 0\n"},
    ]

    def vm(role):
        return {
            "name": names["vms"][role],
            "machineType": "zones/" + p["zone"] + "/machineTypes/n1-standard-1",
            "deletionProtection": False,
            "labels": {"jarvis-forward": p["prefix"].rsplit("-", 1)[1]},
            "networkInterfaces": [
                {
                    "network": p["network"],
                    "subnetwork": p["subnetwork"],
                    "stackType": "IPV4_ONLY",
                }
            ],
            "tags": {"items": p["iap_tags"]["items"] + [p["prefix"] + "-copy"]},
            "disks": [
                {
                    "boot": True,
                    "autoDelete": True,
                    "initializeParams": {
                        "diskName": names["vms"][role],
                        "diskSizeGb": 30,
                        "diskType": "zones/" + p["zone"] + "/diskTypes/pd-standard",
                        "sourceImage": p["image"]["selfLink"],
                    },
                }
            ],
            "serviceAccounts": [
                {
                    "email": names["sa"],
                    "scopes": ["https://www.googleapis.com/auth/cloud-platform"],
                }
            ],
            "scheduling": {
                "automaticRestart": False,
                "instanceTerminationAction": "DELETE",
                "terminationTime": (started + timedelta(seconds=900)).isoformat(
                    timespec="microseconds"
                ),
            },
            "metadata": {"items": json.loads(json.dumps(metadata))},
        }

    small, large = vm("small"), vm("large")
    base_bytes = len(json.dumps(large, sort_keys=True, separators=(",", ":")).encode())
    padding = p["metadata_target_bytes"] - base_bytes - 3
    if padding <= 0:
        raise ValueError("Comparison payload invalid")
    large["metadata"]["items"][-1]["value"] += "#" + "X" * padding + "\n"
    if (
        len(json.dumps(large, sort_keys=True, separators=(",", ":")).encode())
        != p["metadata_target_bytes"]
    ):
        raise ValueError("Exact wire size required")
    result = {
        "create-SA": {
            "host": "iam.googleapis.com",
            "path": "v1/projects/" + p["project"] + "/serviceAccounts",
            "method": "POST",
            "data": {
                "accountId": names["sa"].split("@")[0],
                "serviceAccount": {"displayName": p["prefix"] + " transport only"},
            },
        },
        "create-small": {
            "host": "compute.googleapis.com",
            "path": zone + "/instances",
            "method": "POST",
            "data": small,
        },
        "create-large": {
            "host": "compute.googleapis.com",
            "path": zone + "/instances",
            "method": "POST",
            "data": large,
        },
    }
    common = {
        "network": p["network"],
        "direction": "EGRESS",
        "targetTags": [p["prefix"] + "-copy"],
        "disabled": False,
    }
    firewall_rules = [
        {
            **common,
            "name": p["prefix"] + "-allow-google",
            "priority": 800,
            "destinationRanges": ["199.36.153.4/30"],
            "allowed": [{"IPProtocol": "tcp", "ports": ["443"]}],
        },
        {
            **common,
            "name": p["prefix"] + "-deny-egress",
            "priority": 900,
            "destinationRanges": ["0.0.0.0/0"],
            "denied": [{"IPProtocol": "all"}],
        },
    ]
    for body in firewall_rules:
        name = body["name"]
        result["firewall-" + name] = {
            "host": "compute.googleapis.com",
            "path": "compute/v1/projects/" + p["project"] + "/global/firewalls",
            "method": "POST",
            "data": body,
        }
    return result


def metadata_request(p, vm, large_metadata, ledger, started):
    validate(p)
    if (
        vm["name"] != ids(p)["vms"]["small"]
        or ledger.get("vm/" + vm["name"]) != str(vm["id"])
        or str(vm["id"]) in p["protected_original_vm_ids"]
        or not vm["metadata"].get("fingerprint")
    ):
        raise ValueError(
            "Only positively owned small diagnostic VM may change metadata"
        )
    if large_metadata != requests(p, started)["create-large"]["data"]["metadata"]:
        raise ValueError("Only inert no-op/comment payload permitted")
    return {
        "host": "compute.googleapis.com",
        "path": "compute/v1/projects/"
        + p["project"]
        + "/zones/"
        + p["zone"]
        + "/instances/"
        + vm["name"]
        + "/setMetadata",
        "method": "POST",
        "data": {
            "fingerprint": vm["metadata"]["fingerprint"],
            "items": large_metadata["items"],
        },
    }


def cleanup_request(p, kind, value, ledger):
    """Compile one DELETE only for a positively recorded new owned resource."""
    validate(p)
    names = ids(p)
    name = value.get("name", "").rsplit("/", 1)[-1]
    expected = {
        "vm": set(names["vms"].values()),
        "disk": set(names["vms"].values()),
        "firewall": {p["prefix"] + "-allow-google", p["prefix"] + "-deny-egress"},
        "sa": {names["sa"]},
    }
    identifier = str(value.get("uniqueId" if kind == "sa" else "id", ""))
    if kind == "sa":
        name = value.get("email", "")
    if (
        kind not in expected
        or name not in expected[kind]
        or not identifier
        or ledger.get(kind + "/" + name) != identifier
    ):
        raise ValueError("Positive new task identity required for cleanup")
    if identifier in p["protected_original_vm_ids"] + p["protected_original_disk_ids"]:
        raise ValueError("Original resources are protected")
    if kind == "disk" and value.get("users"):
        raise ValueError("Attached disk cannot be deleted")
    if kind == "sa":
        return {
            "host": "iam.googleapis.com",
            "path": "v1/projects/" + p["project"] + "/serviceAccounts/" + name,
            "method": "DELETE",
        }
    scope = (
        "global/firewalls"
        if kind == "firewall"
        else "zones/" + p["zone"] + "/" + ("instances" if kind == "vm" else "disks")
    )
    return {
        "host": "compute.googleapis.com",
        "path": "compute/v1/projects/" + p["project"] + "/" + scope + "/" + name,
        "method": "DELETE",
    }


def verify_frozen(p):
    validate(p)
    root = Path(__file__).parent
    for filename, expected in p["asset_sha256"].items():
        if (
            Path(filename).name != filename
            or hashlib.sha256((root / filename).read_bytes()).hexdigest() != expected
        ):
            raise ValueError("Frozen diagnostic asset differs")
    approval = json.loads((root / "approval.json").read_text())
    if approval.get("approved") is not True or approval.get("plan_sha256") != sha(p):
        raise ValueError("Fresh exact-plan owner approval required")


def verify_admission(p, request, recorded, now):
    verify_frozen(p)
    root = Path(__file__).parent
    phase = json.loads((root / "phase-intent.json").read_text())
    if (
        phase.get("plan_sha256") != sha(p)
        or phase.get("started_at") != recorded["phase_started_at"]
    ):
        raise ValueError("One recorded approved phase required")
    if recorded.get("diagnostic_plan_sha256") != sha(p) or recorded.get(
        "request_sha256"
    ) != sha(request):
        raise ValueError("Exact admitted request required")
    started = epoch(recorded["phase_started_at"])
    if (
        now < started
        or now >= started + timedelta(seconds=p["phase_seconds"])
        or now >= epoch(p["cleanup_before"])
    ):
        raise ValueError("Diagnostic phase window exhausted")
    if request["method"] == "DELETE":
        allowed = cleanup_request(
            p,
            recorded["cleanup_kind"],
            recorded["resource_observation"],
            recorded["ledger"],
        )
    else:
        if (root / "FORWARD-FAILURE.json").exists():
            raise ValueError("First required failure prohibits further forward work")
        if now >= started + timedelta(seconds=p["last_create_seconds"]):
            raise ValueError("Forward request window exhausted")
        if recorded.get("fresh_originals_and_old_namespace_guard_passed") is not True:
            raise ValueError("Fresh original/old namespace guard required")
        guard_path = Path(recorded["guard_receipt"])
        if (
            guard_path.parent.resolve() != root.resolve()
            or not guard_path.name.startswith("guard-")
        ):
            raise ValueError("Task-private guard receipt required")
        guard = json.loads(guard_path.read_text())
        if (
            not guard.get("complete")
            or guard.get("fresh_originals_and_old_namespace_guard_passed") is not True
            or guard.get("completed_at") != recorded["guard_completed_at"]
            or guard.get("ledger") != recorded.get("ledger")
            or guard.get("prior", {}).get("residue")
            or guard.get("prior", {}).get("acceptable_observed_state") is not True
        ):
            raise ValueError("Complete unchanged-source/prior-cleanup receipt required")
        if not 0 <= (now - epoch(recorded["guard_completed_at"])).total_seconds() <= 60:
            raise ValueError("Admission observation is stale")
        if recorded["action"] == "set-large-metadata":
            allowed = metadata_request(
                p,
                recorded["resource_observation"],
                requests(p, started)["create-large"]["data"]["metadata"],
                recorded["ledger"],
                started,
            )
        else:
            allowed = requests(p, started)[recorded["action"]]
    if allowed != request:
        raise ValueError("Request differs from exact scoped compiler")
