"""One explicitly selected transaction using the frozen lease compiler."""

import json
import os
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import operator_http
import operator_reads
import rehearsal_policy as policy

from scripts.maintenance_account_readiness import wait_for_account

ROOT = Path(__file__).resolve().parent
os.umask(0o077)


def load(name):
    return json.loads((ROOT / name).read_text())


def save(name, value):
    with (ROOT / name).open("x") as f:
        json.dump(value, f, indent=2)
        f.flush()
        os.fsync(f.fileno())


def ledger(kind, value):
    name = value["email"] if kind == "sa" else value["name"]
    identity = str(
        value.get("id")
        or value.get("uniqueId")
        or value.get("uid")
        or (value.get("etag") if kind == "role" else value.get("projectNumber"))
        or ""
    )
    assert identity
    current = load("resource-ledger-private.json")
    assert kind + "/" + name not in current
    current[kind + "/" + name] = identity
    policy.owned(P, kind, value, current)
    temp = ROOT / "resource-ledger-update-private.json"
    with temp.open("x") as f:
        json.dump(current, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(ROOT / "resource-ledger-private.json")


def wait_operation(reader, value):
    end = time.monotonic() + 180
    host = "compute.googleapis.com" if value.get("selfLink") else "run.googleapis.com"
    path = (
        value["selfLink"].split("www.googleapis.com/")[1]
        if value.get("selfLink")
        else "v2/" + value["name"]
    )
    while True:
        now = reader.get(host, path)
        if now.get("status") == "DONE" or now.get("done"):
            if now.get("error") or now.get("httpErrorStatusCode"):
                raise RuntimeError("Provider operation failed; exact response retained")
            return now
        if time.monotonic() >= end:
            raise TimeoutError("Exact operation completion expired")
        time.sleep(4)


P = load("plan-private.json")


def admission(step, request):
    name = step + "-intent.json"
    save(
        name,
        {
            "plan_sha256": policy.sha(P),
            "request_sha256": policy.sha(request),
            "at": datetime.now(UTC).isoformat(),
            "no_retry": True,
        },
    )
    return ROOT / name


def iam_endpoints(resource):
    ids = policy.identity(P)
    if resource == "project":
        return (
            "cloudresourcemanager.googleapis.com",
            "v1/projects/" + policy.PROJECT + ":setIamPolicy",
            None,
        )
    if resource == "repository":
        return (
            "artifactregistry.googleapis.com",
            "v1/projects/"
            + policy.PROJECT
            + "/locations/us-central1/repositories/research:setIamPolicy",
            {"options.requestedPolicyVersion": 3},
        )
    if resource == "bucket":
        return (
            "storage.googleapis.com",
            "storage/v1/b/" + ids["bucket"] + "/iam",
            {"optionsRequestedPolicyVersion": 3},
        )
    if resource == "job":
        return (
            "run.googleapis.com",
            "v2/" + ids["job"] + ":setIamPolicy",
            {"options.requestedPolicyVersion": 3},
        )
    if resource.startswith(("vm/", "disk/")):
        kind, slot = resource.split("/")
        name = ids["vms" if kind == "vm" else "disks"][slot]
        return (
            "compute.googleapis.com",
            policy.COMPUTE
            + ("/instances/" if kind == "vm" else "/disks/")
            + name
            + "/setIamPolicy",
            {"optionsRequestedPolicyVersion": 3},
        )
    raise ValueError("Unknown scoped IAM resource")


def read_iam(reader, resource):
    host, path, query = iam_endpoints(resource)
    if resource == "project":
        return json.loads(
            subprocess.check_output(
                [
                    P["gcloud"],
                    "projects",
                    "get-iam-policy",
                    policy.PROJECT,
                    "--format=json",
                ],
                timeout=45,
            )
        )
    path = path.replace(":setIamPolicy", ":getIamPolicy").replace(
        "/setIamPolicy", "/getIamPolicy"
    )
    return reader.get(host, path, query=query)


def grant(step, resource, role, member, remove=False):
    if not remove:
        assert not (ROOT / "FORWARD-CLOSED.json").exists()
        policy.verify_assets(ROOT, P)
    reader, guard = operator_reads.fresh_originals(P)
    operator_reads.require_fresh(P, guard)
    expires = load("phase-intent.json")["cleanup_before"]
    old = read_iam(reader, resource)
    changed = policy.policy_change(
        P, old, resource, role, member, expires, remove=remove
    )
    host, path, _ = iam_endpoints(resource)
    req = {
        "host": host,
        "path": path,
        "method": "PUT" if resource == "bucket" else "POST",
        "data": changed if resource == "bucket" else {"policy": changed},
    }
    operator_http.send(
        P,
        req,
        admission(step, req),
        evidence=ROOT / "operator-transactions" / step,
        request_id=str(uuid.uuid4()),
    )
    current = read_iam(reader, resource)
    target = [
        b
        for b in current.get("bindings", [])
        if b["role"] == role and member in b["members"]
    ]
    assert bool(target) != remove
    save(step + "-readback-private.json", current)
    grants = load("grant-ledger-private.json")
    if remove:
        for row in grants:
            if (row["resource"], row["role"], row["member"]) == (
                resource,
                role,
                member,
            ):
                row.update(removed=True, removed_at=datetime.now(UTC).isoformat())
    else:
        grants.append(
            {
                "resource": resource,
                "role": role,
                "member": member,
                "expires": expires,
                "removed": False,
            }
        )
    temp = ROOT / "grant-ledger-update-private.json"
    with temp.open("x") as f:
        json.dump(grants, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(ROOT / "grant-ledger-private.json")
    print(json.dumps({"step": step, "verified": True, "removed": remove}), flush=True)


def control(step, operation, slot, current, helper=None):
    reader, guard = operator_reads.fresh_originals(P)
    operator_reads.require_fresh(P, guard)
    req = policy.control_request(
        P, load("resource-ledger-private.json"), operation, slot, current, helper=helper
    )
    result = operator_http.send(
        P,
        req,
        admission(step, req),
        evidence=ROOT / "operator-transactions" / step,
        request_id=str(uuid.uuid4()),
    )
    save(step + "-response-private.json", result)
    if result.get("selfLink") or (result.get("name", "").find("/operations/") >= 0):
        save(step + "-DONE-private.json", wait_operation(reader, result))
    print(json.dumps({"step": step, "acknowledged": True}), flush=True)


def create(step):
    assert not (ROOT / "FORWARD-CLOSED.json").exists()
    policy.verify_assets(ROOT, P)
    reader, guard = operator_reads.fresh_originals(P)
    operator_reads.require_fresh(P, guard)
    start = policy.epoch(load("phase-intent.json")["started_at"])
    req = policy.requests(P, start)[step]
    admission = policy.authorize_creation(
        ROOT, P, load("approval.json"), start, step, req, datetime.now(UTC)
    )
    result = operator_http.send(
        P,
        req,
        admission,
        evidence=ROOT / "operator-transactions" / step,
        request_id=str(uuid.uuid4()),
    )
    save(step + "-response-private.json", result)
    ids = policy.identity(P)
    if step.startswith("create-sa-"):
        slot = step.removeprefix("create-sa-")
        events = []
        try:
            current = wait_for_account(
                reader.get, result, ids["sas"][slot], observe=events.append
            )
        finally:
            save(step + "-visibility-gate-private.json", events)
        assert (
            current["email"] == ids["sas"][slot]
            and current["uniqueId"] == result["uniqueId"]
            and not current.get("disabled")
        )
        ledger("sa", current)
    elif step.startswith("create-role-"):
        slot = step.removeprefix("create-role-")
        current = reader.get("iam.googleapis.com", "v1/" + ids["roles"][slot])
        assert sorted(current["includedPermissions"]) == sorted(
            policy.PERMISSIONS[slot]
        ) and not current.get("deleted")
        ledger("role", current)
    elif step == "create-bucket":
        current = reader.get("storage.googleapis.com", "storage/v1/b/" + ids["bucket"])
        assert current["name"] == ids["bucket"] and not current.get(
            "versioning", {}
        ).get("enabled")
        assert current["softDeletePolicy"]["retentionDurationSeconds"] == "0"
        assert current["iamConfiguration"]["publicAccessPrevention"] == "enforced"
        ledger("bucket", current)
    elif step == "create-job":
        save(step + "-DONE-private.json", wait_operation(reader, result))
        current = reader.get("run.googleapis.com", "v2/" + ids["job"])
        template = current["template"]["template"]
        assert (
            template["containers"][0]["image"] == P["image"]
            and template["serviceAccount"] == ids["sas"]["probe"]
        )
        assert (
            template.get("maxRetries", 0) == 0
            and template["timeout"] == "120s"
            and not template.get("vpcAccess")
        )
        assert not reader.get(
            "run.googleapis.com", "v2/" + ids["job"] + "/executions"
        ).get("executions")
        ledger("job", current)
    elif step.startswith("create-vm-"):
        slot = step.removeprefix("create-vm-")
        done = wait_operation(reader, result)
        save(step + "-DONE-private.json", done)
        current = reader.get(
            "compute.googleapis.com", policy.COMPUTE + "/instances/" + ids["vms"][slot]
        )
        assert str(done["targetId"]) == current["id"] and current["status"] == "RUNNING"
        ledger("vm", current)
        if slot in ("helper", "watch"):
            disk = reader.get(
                "compute.googleapis.com", policy.COMPUTE + "/disks/" + ids["vms"][slot]
            )
            assert disk["sourceImageId"] == P["helper_image"]["id"] and int(
                disk["sizeGb"]
            ) == (30 if slot == "helper" else 20)
            ledger("disk", disk)
            save(step + "-boot-private.json", disk)
    elif step.startswith("clone-"):
        slot = step.removeprefix("clone-")
        done = wait_operation(reader, result)
        save(step + "-DONE-private.json", done)
        current = reader.get(
            "compute.googleapis.com", policy.COMPUTE + "/disks/" + ids["disks"][slot]
        )
        original = P["source_disks"][slot]
        assert (
            str(done["targetId"]) == current["id"]
            and current["sourceDiskId"] == original["id"]
            and current["sourceDisk"] == original["selfLink"]
        )
        assert (
            current["sizeGb"] == original["sizeGb"]
            and current["type"] == original["type"]
            and not current.get("users")
        )
        ledger("disk", current)
    elif step.startswith("create-firewall-"):
        done = wait_operation(reader, result)
        save(step + "-DONE-private.json", done)
        current = reader.get(
            "compute.googleapis.com",
            "compute/v1/projects/"
            + policy.PROJECT
            + "/global/firewalls/"
            + req["data"]["name"],
        )
        assert str(done["targetId"]) == current["id"]
        for key, value in req["data"].items():
            assert current[key] == value, key
        ledger("firewall", current)
    else:
        raise ValueError("No unreviewed transaction type")
    save(step + "-readback-private.json", current)
    print(
        json.dumps(
            {"step": step, "verified": True, "at": datetime.now(UTC).isoformat()}
        ),
        flush=True,
    )


if __name__ == "__main__":
    step = sys.argv[1]
    try:
        create(step)
    except Exception as e:
        fail = {
            "step": step,
            "at": datetime.now(UTC).isoformat(),
            "error_type": type(e).__name__,
            "error": str(e),
            "forward_closed": True,
            "no_retry": True,
        }
        if not (ROOT / "FIRST-REQUIRED-FAILURE.json").exists():
            save("FIRST-REQUIRED-FAILURE.json", fail)
        if not (ROOT / "FORWARD-CLOSED.json").exists():
            save("FORWARD-CLOSED.json", fail)
        raise
