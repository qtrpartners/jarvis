"""Capture fresh admission evidence; GET and public price reads only."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import rehearsal_policy as policy
from operator_reads import fresh_originals

from scripts.maintenance_operation_inventory import reconcile

ROOT = Path(__file__).resolve().parent


def save(name, value):
    path = ROOT / name
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    path.chmod(0o600)


def namespace(reader, p):
    ids = policy.identity(p)
    compute = "compute/v1/projects/qtr-jarvis-prod"
    zonal = compute + "/zones/us-central1-a"
    targets = {}
    for kind, collection, names in [
        ("vm", "instances", list(ids["vms"].values())),
        (
            "disk",
            "disks",
            list(ids["disks"].values()) + [ids["vms"][r] for r in ["helper", "watch"]],
        ),
    ]:
        for name in names:
            targets[kind + "/" + name] = (
                "compute.googleapis.com",
                zonal + "/" + collection + "/" + name,
            )
    for role, name in ids["sas"].items():
        targets["sa/" + role] = (
            "iam.googleapis.com",
            "v1/projects/qtr-jarvis-prod/serviceAccounts/" + name,
        )
    for role, name in ids["roles"].items():
        targets["role/" + role] = ("iam.googleapis.com", "v1/" + name)
    for suffix in ["-allow-google", "-deny-egress"]:
        targets["firewall/" + suffix] = (
            "compute.googleapis.com",
            compute + "/global/firewalls/" + p["prefix"] + suffix,
        )
    targets["bucket"] = ("storage.googleapis.com", "storage/v1/b/" + ids["bucket"])
    targets["job"] = ("run.googleapis.com", "v2/" + ids["job"])
    if len(targets) != 23:
        raise ValueError("All 23 task endpoints required")
    return {name: reader.get(host, path, optional=True) for name, (host, path) in targets.items()}


def main():
    os.umask(0o077)
    p = json.loads((ROOT / "plan-draft-private.json").read_text())
    reader, originals = fresh_originals(p)
    save("fresh-originals-private.json", originals)
    new = namespace(reader, p)
    save("fresh-namespace-private.json", new)
    if any(value is not None for value in new.values()):
        raise ValueError("Fresh namespace collision")
    parent = json.loads(
        Path(
            "/Users/josh/jarvis-maintenance-original-rehearsal-20270101/plan-private.json"
        ).read_text()
    )
    previous = namespace(reader, parent)
    recent_parent = json.loads(
        Path(
            "/Users/josh/jarvis-maintenance-corrected-rehearsal-20270101/plan-private.json"
        ).read_text()
    )
    recent = namespace(reader, recent_parent)
    previous.update({"recent/" + key: value for key, value in recent.items()})
    last_parent = json.loads(
        Path("/Users/josh/jarvis-rehearsal-prerequisites-20270101/plan-private.json").read_text()
    )
    last = namespace(reader, last_parent)
    previous.update({"last/" + key: value for key, value in last.items()})
    closed = json.loads(
        Path("/Users/josh/jarvis-rehearsal-prerequisites-20270101/PHASE-CLOSED.json").read_text()
    )
    if not closed.get("cleanup_passed"):
        raise ValueError("Acknowledged-account predecessor cleanup not complete")
    image_parent = json.loads(
        Path(
            "/Users/josh/jarvis-rehearsal-account-readiness-20270101/plan-private.json"
        ).read_text()
    )
    previous.update(
        {"image/" + key: value for key, value in namespace(reader, image_parent).items()}
    )
    image_closed = json.loads(
        Path(
            "/Users/josh/jarvis-rehearsal-account-readiness-20270101/PHASE-CLOSED.json"
        ).read_text()
    )
    if not image_closed.get("cleanup_passed"):
        raise ValueError("Image-store predecessor cleanup incomplete")
    save("prior-namespace-private.json", previous)
    if any(
        value is not None
        and not (
            (name.startswith(("role/", "recent/role/", "last/role/", "image/role/")))
            and value.get("deleted") is True
        )
        for name, value in previous.items()
    ):
        raise ValueError("Prior namespace has observed residue")
    old = json.loads(
        Path(
            "/Users/josh/jarvis-maintenance-transport-diagnostic-20270101/corrected-operation-reader-live-private.json"
        ).read_text()
    )
    seen, known = set(), []
    for operation in old["operations"]:
        if operation["selfLink"] in seen:
            continue
        seen.add(operation["selfLink"])
        known.append(
            {
                "scope": "zonal" if operation.get("zone") else "global",
                "operation": operation,
            }
        )
    unknown = [
        {"scope": "zonal", "request_id": value} for value in old["unknown_acceptance_request_ids"]
    ]
    for receipt in Path(
        "/Users/josh/jarvis-maintenance-corrected-rehearsal-20270101/operator-transactions"
    ).glob("*/compute-operation.json"):
        operation = json.loads(receipt.read_text())
        if operation["selfLink"] not in seen:
            seen.add(operation["selfLink"])
            intent = json.loads(receipt.with_name("compute-intent.json").read_text())
            known.append({"scope": intent["scope"], "operation": operation})
    for receipt in Path(
        "/Users/josh/jarvis-rehearsal-account-readiness-20270101/operator-transactions"
    ).glob("*/compute-operation.json"):
        operation = json.loads(receipt.read_text())
        if operation["selfLink"] not in seen:
            seen.add(operation["selfLink"])
            intent = json.loads(receipt.with_name("compute-intent.json").read_text())
            known.append({"scope": intent["scope"], "operation": operation})
    historical = reconcile(reader, known, unknown)
    save("prior-operations-private.json", historical)
    if historical["pending"] or historical["errors"]:
        raise ValueError("Prior known operation not done/error-free")
    project = reader.get(
        "compute.googleapis.com",
        "compute/v1/projects/qtr-jarvis-prod",
        "id,name,quotas",
    )
    region = reader.get(
        "compute.googleapis.com",
        "compute/v1/projects/qtr-jarvis-prod/regions/us-central1",
        "id,name,status,quotas",
    )
    save("fresh-project-quota-private.json", project)
    save("fresh-region-quota-private.json", region)
    manifest = reader.get(
        "artifactregistry.googleapis.com",
        "v1/projects/qtr-jarvis-prod/locations/us-central1/repositories/research/dockerImages/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d",
    )
    save("fresh-production-image-private.json", manifest)
    if not manifest["name"].endswith(
        "/dockerImages/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d"
    ):
        raise ValueError("Exact published image required")
    summary = {
        "at": datetime.now(UTC).isoformat(),
        "originals_unchanged_contained": True,
        "new_namespace_absent_endpoints": 23,
        "prior_namespace_observed_clean": True,
        "prior_exact_operations": len(known),
        "prior_unknown_acceptance_requests": len(historical["unknown_acceptance_request_ids"]),
        "published_image_present": True,
        "cloud_mutations": 0,
        "start_authorized": False,
    }
    save("READONLY-PREFLIGHT.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
