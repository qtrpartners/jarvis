"""Longer reply window remains restricted to exact new VM insertion requests."""

import json
from copy import deepcopy
from datetime import datetime
from importlib import import_module
from pathlib import Path

import pytest

timeouts = import_module("rpc_timeouts")
policy = import_module("lease_policy")


def plan():
    return json.loads((Path(__file__).parent / "plan-private.json").read_text())


@pytest.mark.parametrize("slot", ["control", "feed", "notebook", "watch"])
def test_only_each_exact_reviewed_vm_create_gets_full_reply_window(slot):
    p = plan()
    requests = policy.create_requests(
        p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
    )
    assert timeouts.timeout_for(requests["create-vm-" + slot], p) == 120
    assert timeouts.timeout_for(requests["create-job"], p) == 45


@pytest.mark.parametrize(
    "drift", ["name", "project", "zone", "method", "host", "collection", "action"]
)
def test_other_routes_cannot_inherit_extended_create_timeout(drift):
    p = plan()
    request = deepcopy(
        policy.create_requests(p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00")))[
            "create-vm-control"
        ]
    )
    if drift == "name":
        request["data"]["name"] = "research-prod-control"
    elif drift == "project":
        request["path"] = request["path"].replace(policy.PROJECT, "other-project")
    elif drift == "zone":
        request["path"] = request["path"].replace(policy.ZONE, "other-zone")
    elif drift == "method":
        request["method"] = "GET"
    elif drift == "host":
        request["host"] = "run.googleapis.com"
    elif drift == "collection":
        request["path"] = request["path"].replace("/instances", "/disks")
    else:
        request["path"] += "/start"
    assert timeouts.timeout_for(request, p) == 45
