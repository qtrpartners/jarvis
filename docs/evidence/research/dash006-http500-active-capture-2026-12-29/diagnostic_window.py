"""A diagnosis window has no full-client qualification claim."""

import time

CLIENT_SECONDS = 240
COMMAND_SECONDS = 260
POST_SECONDS = 120
PREPARATION_SECONDS = 100
MINIMUM_CASE_SECONDS = 480
MINIMUM_LAUNCH_SECONDS = 380


def reserve(remaining, browser):
    if (
        browser != "chrome"
        or type(remaining) is not int
        or remaining < MINIMUM_LAUNCH_SECONDS
    ):
        raise RuntimeError("InsufficientInitialDiagnosticWindow")
    now = time.monotonic()
    return {
        "browser": "chrome",
        "diagnostic_only": True,
        "remaining_test_seconds_at_reservation": remaining,
        "configured_browser_seconds": CLIENT_SECONDS,
        "coordinator_timeout_seconds": COMMAND_SECONDS,
        "post_case_reserve_seconds": POST_SECONDS,
        "reserved_at_monotonic": now,
        "coordinator_deadline_monotonic": now + COMMAND_SECONDS,
        "client_budget_clipped": False,
    }
