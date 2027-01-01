"""Private manual REST transport; no phase sequencing or retry authority.

Mutations require an exact frozen-guard intent and a new dispatch intent before
HTTP. IAM policy reads are the sole read-only POST. No source adapter is patched.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

import lease_policy as policy
from rpc_timeouts import timeout_for

ROOT = Path(__file__).resolve().parent
P = json.loads((ROOT / "plan-private.json").read_text())
GCLOUD = P["operator_auth"]["gcloud"]
HOSTS = {
    "iam.googleapis.com",
    "compute.googleapis.com",
    "storage.googleapis.com",
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudresourcemanager.googleapis.com",
}


class ManualError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ManualError("No authenticated redirects")


def save(name, value, *, exclusive=False):
    os.umask(0o077)
    p = ROOT / name
    with p.open("x" if exclusive else "w") as f:
        json.dump(value, f, sort_keys=True, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    p.chmod(0o600)


def load(name):
    return json.loads((ROOT / name).read_text())


def call(request, label, *, intent=None, optional=False):
    os.umask(0o077)
    host, path = request["host"], request["path"]
    method = request.get("method", "GET")
    if (
        host not in HOSTS
        or path.startswith("/")
        or ".." in path.split("/")
        or any(c in path for c in ["?", "#", "\\"])
    ):
        raise ValueError("Fixed Google endpoint required")
    reading = method == "GET" or (
        method == "POST"
        and host == "cloudresourcemanager.googleapis.com"
        and path == "v1/projects/qtr-jarvis-prod:getIamPolicy"
    )
    if not reading:
        if intent is None:
            raise ValueError("No mutation without frozen guard intent")
        proof = load(intent)
        if proof.get("request_sha256") != policy.sha(request):
            raise ValueError("Request does not match exact guard intent")
        grant = load("approval.json")
        phase = load("phase-intent.json")
        policy.validate_approval(P, grant, datetime.fromisoformat(phase["at"]))
        if phase["plan_sha256"] != policy.sha(P):
            raise ValueError("Phase scope changed")
        save(
            "dispatch-" + label + "-intent.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "guard_intent": intent,
                "request_sha256": policy.sha(request),
                "no_retry": True,
            },
            exclusive=True,
        )
    directory = ROOT / "manual-provider"
    directory.mkdir(mode=0o700, exist_ok=True)
    n = time.time_ns()
    stem = "manual-provider/" + str(n) + "-" + label
    token = subprocess.check_output(
        [GCLOUD, "auth", "print-access-token"], text=True, timeout=20
    ).strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError("Existing bearer token required")
    raw = (
        None
        if request.get("data") is None
        else json.dumps(
            request["data"], sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    )
    if raw is not None and len(raw) > 2 * 1024**2:
        raise ValueError("Bounded request required")
    url = "https://" + host + "/" + path
    if request.get("query"):
        url += "?" + urlencode(request["query"])
    save(
        stem + "-request.json",
        {"at": datetime.now(UTC).isoformat(), "request": request, "bearer_logged": False},
        exclusive=True,
    )
    req = Request(
        url,
        data=raw,
        method=method,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    started = time.monotonic()
    try:
        with build_opener(NoRedirect).open(req, timeout=timeout_for(request, P)) as response:
            body = response.read(4 * 1024**2 + 1)
            status = response.status
    except HTTPError as error:
        body = error.read(4 * 1024**2 + 1)
        status = error.code
    except Exception as error:
        save(
            stem + "-uncertain.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "elapsed_seconds": time.monotonic() - started,
                "error_type": type(error).__name__,
                "no_retry": True,
            },
            exclusive=True,
        )
        raise ManualError("Transport outcome unknown; capture retained; no retry") from None
    body = body.replace(token.encode(), b"<redacted-bearer>")
    save(
        stem + "-response.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "elapsed_seconds": time.monotonic() - started,
            "status": status,
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "body": body[: 4 * 1024**2].decode(errors="replace"),
            "truncated": len(body) > 4 * 1024**2,
        },
        exclusive=True,
    )
    if status == 404 and optional and method == "GET":
        return None
    if not 200 <= status < 300:
        raise ManualError("HTTP" + str(status) + "; private response retained; no retry")
    if len(body) > 4 * 1024**2:
        raise ManualError("Response exceeds bound")
    return json.loads(body) if body else {}


def read(host, path, *, query=None, optional=False, label="read"):
    req = {"host": host, "path": path, "method": "GET"}
    if query:
        req["query"] = query
    return call(req, label, optional=optional)


def ledger_add(kind, value):
    path = ROOT / "resource-ledger.json"
    ledger = load(path.name) if path.exists() else {}
    name = value["email"] if kind == "sa" else value["name"]
    identity = str(
        value.get("id")
        or value.get("uid")
        or value.get("uniqueId")
        or value.get("projectNumber")
        or ""
    )
    if kind == "role":
        identity = value["etag"]
    key = kind + "/" + name
    if key in ledger and ledger[key] != identity:
        raise ValueError("Ledger identity collision")
    ledger[key] = identity
    policy.validate_owned(P, kind, value, ledger)
    save(path.name, ledger)
    return ledger


def create(step, current):
    if (ROOT / "phase-failure.json").exists():
        raise ManualError("Forward work stopped on prior required failure")
    req = policy.authorize_creation(ROOT, P, load("approval.json"), step, current)
    try:
        value = call(req, step, intent=step + "-intent.json")
    except Exception as error:
        save(
            "phase-failure.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "step": step,
                "error_type": type(error).__name__,
                "no_retry": True,
            },
            exclusive=True,
        )
        raise
    save(step + "-response-private.json", value, exclusive=True)
    return value


def read_policy(resource):
    ep = policy.iam_endpoints(P, resource)
    req = {"host": ep["host"], "path": ep["read"], "method": ep["read_method"]}
    if ep["read_method"] == "POST":
        req["data"] = {"options": {"requestedPolicyVersion": 3}}
    else:
        req["query"] = (
            {"optionsRequestedPolicyVersion": 3}
            if resource == "bucket" or resource.startswith(("vm-", "disk-"))
            else {"options.requestedPolicyVersion": 3}
        )
    return call(req, "read-policy-" + resource)


def change_policy(resource, role, member, *, remove=False):
    if not remove and (ROOT / "phase-failure.json").exists():
        raise ManualError("Forward IAM work stopped")
    old = read_policy(resource)
    label = ("remove-" if remove else "add-") + resource + "-" + policy.sha([role, member])[:16]
    save(label + "-before-private.json", old, exclusive=True)
    req = policy.iam_change_request(
        ROOT, P, load("approval.json"), old, resource, role, member, remove=remove
    )
    try:
        value = call(req, label, intent=label + "-intent.json")
    except Exception as error:
        if not (ROOT / "phase-failure.json").exists():
            save(
                "phase-failure.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "step": label,
                    "error_type": type(error).__name__,
                    "no_retry": True,
                },
                exclusive=True,
            )
        raise
    save(label + "-after-private.json", value, exclusive=True)
    return value
