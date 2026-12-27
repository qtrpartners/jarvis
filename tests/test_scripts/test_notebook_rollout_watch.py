from datetime import date

import pytest

from scripts.notebook_rollout_watch import action_for


def status():
    return {
        "actual_observation_days": 5,
        "missing_dates": [],
        "measurement_blockers": [],
        "measurements_qualified": True,
        "bundle_sha256": "a" * 64,
        "accepted": False,
        "operating_review": "pending",
        "research_review": "pending",
    }


def test_future_dates_missing_failed_days_and_reviews_cannot_trigger_rollout():
    ready = status()
    assert action_for(ready, today=date(2026, 12, 26), queued_bundle=None) == "awaiting_pilot_dates"
    for values in (
        {"actual_observation_days": 4},
        {"missing_dates": ["2027-01-04"]},
        {"measurement_blockers": ["failed"]},
        {"measurements_qualified": False},
    ):
        assert (
            action_for(ready | values, today=date(2027, 1, 5), queued_bundle=None)
            == "awaiting_qualified_measurements"
        )
    assert (
        action_for(ready, today=date(2027, 1, 5), queued_bundle=None)
        == "obtain_review_then_rollout"
    )
    with pytest.raises(ValueError):
        action_for(ready | {"accepted": True}, today=date(2027, 1, 5), queued_bundle=None)


def test_exact_reviewed_bundle_handoff_is_idempotent():
    accepted = status() | {
        "accepted": True,
        "operating_review": "accepted",
        "research_review": "accepted",
        "reviewed_at": "2027-01-05T16:00:00Z",
    }
    assert (
        action_for(accepted, today=date(2027, 1, 5), queued_bundle=None)
        == "rollout_after_acceptance"
    )
    assert (
        action_for(accepted, today=date(2027, 1, 5), queued_bundle="a" * 64)
        == "handoff_already_queued"
    )
    assert (
        action_for(
            accepted | {"bundle_sha256": "b" * 64}, today=date(2027, 1, 5), queued_bundle="a" * 64
        )
        == "rollout_after_acceptance"
    )
