"""Read-only exact operation reconciliation; never timestamp-filter absence."""

import hashlib
import json
import re
import stat
import uuid
from pathlib import Path


def reconcile(reader, known, unacknowledged):
    if len(known) + len(unacknowledged) > 1024:
        raise ValueError("Bounded operation inventory required")
    base = "compute/v1/projects/qtr-jarvis-prod/"
    scopes = {
        "zonal": base + "zones/us-central1-a/operations",
        "global": base + "global/operations",
    }
    observed = []
    pending = []
    errors = []
    unknown = []
    identities = set()

    def request_uuid(value):
        if not isinstance(value, str):
            raise ValueError("Nonzero request UUID required")
        parsed = uuid.UUID(value)
        if str(parsed) != value or parsed.int == 0:
            raise ValueError("Nonzero request UUID required")
        return value

    def check(value, request_id, scope):
        request_uuid(request_id)
        if (
            not isinstance(value, dict)
            or value.get("clientOperationId") != request_id
            or value.get("status")
            not in {
                "PENDING",
                "RUNNING",
                "DONE",
            }
        ):
            raise ValueError("Exact operation request identity/state required")
        if (
            not re.fullmatch(r"operation-[A-Za-z0-9-]+", str(value.get("name", "")))
            or not str(value.get("id", "")).isdigit()
            or int(value["id"]) <= 0
        ):
            raise ValueError("Positive provider operation identity required")
        if value.get("selfLink") and value["selfLink"] != (
            "https://www.googleapis.com/" + scopes[scope] + "/" + value["name"]
        ):
            raise ValueError("Operation scope differs")
        identity = (scope, value["name"], str(value["id"]))
        if identity in identities:
            raise ValueError("Duplicate operation receipt or page")
        identities.add(identity)
        observed.append(value)
        if value["status"] != "DONE":
            pending.append(value["name"])
        if value.get("error"):
            errors.append(value["name"])

    for receipt in known:
        before = receipt["operation"]
        name = before["name"]
        if (
            not re.fullmatch(r"operation-[A-Za-z0-9-]+", name)
            or not str(before["id"]).isdigit()
            or int(before["id"]) <= 0
        ):
            raise ValueError("Recorded provider operation identity required")
        value = reader.get("compute.googleapis.com", scopes[receipt["scope"]] + "/" + name)
        if str(value.get("id")) != str(before["id"]) or value.get("name") != name:
            raise ValueError("Recorded provider identity differs")
        if before.get("targetLink") and value.get("targetLink") != before["targetLink"]:
            raise ValueError("Recorded operation target differs")
        check(value, before["clientOperationId"], receipt["scope"])
    for item in unacknowledged:
        request_id = request_uuid(item["request_id"])
        token = None
        seen = set()
        found = []
        while True:
            query = {
                "filter": 'clientOperationId = "' + request_id + '"',
                "maxResults": 500,
            }
            if token:
                query["pageToken"] = token
            response = reader.get("compute.googleapis.com", scopes[item["scope"]], query=query)
            if not isinstance(response, dict) or not isinstance(response.get("items", []), list):
                raise ValueError("Complete operation page required")
            for value in response.get("items", []):
                check(value, request_id, item["scope"])
                found.append(value)
            token = response.get("nextPageToken")
            if token is not None and not isinstance(token, str):
                raise ValueError("Valid operation cursor required")
            if not token:
                break
            if token in seen or len(seen) >= 8:
                raise ValueError("Complete bounded operation inventory required")
            seen.add(token)
        if not found:
            unknown.append(request_id)
    return {
        "exact_known_count": len(known),
        "operations": observed,
        "pending": pending,
        "errors": errors,
        "unknown_acceptance_request_ids": unknown,
        "known_DONE_error_free": not pending and not errors,
        "complete_reconciliation": not pending and not errors and not unknown,
        "unknown_absence_is_not_nonacceptance": True,
        "timestamp_filter_used": False,
        "mutations": 0,
    }


def reconcile_journal(reader, directory):
    """Reconcile every Compute dispatch recorded before its one-use HTTP call."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Real dispatch journal required")
    known, unacknowledged = [], []
    entries = sorted(root.glob("*/compute-intent.json"))
    if len(entries) > 1024:
        raise ValueError("Dispatch journal bound exhausted")
    seen = set()

    def read(path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.parent.is_symlink() or info.st_size > 1024**2:
            raise ValueError("Bounded regular dispatch receipt required")
        return json.loads(path.read_text())

    for path in entries:
        intent = read(path)
        if set(intent) != {"request_id", "scope"} or intent["scope"] not in {"zonal", "global"}:
            raise ValueError("Exact Compute dispatch intent required")
        if intent["request_id"] in seen:
            raise ValueError("A request cannot be dispatched twice")
        seen.add(intent["request_id"])
        response = path.with_name("compute-operation.json")
        if response.exists() or response.is_symlink():
            operation = read(response)
            if operation.get("clientOperationId") != intent["request_id"]:
                raise ValueError("Acknowledgement differs from dispatch")
            known.append({"scope": intent["scope"], "operation": operation})
        else:
            unacknowledged.append(intent)
    result = reconcile(reader, known, unacknowledged)
    result["dispatch_count"] = len(entries)
    return result


def reconcile_trace_records(reader, records):
    """Reconcile worker/supervisor PrivateTrace writes, including killed calls."""
    if not isinstance(records, list) or len(records) > 100000:
        raise ValueError("Bounded complete provider trace required")
    values = {}
    for record in records:
        name = record["file"]
        if not re.fullmatch(r"(?:request|response)-[1-9][0-9]*\.json", name):
            raise ValueError("Exact provider trace filename required")
        if name in values:
            raise ValueError("Duplicate provider trace record")
        values[name] = record["value"]
    numbers = sorted(
        int(name.removeprefix("request-").removesuffix(".json"))
        for name in values
        if name.startswith("request-")
    )
    if not numbers or numbers != list(range(1, numbers[-1] + 1)):
        raise ValueError("Complete sequential request trace required")
    if any(
        name.replace("response-", "request-", 1) not in values
        for name in values
        if name.startswith("response-")
    ):
        raise ValueError("Response lacks its durable request")
    known, unknown = [], []
    for name, request in values.items():
        if not name.startswith("request-") or request["host"] != "compute.googleapis.com":
            continue
        if request["method"] == "GET":
            continue
        path = request["path"]
        if path.startswith("compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/"):
            scope = "zonal"
        elif path.startswith("compute/v1/projects/qtr-jarvis-prod/global/"):
            scope = "global"
        else:
            raise ValueError("Provider mutation is outside the reviewed scope")
        request_id = request["query"]["requestId"]
        response = values.get(name.replace("request-", "response-", 1))
        if response and response.get("status") == 200 and not response.get("failure"):
            if response.get("truncated"):
                raise ValueError("Incomplete operation acknowledgement")
            operation = json.loads(response["body"])
            if operation.get("clientOperationId") != request_id:
                raise ValueError("Trace acknowledgement differs from request")
            known.append({"scope": scope, "operation": operation})
        else:
            unknown.append({"scope": scope, "request_id": request_id})
    result = reconcile(reader, known, unknown)
    result["dispatch_count"] = len(known) + len(unknown)
    return result


def reconcile_runtime_traces(reader, root, scope_sha256):
    """Require hash-bound exports for both actors after any worker launch."""
    root = Path(root)
    path = root / "runtime-traces.json"
    if (
        not re.fullmatch(r"[0-9a-f]{64}", scope_sha256)
        or not stat.S_ISREG(path.lstat().st_mode)
        or path.stat().st_size > 2 * 1024**2
    ):
        raise ValueError("Bounded exact-scope trace index required")
    index = json.loads(path.read_text())
    if index.get("scope_sha256") != scope_sha256 or set(index.get("actors", {})) != {
        "worker",
        "supervisor",
    }:
        raise ValueError("Both exact-scope provider trace exports required")
    result = {}
    for actor, parts in index["actors"].items():
        if not isinstance(parts, list) or not 1 <= len(parts) <= 128:
            raise ValueError("Complete bounded actor trace required")
        records, seen, size = [], set(), 0
        for part in parts:
            relative = Path(part["path"])
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or relative.parts[:2] != ("runtime-traces", actor)
                or relative.suffix != ".json"
                or str(relative) in seen
            ):
                raise ValueError("Confined unique trace part required")
            seen.add(str(relative))
            path = root / relative
            if any(
                (root / Path(*relative.parts[:i])).is_symlink()
                for i in range(1, len(relative.parts) + 1)
            ):
                raise ValueError("Linked trace export forbidden")
            if not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > 2 * 1024**2:
                raise ValueError("Bounded regular trace part required")
            raw = path.read_bytes()
            size += len(raw)
            if size > 64 * 1024**2 or hashlib.sha256(raw).hexdigest() != part["sha256"]:
                raise ValueError("Trace export digest/size differs")
            value = json.loads(raw)
            if value.get("scope_sha256") != scope_sha256:
                raise ValueError("Trace scope differs")
            records.extend(value["records"])
        if len(records) != index["record_counts"][actor]:
            raise ValueError("Exported trace record count differs")
        result[actor] = reconcile_trace_records(reader, records)
    return {
        "actors": result,
        "complete_reconciliation": all(v["complete_reconciliation"] for v in result.values()),
        "mutations": 0,
    }
