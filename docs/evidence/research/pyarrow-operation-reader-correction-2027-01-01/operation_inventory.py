"""Read-only exact operation reconciliation; never timestamp-filter absence."""

import re
import uuid


def reconcile(reader, known, unacknowledged):
    base = "compute/v1/projects/qtr-jarvis-prod/"
    scopes = {
        "zonal": base + "zones/us-central1-a/operations",
        "global": base + "global/operations",
    }
    observed = []
    pending = []
    errors = []
    unknown = []

    def check(value, request_id):
        if value.get("clientOperationId") != request_id or value.get("status") not in {
            "PENDING",
            "RUNNING",
            "DONE",
        }:
            raise ValueError("Exact operation request identity/state required")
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
        ):
            raise ValueError("Recorded provider operation identity required")
        value = reader.get(
            "compute.googleapis.com", scopes[receipt["scope"]] + "/" + name
        )
        if str(value.get("id")) != str(before["id"]) or value.get("name") != name:
            raise ValueError("Recorded provider identity differs")
        check(value, before["clientOperationId"])
    for item in unacknowledged:
        request_id = item["request_id"]
        if str(uuid.UUID(request_id)) != request_id or uuid.UUID(request_id).int == 0:
            raise ValueError("Nonzero request UUID required")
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
            response = reader.get(
                "compute.googleapis.com", scopes[item["scope"]], query=query
            )
            for value in response.get("items", []):
                check(value, request_id)
                found.append(value)
            token = response.get("nextPageToken")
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
        "unknown_absence_is_not_nonacceptance": True,
        "timestamp_filter_used": False,
        "mutations": 0,
    }
