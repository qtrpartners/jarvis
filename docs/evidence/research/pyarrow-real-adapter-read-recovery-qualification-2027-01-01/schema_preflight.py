"""Non-persisting exact CreateJob schema admission, never a resource creation.

HTTP acceptance is distinct from runtime/permission qualification. A returned dry
run operation is read to terminal or confirmed ephemeral; job absence is mandatory.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import lease_policy as policy

ROOT = Path(__file__).resolve().parent
SOURCE = Path("/Users/josh/Projects/jarvis-maintenance-cloud-adapter-20261231")


def render(p):
    started = datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
    request = copy.deepcopy(policy.create_requests(p, started)["create-job"])
    if "name" in request["data"]:
        raise ValueError("CreateJob body.name is rejected by the real API")
    if request["query"] != {"jobId": p["prefix"]}:
        raise ValueError("Exact closed jobId required")
    request["query"]["validateOnly"] = "true"
    return request


def request_sha(p):
    request = render(p)
    request["query"].pop("validateOnly")
    return policy.sha(request)


def check(p, api, *, clock=time.monotonic, sleep=time.sleep):
    request = render(p)
    assert request["query"]["validateOnly"] == "true"
    result = api.request(
        request["host"],
        request["path"],
        method="POST",
        data=request["data"],
        query=request["query"],
    )
    if result.get("error"):
        raise RuntimeError("ValidateOnly response contains an error")
    expected = policy.identities(p)["job"]
    target = result.get("metadata", {}).get("name")
    if target is not None and target != expected:
        raise ValueError("Foreign validation metadata target")
    operation = result
    ephemeral = False
    if result.get("name"):
        parent = "projects/" + policy.PROJECT + "/locations/" + policy.REGION + "/operations/"
        if not result["name"].startswith(parent):
            raise ValueError("Foreign validation operation")
        deadline = clock() + 60
        while True:
            operation = api.request("run.googleapis.com", "v2/" + result["name"], optional=True)
            if operation is None:
                ephemeral = True
                break
            if operation.get("error"):
                raise RuntimeError("ValidateOnly operation failed")
            if operation.get("done") is True:
                break
            if clock() >= deadline:
                raise TimeoutError("Validation outcome unresolved")
            sleep(5)
    elif result.get("done") is not True:
        raise ValueError("Validation operation outcome unresolved")
    job = api.request(
        "run.googleapis.com", "v2/" + expected, query={"fields": "name,uid"}, optional=True
    )
    if job is not None:
        raise ValueError("Validation must leave the job absent")
    return {
        "observed_at": datetime.now(UTC).isoformat(),
        "accepted": True,
        "validateOnly": True,
        "job_absent": True,
        "request_sha256": request_sha(p),
        "operation_ephemeral": ephemeral,
        "operation_terminal": bool(operation and operation.get("done")),
        "source_head": p["source_head"],
        "runtime_or_IAM_qualified": False,
        "resource_creation_requested": False,
    }


def collect():
    os.umask(0o077)
    p = json.loads((ROOT / "plan-private.json").read_text())
    policy.validate_plan(p)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip()
    if head != p["source_head"]:
        raise ValueError("Frozen source differs")
    sys.path.insert(0, str(SOURCE))
    from scripts.maintenance_cloud_io import GoogleJSON

    evidence = Path(tempfile.mkdtemp(prefix="schema-provider-", dir=ROOT))
    evidence.chmod(0o700)
    result = check(p, GoogleJSON(p["operator_auth"]["gcloud"], evidence=evidence))
    path = ROOT / "schema-preflight-result.json"
    path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    path.chmod(0o600)
    return result


if __name__ == "__main__":
    print(json.dumps(collect()))
