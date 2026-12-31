"""Pure pre-dispatch source-state guard; performs no cloud call and grants no authority."""

from datetime import UTC, datetime

from lease_observer import APPROVED_HEAD
from staging_pause import validate


def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    return result


def verify_ready(approval, marker, current, requested_at=None):
    requested_at = requested_at or datetime.now(UTC)
    if requested_at.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    if not (
        approval.get("staging_pause_approved") is True
        and approval.get("approved_source_head") == APPROVED_HEAD
        and approval.get("recovery_dispatches_used") == 0
        and requested_at < timestamp(approval["phase_start_cutoff"])
    ):
        raise ValueError("Fresh, unused, exact-source recovery authority is required")
    validate(marker, current)
    if current["status"] != "TERMINATED" or marker.get("stop_requested") is not True:
        raise ValueError("Verify the same staging source stopped before dispatch")
    if not marker.get("paused_verified_at"):
        raise ValueError("Pause completion must be verified before dispatch")
    verified = timestamp(marker["paused_verified_at"])
    if verified > requested_at or verified < timestamp(marker["pause_requested_at"]):
        raise ValueError("Dispatch must follow a valid completed pause readback")
    return {
        "source_pause_verified_at": marker["paused_verified_at"],
        "source_identity": str(marker["identity"]),
        "requested_at": requested_at.isoformat(),
        "approved_source_head": APPROVED_HEAD,
        "source_state_before_dispatch": "TERMINATED",
    }
