"""One proposed new-day qualification lease; exact owner approval is required."""

import json
from datetime import UTC, datetime
from decimal import Decimal

PREVIOUS_SECONDS = 8573
PREVIOUS_STARTS = 15
PROVIDER_SECONDS = 2100
TEST_STOP_SECONDS = 1860
STOP_RESERVATION_SECONDS = 120
PROPOSED_CEILING_SECONDS = 10800
PROPOSED_CAP_USD = 2.65
NOT_BEFORE = datetime(2026, 12, 30, 0, 0, 5, tzinfo=UTC)
START_EXPIRES = datetime(2026, 12, 30, 2, 0, 0, tzinfo=UTC)


def model_total(seconds):
    return (
        (Decimal(seconds) / 3600) * (Decimal("0.53609136") + Decimal("0.005"))
        + Decimal("0.40")
        + Decimal("0.35")
    ) * Decimal("1.10")


def require_time(now=None):
    current = datetime.now(UTC) if now is None else now
    if current.tzinfo is None or not NOT_BEFORE <= current < START_EXPIRES:
        raise RuntimeError("ApprovedNewUTCDayStartWindowRequired")


def expected_receipt(manifest_sha):
    return {
        "owner_explicit_newday_snapshot_and_full_client_start": True,
        "approved_node_seconds_ceiling": PROPOSED_CEILING_SECONDS,
        "maximum_provider_seconds": PROVIDER_SECONDS,
        "maximum_starts": 1,
        "previous_consumed_starts": PREVIOUS_STARTS,
        "maximum_plan_total_starts": PREVIOUS_STARTS + 1,
        "phase_order": ["macos"],
        "client_order": ["firefox", "chrome"],
        "minimum_full_browser_seconds_each": 400,
        "snapshot_dump_limit_bytes": 64_000_000,
        "snapshot_archive_limit_bytes": 69_000_000,
        "snapshot_policy_change_explicitly_approved": True,
        "preserve_existing_databases_charge_history_and_backups": True,
        "not_before_UTC": NOT_BEFORE.isoformat(),
        "start_expires_UTC": START_EXPIRES.isoformat(),
        "local_one_shot_schedule_approved": True,
        "incremental_cap_usd": PROPOSED_CAP_USD,
        "manifest_sha256": manifest_sha,
    }


def require_receipt(root, manifest_sha, *, check_time=True):
    path = root / "owner-client-plan.json"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("OwnerClientPlanRequired")
    expected = expected_receipt(manifest_sha)
    value = json.loads(path.read_text())
    if (
        not isinstance(value, dict)
        or value != expected
        or any(type(value[k]) is not type(v) for k, v in expected.items())
    ):
        raise RuntimeError("OwnerClientPlanRequired")
    if check_time:
        require_time()
    if (
        PREVIOUS_SECONDS + PROVIDER_SECONDS + STOP_RESERVATION_SECONDS
        > PROPOSED_CEILING_SECONDS
        or model_total(PROPOSED_CEILING_SECONDS) >= Decimal(str(PROPOSED_CAP_USD))
    ):
        raise RuntimeError("QualificationResourceEnvelopeExceeded")
