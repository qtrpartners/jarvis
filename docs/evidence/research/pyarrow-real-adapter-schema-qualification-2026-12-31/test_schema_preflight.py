"""Regress the captured real CreateJob error and enforce non-persistence checks."""

import copy
import json
from pathlib import Path

import pytest

# isort: split
import lease_policy as policy
import schema_preflight as schema

ROOT = Path(__file__).resolve().parent


@pytest.fixture
def plan():
    return json.loads((ROOT / "plan-private.json").read_text())


class API:
    def __init__(self, plan, *, persisted=False, failed=False):
        self.job = policy.identities(plan)["job"]
        self.calls = []
        self.persisted = persisted
        self.failed = failed

    def request(self, host, path, **kwargs):
        self.calls.append((host, path, kwargs))
        if kwargs.get("method") == "POST":
            assert kwargs["query"]["validateOnly"] == "true"
            assert "name" not in kwargs["data"]
            return {
                "name": "projects/qtr-jarvis-prod/locations/us-central1/operations/validation",
                "metadata": {"name": self.job},
            }
        if "/operations/" in path:
            return {"done": True, "error": {"code": 3}} if self.failed else None
        assert path == "v2/" + self.job
        return {"name": self.job, "uid": "persisted"} if self.persisted else None


def test_create_name_only_in_query_not_body(plan):
    request = schema.render(plan)
    assert "name" not in request["data"]
    assert request["query"] == {"jobId": plan["prefix"], "validateOnly": "true"}


def test_ephemeral_operation_and_absent_job_confirm_schema_only(plan):
    api = API(plan)
    result = schema.check(plan, api)
    assert result["accepted"] and result["job_absent"] and result["operation_ephemeral"]
    assert not result["resource_creation_requested"] and not result["runtime_or_IAM_qualified"]
    assert len([v for v in api.calls if v[2].get("method") == "POST"]) == 1


def test_reject_persisted_job_even_after_validateonly_acceptance(plan):
    with pytest.raises(ValueError, match="absent"):
        schema.check(plan, API(plan, persisted=True))


def test_validation_operation_error_is_not_success(plan):
    with pytest.raises(RuntimeError, match="operation failed"):
        schema.check(plan, API(plan, failed=True))


def test_admission_cannot_accept_other_job_payload(plan):
    expected = schema.request_sha(plan)
    changed = copy.deepcopy(plan)
    changed["job_script"] = 'print("changed")'
    assert schema.request_sha(changed) != expected
