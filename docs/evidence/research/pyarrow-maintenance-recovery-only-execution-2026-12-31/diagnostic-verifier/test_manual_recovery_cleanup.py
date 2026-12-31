import copy

import pytest

from manual_recovery_cleanup import OPERATIONS, TARGET, verify_operation


@pytest.mark.parametrize("kind", ["CLONE", "DELETE"])
def test_exact_done_server_operations_are_accepted(kind):
    verify_operation(
        {
            "name": OPERATIONS[kind],
            "operationType": kind,
            "targetId": TARGET,
            "status": "DONE",
            "endTime": "2026-12-31T13:49:00Z",
        },
        kind,
    )


@pytest.mark.parametrize(
    "field,bad",
    [
        ("name", "different-operation"),
        ("targetId", "research-stage-airflow"),
        ("operationType", "UPDATE"),
        ("status", "RUNNING"),
        ("endTime", None),
        ("error", {"errors": [{"code": "FAILED"}]}),
    ],
)
def test_incomplete_failed_or_unrelated_operations_cannot_prove_cleanup(field, bad):
    value = {
        "name": OPERATIONS["CLONE"],
        "operationType": "CLONE",
        "targetId": TARGET,
        "status": "DONE",
        "endTime": "2026-12-31T13:49:00Z",
    }
    changed = copy.deepcopy(value)
    changed[field] = bad
    with pytest.raises(ValueError):
        verify_operation(changed, "CLONE")
