import copy
import json
from urllib.error import HTTPError

import pytest

from scripts.maintenance_guest_readiness import COMPUTE, wait_for_guest_ready

PREFIX = "jarvis-forward-1234abcd"
VM = {"name": PREFIX + "-watch", "id": "123456789", "status": "RUNNING"}
RECORD = {
    "role": "watch",
    "instance_id": VM["id"],
    "production_changes": False,
    "source_sha256": "f" * 64,
}


def response(record=RECORD):
    return {
        "queryValue": {
            "items": [{"namespace": "jarvis-forward", "key": "ready", "value": json.dumps(record)}]
        }
    }


def exercise(values, *, machine=VM, timeout=120, verify=lambda value: None, advance=0):
    now, calls, observations = [0], [], []
    stream = iter(values)

    def get(host, path, **kwargs):
        calls.append((host, path, kwargs))
        if not path.endswith("/getGuestAttributes"):
            if isinstance(machine, BaseException):
                raise machine
            return copy.deepcopy(machine)
        assert kwargs == {"query": {"queryPath": "jarvis-forward/"}, "optional": True}
        now[0] += advance
        value = next(stream)
        if isinstance(value, BaseException):
            raise value
        return copy.deepcopy(value)

    result = wait_for_guest_ready(
        get,
        VM,
        PREFIX,
        "watch",
        verify=verify,
        timeout_seconds=timeout,
        clock=lambda: now[0],
        sleep=lambda seconds: now.__setitem__(0, now[0] + seconds),
        observe=observations.append,
    )
    return result, calls, observations, now[0]


def test_missing_namespace_then_missing_ready_then_positive_exact_verification():
    verified = []
    result, calls, events, elapsed = exercise([None, {}, response()], verify=verified.append)
    assert result == RECORD and verified == [RECORD] and elapsed == 10
    assert [e["state"] for e in events] == ["pending_namespace", "pending_ready", "verified"]
    assert len(calls) == 6
    assert all(
        host == "compute.googleapis.com" and path.startswith(COMPUTE + "/instances/" + VM["name"])
        for host, path, _ in calls
    )


def test_absence_expires_without_any_mutation_or_authentication():
    with pytest.raises(TimeoutError):
        exercise([None] * 24)


@pytest.mark.parametrize("status", [403, 429, 500])
def test_other_provider_errors_are_not_converted_to_pending(status):
    with pytest.raises(HTTPError):
        exercise([HTTPError("https://compute.googleapis.com", status, "fixture", {}, None)])


def test_missing_vm_is_not_confused_with_missing_guest_namespace():
    with pytest.raises(HTTPError):
        exercise(
            [], machine=HTTPError("https://compute.googleapis.com", 404, "missing VM", {}, None)
        )


@pytest.mark.parametrize(
    "field,value", [("id", "999"), ("name", "research-prod-control"), ("status", "TERMINATED")]
)
def test_vm_identity_and_running_state_remain_required(field, value):
    with pytest.raises(ValueError):
        exercise([], machine={**VM, field: value})


@pytest.mark.parametrize(
    "field,value", [("instance_id", "999"), ("role", "helper"), ("production_changes", True)]
)
def test_foreign_or_expanded_readiness_has_no_authority(field, value):
    with pytest.raises(ValueError):
        exercise([response({**RECORD, field: value})])


def test_published_failure_is_fatal():
    with pytest.raises(RuntimeError):
        exercise(
            [
                {
                    "queryValue": {
                        "items": [{"namespace": "jarvis-forward", "key": "failure", "value": "{}"}]
                    }
                }
            ]
        )


def test_duplicate_readiness_is_fatal():
    value = response()
    value["queryValue"]["items"] *= 2
    with pytest.raises(ValueError):
        exercise([value])


def test_late_positive_reply_cannot_extend_deadline():
    with pytest.raises(TimeoutError):
        exercise([response()], advance=120)


def test_role_specific_verification_cannot_be_skipped():
    def reject(record):
        raise ValueError("fixture source hash drift")

    with pytest.raises(ValueError, match="source hash drift"):
        exercise([response()], verify=reject)


@pytest.mark.parametrize(
    "change", [{"name": "research-prod-control"}, {"id": ""}, {"id": 123}, {"status": "TERMINATED"}]
)
def test_unowned_or_inhibited_binding_is_rejected_before_reads(change):
    def get(*args, **kwargs):
        pytest.fail("Invalid VM binding must not read any endpoint")

    with pytest.raises(ValueError):
        wait_for_guest_ready(get, {**VM, **change}, PREFIX, "watch", verify=lambda record: None)


def test_late_vm_read_cannot_start_another_guest_request():
    now, reads = [0], []

    def get(host, path, **kwargs):
        reads.append(path)
        now[0] = 120
        return dict(VM)

    with pytest.raises(TimeoutError):
        wait_for_guest_ready(
            get, VM, PREFIX, "watch", verify=lambda record: None, clock=lambda: now[0]
        )
    assert reads == [COMPUTE + "/instances/" + VM["name"]]
