import copy
import json
from datetime import datetime
from pathlib import Path

import pytest

import diagnostic_policy as policy

PLAN = json.loads((Path(__file__).parent / "plan-draft-private.json").read_text())
START = datetime.fromisoformat("2027-01-01T16:30:00+00:00")


def test_comparison_has_private_same_SA_image_hardware_and_only_inert_payload():
    requests = policy.requests(PLAN, START)
    small, large = requests["create-small"]["data"], requests["create-large"]["data"]
    assert (
        len(json.dumps(large, sort_keys=True, separators=(",", ":")).encode()) == 157547
    )
    assert len(small["disks"]) == 1 and small["disks"][0]["autoDelete"] is True
    assert small["scheduling"]["instanceTerminationAction"] == "DELETE"
    assert (
        policy.epoch(small["scheduling"]["terminationTime"]) - START
    ).total_seconds() == 900
    assert small["networkInterfaces"] == large["networkInterfaces"]
    assert not any(n.get("accessConfigs") for n in small["networkInterfaces"])
    assert small["serviceAccounts"] == large["serviceAccounts"]
    assert large["metadata"]["items"][-1]["value"].splitlines()[:2] == [
        "#!/bin/sh",
        "exit 0",
    ]
    assert set(large["metadata"]["items"][-1]["value"].splitlines()[2][1:]) == {"X"}


@pytest.mark.parametrize(
    "field,value",
    [
        ("phase_cap_USD", "1.00"),
        ("global_cap_USD", "30.00"),
        ("retained_prior_reservations_USD", "0.00"),
        ("automatic_retry", True),
        ("original_changes_authorized", True),
        ("full_rehearsal_authorized", True),
        ("provider_DELETE_seconds", 1800),
        ("phase_seconds", 3600),
    ],
)
def test_scope_or_budget_cannot_expand(field, value):
    p = copy.deepcopy(PLAN)
    p[field] = value
    with pytest.raises(ValueError):
        policy.validate(p)


def test_expired_window_does_not_authorize_start():
    with pytest.raises(ValueError):
        policy.requests(PLAN, policy.epoch(PLAN["start_before"]))


def test_metadata_is_scoped_and_non_executing():
    large = policy.requests(PLAN, START)["create-large"]["data"]
    vm = {
        "name": policy.ids(PLAN)["vms"]["small"],
        "id": "123456789",
        "metadata": {"fingerprint": "fresh"},
    }
    ledger = {"vm/" + vm["name"]: vm["id"]}
    assert (
        policy.metadata_request(PLAN, vm, large["metadata"], ledger, START)["data"][
            "fingerprint"
        ]
        == "fresh"
    )
    vm["id"] = PLAN["protected_original_vm_ids"][0]
    with pytest.raises(ValueError):
        policy.metadata_request(PLAN, vm, large["metadata"], ledger, START)


def test_metadata_rejects_appended_executable_or_an_extra_item():
    large = policy.requests(PLAN, START)["create-large"]["data"]
    vm = {
        "name": policy.ids(PLAN)["vms"]["small"],
        "id": "123456789",
        "metadata": {"fingerprint": "fresh"},
    }
    for extra in [
        {"key": "shutdown-script", "value": "touch /tmp/no"},
        {"key": "startup-script", "value": "#!/bin/sh\nexit 0\n#XX\ntouch /tmp/no\n"},
    ]:
        metadata = copy.deepcopy(large["metadata"])
        metadata["items"].append(extra)
        with pytest.raises(ValueError):
            policy.metadata_request(
                PLAN, vm, metadata, {"vm/" + vm["name"]: vm["id"]}, START
            )


@pytest.mark.parametrize(
    "key",
    [
        "network",
        "subnetwork",
        "iap_tags",
        "image",
        "protected_original_vm_ids",
        "protected_original_disk_ids",
        "gcloud",
    ],
)
def test_parent_binding_cannot_drift(key):
    plan = copy.deepcopy(PLAN)
    plan[key] = "drift"
    with pytest.raises(ValueError):
        policy.validate(plan)


def test_cleanup_rejects_original_wrong_id_and_attached_disk():
    name = policy.ids(PLAN)["vms"]["small"]
    resource = {"name": name, "id": "123456789"}
    ledger = {"disk/" + name: "123456789"}
    assert policy.cleanup_request(PLAN, "disk", resource, ledger)["method"] == "DELETE"
    for bad in [
        {**resource, "id": "changed"},
        {**resource, "users": ["attached"]},
        {**resource, "id": PLAN["protected_original_disk_ids"][0]},
    ]:
        with pytest.raises(ValueError):
            policy.cleanup_request(PLAN, "disk", bad, ledger)
