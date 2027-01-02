"""Bounded GET-only readiness for positively owned disposable helper/watch VMs.

An absent guest-attribute namespace is expected during first boot. It grants no
readiness authority and never causes another create or authentication attempt.
Each poll independently confirms the exact VM still exists and is running.
"""

from __future__ import annotations

import json
import re
import time

COMPUTE = "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a"


def wait_for_guest_ready(
    get,
    vm,
    prefix,
    role,
    *,
    verify,
    timeout_seconds=120,
    interval_seconds=5,
    clock=time.monotonic,
    sleep=time.sleep,
    observe=lambda value: None,
):
    if (
        role not in {"helper", "watch"}
        or not isinstance(prefix, str)
        or not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", prefix)
        or vm.get("name") != prefix + "-" + role
        or not isinstance(vm.get("id"), str)
        or not re.fullmatch(r"[1-9][0-9]{0,19}", vm["id"])
        or vm.get("status") != "RUNNING"
    ):
        raise ValueError("Exact positively owned running helper/watch required")
    if not 0 < interval_seconds <= timeout_seconds <= 120:
        raise ValueError("Guest-readiness budget must remain within 120 seconds")
    if not callable(verify):
        raise TypeError("Frozen role-specific readiness verification required")
    path = COMPUTE + "/instances/" + vm["name"]
    started = clock()
    deadline = started + timeout_seconds
    attempt = 0
    while clock() < deadline:
        attempt += 1
        current = get("compute.googleapis.com", path)
        if clock() >= deadline:
            raise TimeoutError("VM identity read exceeded guest-readiness budget")
        if any(current.get(k) != vm[k] for k in ("name", "id", "status")):
            raise ValueError("Disposable VM identity/state drift")
        value = get(
            "compute.googleapis.com",
            path + "/getGuestAttributes",
            query={"queryPath": "jarvis-forward/"},
            optional=True,
        )
        if clock() >= deadline:
            raise TimeoutError("Guest readiness expired; no mutation or authentication retry")
        rows = [] if value is None else value.get("queryValue", {}).get("items", [])
        if (
            not isinstance(rows, list)
            or len(rows) > 16
            or any(not isinstance(row, dict) for row in rows)
        ):
            raise ValueError("Bounded guest readiness attributes required")
        records = [row for row in rows if row.get("namespace") == "jarvis-forward"]
        if any(row.get("key") == "failure" for row in records):
            raise RuntimeError("Guest published a bootstrap failure")
        ready = [row for row in records if row.get("key") == "ready"]
        if len(ready) > 1:
            raise ValueError("Ambiguous guest readiness")
        if ready:
            raw = ready[0].get("value")
            if not isinstance(raw, str) or len(raw.encode()) > 14000:
                raise ValueError("Bounded JSON guest readiness required")
            record = json.loads(raw)
            if (
                not isinstance(record, dict)
                or record.get("role") != role
                or record.get("instance_id") != vm["id"]
                or record.get("production_changes") is not False
            ):
                raise ValueError("Guest readiness identity/authority drift")
            verify(record)
            if clock() >= deadline:
                raise TimeoutError("Guest verification exceeded readiness budget")
            observe({"attempt": attempt, "state": "verified", "elapsed_seconds": clock() - started})
            return record
        observe(
            {
                "attempt": attempt,
                "state": "pending_namespace" if value is None else "pending_ready",
                "elapsed_seconds": clock() - started,
            }
        )
        sleep(min(interval_seconds, max(0, deadline - clock())))
    raise TimeoutError("Guest readiness expired; no mutation or authentication retry")
