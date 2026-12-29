"""Proposed lease only; exact new manifest-bound owner authority is mandatory."""

import json
from decimal import Decimal

PREVIOUS_SECONDS = 8071
PROVIDER_SECONDS = 800
TEST_STOP_SECONDS = 680
STOP_RESERVATION_SECONDS = 120
PROPOSED_CEILING_SECONDS = 9000
PROPOSED_CAP_USD = 2.35
PREVIOUS_STARTS = 11


def model_total(seconds):
    return ((Decimal(seconds) / 3600) * (Decimal("0.53609136") + Decimal("0.005"))
            + Decimal("0.40") + Decimal("0.35")) * Decimal("1.10")


def expected_receipt(manifest_sha):
    return {
        "owner_explicit_initial_HTTP500_diagnostic_start": True,
        "approved_node_seconds_ceiling": PROPOSED_CEILING_SECONDS,
        "maximum_provider_seconds": PROVIDER_SECONDS,
        "maximum_starts": 1,
        "previous_consumed_starts": PREVIOUS_STARTS,
        "maximum_plan_total_starts": PREVIOUS_STARTS + 1,
        "phase_order": ["macos"],
        "client_order": ["chrome"],
        "diagnostic_only": True,
        "synthetic_canary": True,
        "incremental_cap_usd": PROPOSED_CAP_USD,
        "manifest_sha256": manifest_sha,
    }


def require_receipt(root, manifest_sha):
    path = root / "owner-client-plan.json"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("OwnerClientPlanRequired")
    expected = expected_receipt(manifest_sha)
    value = json.loads(path.read_text())
    if (not isinstance(value, dict) or value != expected
            or any(type(value[k]) is not type(v) for k, v in expected.items())):
        raise RuntimeError("OwnerClientPlanRequired")
    assert PREVIOUS_SECONDS + PROVIDER_SECONDS + STOP_RESERVATION_SECONDS <= PROPOSED_CEILING_SECONDS
    assert model_total(PROPOSED_CEILING_SECONDS) < Decimal(str(PROPOSED_CAP_USD))
