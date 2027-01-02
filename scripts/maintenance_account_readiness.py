"""Bounded read-only visibility gate for one acknowledged disposable account.

A successful create acknowledgement is not proof that a subsequent IAM GET is
already visible. Only an absent response is pending; errors or identity drift
fail immediately. This module has no create, update, delete or retry capability.
"""

from __future__ import annotations

import re
import time


def wait_for_account(
    get,
    acknowledgement,
    expected_email,
    *,
    timeout_seconds=120,
    interval_seconds=5,
    clock=time.monotonic,
    sleep=time.sleep,
    observe=lambda value: None,
):
    if not isinstance(expected_email, str) or not re.fullmatch(
        r"jarvis-forward-[0-9a-f]{8}-(?:host|watch|probe)@qtr-jarvis-prod\.iam\.gserviceaccount\.com",
        expected_email,
    ):
        raise ValueError("Exact newly created disposable account required")
    name = "projects/qtr-jarvis-prod/serviceAccounts/" + expected_email
    identifier = acknowledgement.get("uniqueId")
    if (
        acknowledgement.get("name") != name
        or acknowledgement.get("email") != expected_email
        or acknowledgement.get("projectId") != "qtr-jarvis-prod"
        or not isinstance(identifier, str)
        or not re.fullmatch(r"[1-9][0-9]{0,20}", identifier)
        or acknowledgement.get("disabled", False)
    ):
        raise ValueError("Positive exact create acknowledgement required")
    if not 0 < interval_seconds <= timeout_seconds <= 120:
        raise ValueError("Visibility budget must remain within 120 seconds")
    started = clock()
    deadline = started + timeout_seconds
    attempt = 0
    while clock() < deadline:
        attempt += 1
        value = get("iam.googleapis.com", "v1/" + name, optional=True)
        elapsed = clock() - started
        if clock() >= deadline:
            raise TimeoutError("Account visibility gate exhausted; no mutation retry")
        if value is not None:
            if any(
                value.get(k) != acknowledgement[k]
                for k in ("name", "email", "projectId", "uniqueId")
            ) or value.get("disabled", False):
                raise ValueError("Acknowledged account identity/state drift")
            observe({"attempt": attempt, "elapsed_seconds": elapsed, "state": "matched"})
            return value
        observe({"attempt": attempt, "elapsed_seconds": elapsed, "state": "pending_absent"})
        sleep(min(interval_seconds, max(0, deadline - clock())))
    raise TimeoutError("Account visibility gate exhausted; no mutation retry")
