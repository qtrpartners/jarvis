import copy

import pytest
from operation_inventory import reconcile

UUID = "5994d564-6cb9-4d70-ade2-4583c9c75999"
OP = {
    "name": "operation-1-test",
    "id": "123456789",
    "clientOperationId": UUID,
    "status": "DONE",
    "insertTime": "2027-01-01T08:51:43.812-08:00",
}
KNOWN = [{"scope": "zonal", "operation": OP}]


class Reader:
    def __init__(self, value=None):
        self.value = value or OP
        self.calls = []

    def get(self, host, path, **kwargs):
        self.calls.append((path, kwargs))
        assert "insertTime" not in str(kwargs)
        return copy.deepcopy(self.value)


def test_exact_GET_keeps_positive_control_despite_offset_timestamp():
    reader = Reader()
    result = reconcile(reader, KNOWN, [])
    assert (
        result["exact_known_count"] == 1
        and len(result["operations"]) == 1
        and result["known_DONE_error_free"]
    )
    assert reader.calls[0][0].endswith("/operations/operation-1-test")


def test_wrong_provider_identity_cannot_be_treated_as_absence():
    with pytest.raises(ValueError):
        reconcile(Reader({**OP, "id": "wrong"}), KNOWN, [])


def test_pending_is_not_done():
    result = reconcile(Reader({**OP, "status": "RUNNING"}), KNOWN, [])
    assert not result["known_DONE_error_free"] and result["pending"] == [OP["name"]]


def test_operation_error_is_retained():
    result = reconcile(
        Reader({**OP, "error": {"errors": [{"code": "FAILED"}]}}), KNOWN, []
    )
    assert not result["known_DONE_error_free"] and result["errors"] == [OP["name"]]


def test_empty_request_lookup_retains_uncertainty():
    result = reconcile(
        Reader({"items": []}), [], [{"scope": "zonal", "request_id": UUID}]
    )
    assert (
        result["unknown_acceptance_request_ids"] == [UUID]
        and result["unknown_absence_is_not_nonacceptance"]
    )


def test_pagination_read_failure_never_yields_empty_success():
    class GapReader:
        def get(self, host, path, query):
            if "pageToken" in query:
                raise TimeoutError("read gap")
            return {"items": [], "nextPageToken": "next"}

    with pytest.raises(TimeoutError):
        reconcile(GapReader(), [], [{"scope": "zonal", "request_id": UUID}])
