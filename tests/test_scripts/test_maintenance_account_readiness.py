import copy
from urllib.error import HTTPError

import pytest

from scripts.maintenance_account_readiness import wait_for_account

EMAIL = "jarvis-forward-0123abcd-watch@qtr-jarvis-prod.iam.gserviceaccount.com"
ACK = {
    "name": "projects/qtr-jarvis-prod/serviceAccounts/" + EMAIL,
    "email": EMAIL,
    "projectId": "qtr-jarvis-prod",
    "uniqueId": "123456789012345678901",
}


class Reads:
    def __init__(self, values):
        self.values = iter(values)
        self.calls = []
        self.now = 0
        self.events = []

    def get(self, host, path, *, optional):
        self.calls.append((host, path, optional))
        value = next(self.values)
        if isinstance(value, Exception):
            raise value
        return value

    def sleep(self, seconds):
        self.now += seconds

    def run(self, acknowledgement=None, email=EMAIL, **kw):
        return wait_for_account(
            self.get,
            ACK if acknowledgement is None else acknowledgement,
            email,
            clock=lambda: self.now,
            sleep=self.sleep,
            observe=self.events.append,
            **kw,
        )


def test_observed_create_then_transient_absence_requires_positive_identity():
    reads = Reads([None, None, copy.deepcopy(ACK)])
    assert reads.run() == ACK
    assert reads.now == 10
    assert reads.calls == [("iam.googleapis.com", "v1/" + ACK["name"], True)] * 3
    assert [v["state"] for v in reads.events] == ["pending_absent", "pending_absent", "matched"]


def test_persistent_absence_expires_without_create_or_budget_extension():
    reads = Reads([None] * 30)
    with pytest.raises(TimeoutError, match="exhausted"):
        reads.run()
    assert reads.now == 120
    assert len(reads.calls) == 24
    assert all(v["state"] == "pending_absent" for v in reads.events)


@pytest.mark.parametrize(
    "field,new",
    [
        ("uniqueId", "999"),
        ("email", "other"),
        ("name", "other"),
        ("projectId", "other"),
        ("disabled", True),
    ],
)
def test_present_wrong_identity_fails_immediately(field, new):
    wrong = {**ACK, field: new}
    reads = Reads([wrong, ACK])
    with pytest.raises(ValueError, match="drift"):
        reads.run()
    assert len(reads.calls) == 1 and reads.now == 0


@pytest.mark.parametrize("status", [403, 429, 500])
def test_nonabsence_http_error_is_not_a_readiness_retry(status):
    reads = Reads([HTTPError("https://example.invalid", status, "failure", {}, None), ACK])
    with pytest.raises(HTTPError):
        reads.run()
    assert len(reads.calls) == 1 and reads.now == 0


@pytest.mark.parametrize(
    "ack,email",
    [
        ({}, EMAIL),
        ({**ACK, "uniqueId": ""}, EMAIL),
        ({**ACK, "disabled": True}, EMAIL),
        (ACK, "production@qtr-jarvis-prod.iam.gserviceaccount.com"),
    ],
)
def test_missing_ack_or_wrong_namespace_never_reads(ack, email):
    reads = Reads([ACK])
    with pytest.raises(ValueError):
        reads.run(acknowledgement=ack, email=email)
    assert not reads.calls


def test_late_success_cannot_cross_deadline():
    reads = Reads([ACK])

    def late(*args, **kw):
        reads.now = 121
        return ACK

    reads.get = late
    with pytest.raises(TimeoutError):
        reads.run()
    assert not reads.events


@pytest.mark.parametrize(
    "kw",
    [
        {"timeout_seconds": 121},
        {"interval_seconds": 0},
        {"interval_seconds": 10, "timeout_seconds": 5},
    ],
)
def test_invalid_budget_never_reads(kw):
    reads = Reads([ACK])
    with pytest.raises(ValueError):
        reads.run(**kw)
    assert not reads.calls
