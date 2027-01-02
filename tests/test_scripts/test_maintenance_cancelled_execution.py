"""Actual cancelled-before-start resource shape; unknown state stays active."""

import copy

import pytest

from scripts.maintenance_cloud_adapter import active, terminal_cancelled
from scripts.maintenance_supervisor import Supervisor
from tests.test_scripts.test_maintenance_cloud_adapter import bundle as bundle


def cancelled():
    return {
        "generation": "2",
        "observedGeneration": "2",
        "taskCount": 1,
        "cancelledCount": 1,
        "conditions": [
            {"type": "Started", "state": "CONDITION_RECONCILING"},
            {"type": "Completed", "state": "CONDITION_FAILED", "executionReason": "CANCELLED"},
        ],
    }


def test_recorded_cancelled_before_start_is_terminal_without_timestamps():
    value = cancelled()
    assert "startTime" not in value and "completionTime" not in value
    assert terminal_cancelled(value) and not active(value)


@pytest.mark.parametrize(
    "drift",
    [
        "generation_missing",
        "generation_zero",
        "generation_boolean",
        "observed_missing",
        "old_generation",
        "reconciling",
        "task_missing",
        "task_zero",
        "task_boolean",
        "cancel_missing",
        "cancel_partial",
        "cancel_boolean",
        "cancel_negative",
        "running",
        "running_boolean",
        "succeeded",
        "failed",
        "condition_missing",
        "condition_pending",
        "cancelling",
        "unknown_reason",
        "duplicate",
        "malformed",
    ],
)
def test_missing_conflicting_or_transient_fields_do_not_prove_terminal(drift):
    value = cancelled()
    if drift == "generation_missing":
        value.pop("generation")
    elif drift == "generation_zero":
        value["generation"] = "0"
    elif drift == "generation_boolean":
        value["generation"] = True
    elif drift == "observed_missing":
        value.pop("observedGeneration")
    elif drift == "old_generation":
        value["observedGeneration"] = "1"
    elif drift == "reconciling":
        value["reconciling"] = True
    elif drift == "task_missing":
        value.pop("taskCount")
    elif drift == "task_zero":
        value["taskCount"] = 0
    elif drift == "task_boolean":
        value["taskCount"] = True
    elif drift == "cancel_missing":
        value.pop("cancelledCount")
    elif drift == "cancel_partial":
        value["taskCount"] = 2
    elif drift == "cancel_boolean":
        value["cancelledCount"] = True
    elif drift == "cancel_negative":
        value["cancelledCount"] = -1
    elif drift == "running":
        value["runningCount"] = 1
    elif drift == "running_boolean":
        value["runningCount"] = False
    elif drift == "succeeded":
        value["succeededCount"] = 1
    elif drift == "failed":
        value["failedCount"] = 1
    elif drift == "condition_missing":
        value["conditions"].pop()
    elif drift == "condition_pending":
        value["conditions"][-1]["state"] = "CONDITION_RECONCILING"
    elif drift == "cancelling":
        value["conditions"][-1]["executionReason"] = "CANCELLING"
    elif drift == "unknown_reason":
        value["conditions"][-1]["executionReason"] = "UNKNOWN"
    elif drift == "duplicate":
        value["conditions"].append(copy.deepcopy(value["conditions"][-1]))
    elif drift == "malformed":
        value["conditions"].append(None)
    assert not terminal_cancelled(value) and active(value)


def test_existing_completed_timestamp_still_requires_zero_running_tasks():
    assert not active({"completionTime": "2027-01-01T04:09:47Z"})
    assert active({"completionTime": "2027-01-01T04:09:47Z", "runningCount": 1})
    assert active({"completionTime": "2027-01-01T04:09:47Z", "runningCount": "0"})


def test_terminal_cancellation_does_not_pass_the_successful_probe_gate(bundle):
    adapter, api, _, _, _ = bundle
    api.hold_execution = True
    adapter.update_batch(adapter.subject.image)
    adapter.submit_probe_once("a" * 64, adapter.subject.image)
    api.executions[0].update(cancelled())
    api.executions[0]["runningCount"] = 0
    owned = adapter.locate_owned_probe("a" * 64, adapter.subject.image)
    with pytest.raises(ValueError, match="did not succeed"):
        adapter.verify_probe(owned)


def test_independent_containment_observes_recorded_cancelled_resource(bundle):
    adapter, api, _, _, _ = bundle
    api.hold_execution = True
    adapter.update_batch(adapter.subject.image)
    adapter.submit_probe_once("a" * 64, adapter.subject.image)
    request = api.request

    def observed(host, path, **kwargs):
        result = request(host, path, **kwargs)
        if path.endswith(":cancel"):
            api.executions[0].pop("completionTime")
            api.executions[0].update(cancelled())
        return result

    api.request = observed
    result = Supervisor(adapter, adapter.scope["supervisor_id"]).contain("worker-heartbeat-expired")
    assert result["containment_verified"] and result["errors"] == []
    assert (
        result["observation"]["samples"] >= 10 and result["observation"]["elapsed_seconds"] >= 180
    )
    assert sum(x[2].endswith(":run") for x in api.calls) == 1
    assert sum(x[2].endswith(":cancel") for x in api.calls) == 1
