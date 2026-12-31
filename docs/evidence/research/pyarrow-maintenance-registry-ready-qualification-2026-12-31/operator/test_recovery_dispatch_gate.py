from datetime import UTC, datetime

import pytest

from lease_observer import APPROVED_HEAD
from recovery_dispatch_gate import verify_ready


def inputs():
    return (
        {
            "staging_pause_approved": True,
            "approved_source_head": APPROVED_HEAD,
            "recovery_dispatches_used": 0,
            "phase_start_cutoff": "2026-12-31T06:00:00Z",
        },
        {
            "project": "qtr-jarvis-stage",
            "name": "research-stage-notebook",
            "identity": "123",
            "prior_status": "RUNNING",
            "stop_requested": True,
            "pause_requested_at": "2026-12-31T03:00:00Z",
            "paused_verified_at": "2026-12-31T03:01:00Z",
        },
        {"id": "123", "status": "TERMINATED"},
    )


def test_ready_receipt_is_bound_to_verified_pause_before_dispatch():
    approval, marker, current = inputs()
    value = verify_ready(
        approval, marker, current, datetime(2026, 12, 31, 3, 2, tzinfo=UTC)
    )
    assert value["source_identity"] == "123"
    assert value["source_pause_verified_at"] == marker["paused_verified_at"]


@pytest.mark.parametrize(
    "field,bad",
    [
        ("staging_pause_approved", False),
        ("approved_source_head", "f" * 40),
        ("recovery_dispatches_used", 1),
    ],
)
def test_no_dispatch_after_missing_or_consumed_authority(field, bad):
    approval, marker, current = inputs()
    approval[field] = bad
    with pytest.raises(ValueError):
        verify_ready(
            approval, marker, current, datetime(2026, 12, 31, 3, 2, tzinfo=UTC)
        )


@pytest.mark.parametrize(
    "current",
    [
        {"id": "other", "status": "TERMINATED"},
        {"id": "123", "status": "RUNNING"},
        {"id": "123", "status": "STOPPING"},
    ],
)
def test_source_identity_or_unfinished_pause_cannot_pass(current):
    approval, marker, _ = inputs()
    with pytest.raises(ValueError):
        verify_ready(
            approval, marker, current, datetime(2026, 12, 31, 3, 2, tzinfo=UTC)
        )


@pytest.mark.parametrize(
    "when",
    [
        datetime(2026, 12, 31, 3, 0, 30, tzinfo=UTC),
        datetime(2026, 12, 31, 6, tzinfo=UTC),
        datetime(2026, 12, 31, 3, 2),  # noqa: DTZ001 -- intentionally rejected naive timestamp
    ],
)
def test_dispatch_before_verified_pause_or_after_cutoff_is_rejected(when):
    approval, marker, current = inputs()
    with pytest.raises(ValueError):
        verify_ready(approval, marker, current, when)


def test_production_source_cannot_be_used():
    approval, marker, current = inputs()
    marker["project"] = "qtr-jarvis-prod"
    with pytest.raises(ValueError):
        verify_ready(
            approval, marker, current, datetime(2026, 12, 31, 3, 2, tzinfo=UTC)
        )
