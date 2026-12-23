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
