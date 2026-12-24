"""Image-only revisions for the supported single-container Fargate contract."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

REQUEST_FIELDS = frozenset(
    {
        "jobDefinitionName",
        "type",
        "parameters",
        "schedulingPriority",
        "retryStrategy",
        "containerProperties",
        "timeout",
        "tags",
        "propagateTags",
        "platformCapabilities",
        "consumableResourceProperties",
    }
)
RESPONSE_FIELDS = frozenset(
    {"jobDefinitionArn", "revision", "status", "containerOrchestrationType"}
)
OTHER_BACKENDS = frozenset({"ecsProperties", "eksProperties", "nodeProperties"})


def exact_definition(value: str, *, region: str | None = None) -> str:
    """A mutable definition name is never an accepted runtime selection."""
    match = re.fullmatch(
        r"arn:aws:batch:([a-z]{2}(?:-[a-z]+)+-[0-9]):([0-9]{12}):"
        r"job-definition/([A-Za-z0-9_-]{1,128}):([1-9][0-9]*)",
        value,
    )
    if match is None or (region is not None and match[1] != region):
        raise ValueError("AWS dispatch requires an exact account/region/revision ARN")
    return value


def accepted_definition(current: dict[str, Any], arn: str, image: str) -> None:
    """Prove Terraform's selected revision is active and uses this exact digest."""
    exact_definition(arn)
    if (
        current.get("jobDefinitionArn") != arn
        or current.get("status") != "ACTIVE"
        or current.get("containerProperties", {}).get("image", "").split("@")[-1]
        != image.split("@")[-1]
        or current.get("containerProperties", {}).get("image", "").split("@", 1)[0].split(":")[0]
        != image.split("@", 1)[0].split(":")[0]
    ):
        raise ValueError("selected AWS revision differs from the accepted application image")
    image_revision(current, image)  # Also reject unsupported registration schemas.


def image_revision(current: dict[str, Any], image: str) -> dict[str, Any]:
    """Preserve every supported setting and fail closed on an unsupported definition.

    A response is not a registration request. Dropping unknown fields silently can
    remove identities, network restrictions or execution settings on promotion.
    """
    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("AWS Batch promotion requires an immutable image reference")
    if (
        current.get("type") != "container"
        or current.get("platformCapabilities") != ["FARGATE"]
        or not isinstance(current.get("containerProperties"), dict)
        or any(current.get(field) for field in OTHER_BACKENDS)
        or set(current) - REQUEST_FIELDS - RESPONSE_FIELDS - OTHER_BACKENDS
    ):
        raise ValueError("unsupported AWS Batch definition; review its registration schema")
    result = deepcopy({key: value for key, value in current.items() if key in REQUEST_FIELDS})
    if not result.get("jobDefinitionName") or not result["containerProperties"].get("image"):
        raise ValueError("incomplete AWS Batch definition")
    result["containerProperties"]["image"] = image
    return result
