"""Compare IAM permission content while retaining all members and conditions."""

import copy
import json


def ordered(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def canonical_policy(value):
    result = copy.deepcopy(value)
    # Server etags change on a successful write. Version may fall to 1 for an
    # unconditional policy; condition-bearing policies are checked separately.
    result.pop("etag", None)
    result.pop("version", None)
    result["bindings"] = sorted(
        [{**b, "members": sorted(b.get("members", []))} for b in result.get("bindings", [])],
        key=ordered,
    )
    return result


def verify(expected, actual):
    if canonical_policy(expected) != canonical_policy(actual):
        raise ValueError("IAM permission content differs from exact requested policy")
    if any(b.get("condition") for b in actual.get("bindings", [])) and actual.get("version") != 3:
        raise ValueError("Condition-bearing policy requires version3 readback")
    if not actual.get("etag"):
        raise ValueError("Server policy etag required")
    return True
