import pytest

from qualification_controller import MERGE
from recovery_completion import validate


def records():
    return [
        {
            "new_execution_lease_authorized": True,
            "recovery_run": 123,
            "source_notebook_identity": "vm",
        },
        {"trusted_qualification_validation": "pass", "run": 123, "harness": MERGE},
        {
            "run_id": "123",
            "repeated_absence_observation_window_seconds": 181,
            "readback_completed_at": "2026-12-31T05:00:00Z",
        },
        {"identity": "vm", "paused_verified_at": "2026-12-31T04:00:00Z"},
        {
            "identity": "vm",
            "restored_status": "RUNNING",
            "restored_verified_at": "2026-12-31T05:01:00Z",
        },
        {"run_id": "123", "actual_job_step_started_at": "2026-12-31T04:01:00Z"},
        {
            "source_pause_verified_at": "2026-12-31T04:00:00Z",
            "requested_at": "2026-12-31T04:00:00.500Z",
        },
    ]


def test_only_complete_chronology_allows_the_operator_claim():
    assert validate(*records())["result"] == "pass"


@pytest.mark.parametrize(
    "index,key,bad",
    [
        (1, "trusted_qualification_validation", "failure"),
        (1, "harness", "f" * 40),
        (2, "repeated_absence_observation_window_seconds", 120),
        (3, "paused_verified_at", "2026-12-31T04:02:00Z"),
        (4, "identity", "other"),
        (4, "restored_verified_at", "2026-12-31T04:59:00Z"),
    ],
)
def test_stale_or_incomplete_evidence_and_early_source_restore_block_acceptance(
    index, key, bad
):
    value = records()
    value[index][key] = bad
    with pytest.raises(ValueError):
        validate(*value)


def test_supervisor_error_blocks_claim_even_if_workflow_evidence_passed():
    with pytest.raises(ValueError):
        validate(*records(), supervisor_error=True)


def test_provider_whole_second_timestamp_keeps_the_local_dispatch_order():
    value = records()
    value[3]["paused_verified_at"] = "2026-12-31T04:00:00.900Z"
    value[5]["actual_job_step_started_at"] = "2026-12-31T04:00:00Z"
    value[6] = {
        "source_pause_verified_at": value[3]["paused_verified_at"],
        "requested_at": "2026-12-31T04:00:00.950Z",
    }
    assert validate(*value)["result"] == "pass"
    value[6]["requested_at"] = "2026-12-31T04:00:00.800Z"
    with pytest.raises(ValueError):
        validate(*value)
