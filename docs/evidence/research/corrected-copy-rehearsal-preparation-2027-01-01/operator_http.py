"""One manually admitted HTTP transaction; no step selection or sequencing."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

import rehearsal_policy as policy
from rpc_timeouts import timeout_for

from scripts.maintenance_cloud_io import MAX_BYTES, NoRedirect, PrivateTrace, canonical

HOSTS = {
    "compute.googleapis.com",
    "run.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudresourcemanager.googleapis.com",
}


def token(gcloud):
    return subprocess.check_output(
        [gcloud, "auth", "print-access-token"], text=True, timeout=30
    ).strip()


def send(plan, request, admission, *, evidence, request_id=None, opener=None, bearer=None):
    """Send exactly once after a frozen compiler admission; never replay writes."""
    policy.validate(plan)
    admission, evidence = Path(admission), Path(evidence)
    allowed = {"host", "path", "method", "data", "query"}
    if (
        set(request) - allowed
        or request["host"] not in HOSTS
        or not re.fullmatch(r"[A-Za-z0-9_./:@%+-]+", request["path"])
        or request["path"].startswith("/")
        or ".." in request["path"].split("/")
        or request["method"] not in {"GET", "POST", "PUT", "DELETE"}
    ):
        raise ValueError("Canonical manually admitted endpoint required")
    if admission.is_symlink() or not admission.is_file():
        raise ValueError("Real one-use admission file required")
    recorded = json.loads(admission.read_text())
    if recorded["plan_sha256"] != policy.sha(plan) or recorded["request_sha256"] != policy.sha(
        request
    ):
        raise ValueError("Request differs from its exact admission")
    query = dict(request.get("query", {}))
    if request["host"] == "compute.googleapis.com" and request["method"] != "GET":
        if (
            not request_id
            or str(uuid.UUID(request_id)) != request_id
            or uuid.UUID(request_id).int == 0
        ):
            raise ValueError("Recorded UUID requestId required for Compute mutations")
        # IAM policy CAS uses its fresh etag, not the Compute operation
        # requestId query parameter. Retain the UUID in the local transaction.
        if not request["path"].endswith("/setIamPolicy"):
            query["requestId"] = request_id
    raw = canonical(request["data"]) if "data" in request else None
    if raw is not None and len(raw) > MAX_BYTES:
        raise ValueError("Request exceeds bounded body")
    credential = token(plan["gcloud"]) if bearer is None else bearer
    if not credential or any(c.isspace() for c in credential):
        raise ValueError("Existing bounded bearer required")
    # Exclusive evidence directory is also the dispatch intent. A second call
    # cannot issue even a second identical HTTP write.
    evidence.mkdir(mode=0o700, exist_ok=False)
    compute_scope = None
    if (
        request["host"] == "compute.googleapis.com"
        and request["method"] != "GET"
        and not request["path"].endswith("/setIamPolicy")
    ):
        if request["path"].startswith(policy.COMPUTE + "/"):
            compute_scope = "zonal"
        elif request["path"].startswith("compute/v1/projects/" + policy.PROJECT + "/global/"):
            compute_scope = "global"
        else:
            raise ValueError("Reviewed Compute operation scope required")
        with (evidence / "compute-intent.json").open("x") as stream:
            json.dump({"scope": compute_scope, "request_id": request_id}, stream)
    trace = PrivateTrace(evidence)
    number = trace.begin(request["host"], request["path"], request["method"], query, raw)
    url = "https://" + request["host"] + "/" + request["path"]
    if query:
        url += "?" + urlencode(query)
    req = Request(
        url,
        data=raw,
        method=request["method"],
        headers={
            "Authorization": "Bearer " + credential,
            "Content-Type": "application/json",
        },
    )
    transport = opener if opener is not None else build_opener(NoRedirect())
    started = time.monotonic()
    try:
        with transport.open(req, timeout=timeout_for(request, plan)) as response:
            status = getattr(response, "status", 200)
            body = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        trace.finish(number, error.code, error.read(MAX_BYTES + 1), credential)
        raise RuntimeError(f"HTTP{error.code}; reconcile reads only; no replay") from None
    except (OSError, ValueError, RuntimeError) as error:
        trace.finish(number, type(error).__name__, b"", credential, failure="transport_error")
        raise RuntimeError("Unknown acceptance; reconcile reads only; no replay") from None
    trace.finish(number, status, body, credential)
    result = {
        "elapsed_seconds": time.monotonic() - started,
        "status": status,
        "request_sha256": policy.sha(request),
        "request_id": request_id,
        "response_sha256": hashlib.sha256(body).hexdigest(),
        "automatic_retry": False,
    }
    trace.write("transaction.json", result)
    if not 200 <= status < 300 or len(body) > MAX_BYTES:
        raise RuntimeError("Response outside admitted bounds; no replay")
    if credential.encode() in body:
        raise RuntimeError("Unexpected credential in response; only redacted trace retained")
    value = json.loads(body) if body else {}
    trace.write("parsed-response.json", value)
    if compute_scope is not None:
        if value.get("clientOperationId") != request_id:
            raise ValueError("Compute acknowledgement requestId differs; stop forward work")
        trace.write("compute-operation.json", value)
    return value
