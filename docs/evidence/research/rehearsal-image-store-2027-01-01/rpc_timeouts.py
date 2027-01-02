"""Bound the initial HTTP reply window for only the five reviewed VM creates."""

from importlib import import_module

policy = import_module("rehearsal_policy")


VM_CREATE_REPLY_SECONDS = 180
DEFAULT_REPLY_SECONDS = 45


def timeout_for(request, plan):
    if (
        request.get("method", "GET") == "POST"
        and request["host"] == "compute.googleapis.com"
        and request["path"]
        == "compute/v1/projects/" + policy.PROJECT + "/zones/" + policy.ZONE + "/instances"
        and request.get("data", {}).get("name") in policy.identity(plan)["vms"].values()
    ):
        return VM_CREATE_REPLY_SECONDS
    return DEFAULT_REPLY_SECONDS
