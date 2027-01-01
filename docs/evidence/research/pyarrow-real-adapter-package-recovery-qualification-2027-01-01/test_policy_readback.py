"""Ordering is harmless; missing/added members or changed conditions fail closed."""

from copy import deepcopy
from importlib import import_module

import pytest

policy = import_module("policy_readback")


def fixture():
    return {
        "etag": "old",
        "version": 3,
        "bindings": [
            {
                "role": "roles/artifactregistry.reader",
                "members": ["serviceAccount:a@example.test", "serviceAccount:b@example.test"],
            },
            {"role": "roles/viewer", "members": ["group:ops@example.test"]},
        ],
    }


def test_member_binding_order_and_new_etag_preserve_exact_permissions():
    expected = fixture()
    actual = deepcopy(expected)
    actual["bindings"].reverse()
    actual["bindings"][1]["members"].reverse()
    actual.update(etag="new", version=1)
    assert policy.verify(expected, actual)


@pytest.mark.parametrize(
    "change", ["remove-member", "add-member", "role", "condition", "audit", "etag"]
)
def test_permission_or_readback_drift_refused(change):
    expected = fixture()
    actual = deepcopy(expected)
    if change == "remove-member":
        actual["bindings"][0]["members"].pop()
    elif change == "add-member":
        actual["bindings"][0]["members"].append("allUsers")
    elif change == "role":
        actual["bindings"][0]["role"] = "roles/owner"
    elif change == "condition":
        actual["bindings"][0]["condition"] = {"expression": "true"}
    elif change == "audit":
        actual["auditConfigs"] = [{"service": "allServices"}]
    else:
        actual.pop("etag")
    with pytest.raises(ValueError):
        policy.verify(expected, actual)


def test_condition_content_preserved_and_version3_required():
    expected = fixture()
    expected["bindings"][0]["condition"] = {
        "title": "limited",
        "expression": "request.time < timestamp('2027-01-01T03:30:00Z')",
    }
    actual = deepcopy(expected)
    actual["etag"] = "new"
    assert policy.verify(expected, actual)
    actual["version"] = 1
    with pytest.raises(ValueError):
        policy.verify(expected, actual)
