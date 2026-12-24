"""Experimental Container Apps Jobs contract; no deployment or implicit retry."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from ctl.commands._util import DEPLOYMENT_ENV_KEYS
from jobs.common.resources import CATALOG, AdmissionConfig, resource_class

API_VERSION = "2025-07-01"
MANAGEMENT = "https://management.azure.com"
JOB_ID = re.compile(
    r"/subscriptions/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"/resourceGroups/[A-Za-z0-9_-]{1,90}"
    r"/providers/Microsoft\.App/jobs/[a-z][a-z0-9-]{1,58}",
    re.IGNORECASE,
)
ENTRYPOINT = ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]


class AzureJobError(RuntimeError):
    """Safe failure without credentials, provider body or query data."""


class SubmissionUnresolved(AzureJobError):
    """A start may have succeeded; reconcile this intent before another start."""


def definition_fingerprint(document: dict[str, Any]) -> str:
    properties = document.get("properties", {})
    selected = {
        "id": document.get("id", "").lower(),
        "identity": document.get("identity"),
        "tags": document.get("tags"),
        "properties": {
            key: properties.get(key)
            for key in (
                "environmentId",
                "workloadProfileName",
                "configuration",
                "template",
            )
        },
    }
    return hashlib.sha256(
        json.dumps(selected, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass(frozen=True)
class AcceptedJob:
    resource_id: str
    definition_sha256: str
    image: str
    class_name: str
    environment: str

    def __post_init__(self) -> None:
        if (
            not JOB_ID.fullmatch(self.resource_id)
            or not re.fullmatch(r"[a-f0-9]{64}", self.definition_sha256)
            or not re.fullmatch(
                r"[a-z0-9.-]+\.azurecr\.io/[a-z0-9/_-]+@sha256:[a-f0-9]{64}", self.image
            )
            or self.environment not in {"dev", "stage", "prod"}
        ):
            raise AzureJobError("invalid accepted Azure job identity")
        resource_class(self.class_name)

    def execution_id(self, identifier: str) -> str:
        prefix = self.resource_id + "/executions/"
        if not identifier.lower().startswith(prefix.lower()) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,100}",
            identifier[len(prefix) :],
        ):
            raise AzureJobError("execution belongs to another Azure job")
        return identifier


def execution_template(document: dict[str, Any], accepted: AcceptedJob, args: list[str]) -> dict:
    """Only registered job arguments vary; every other setting stays accepted."""
    try:
        shape = resource_class(accepted.class_name)
        properties = document["properties"]
        config = properties["configuration"]
        template = properties["template"]
        (container,) = template["containers"]
        identity = document["identity"]
        scope = accepted.resource_id.split("/providers/", 1)[0].lower()
        if (
            document["id"].lower() != accepted.resource_id.lower()
            or definition_fingerprint(document) != accepted.definition_sha256
            or properties["provisioningState"] != "Succeeded"
            or not properties.get("environmentId", "")
            .lower()
            .startswith(scope + "/providers/microsoft.app/managedenvironments/")
            or not properties.get("workloadProfileName")
            or config["triggerType"] != "Manual"
            or config["replicaRetryLimit"] != 0
            or config["replicaTimeout"] != shape["timeout_seconds"] + 30
            or config["manualTriggerConfig"] != {"parallelism": 1, "replicaCompletionCount": 1}
            or config.get("secrets")
            or identity["type"] != "UserAssigned"
            or len(identity["userAssignedIdentities"]) != 1
            or document.get("tags", {}).get("environment") != accepted.environment
            or set(template) != {"containers"}
            or set(container) - {"name", "image", "command", "args", "env", "resources"}
            or container["command"] != ENTRYPOINT
            or container["image"] != accepted.image
            or container["resources"] != {"cpu": shape["cpu"], "memory": f"{shape['memory_gib']}Gi"}
        ):
            raise ValueError
        environment = {}
        for entry in container["env"]:
            name, value = entry["name"], entry["value"]
            if (
                set(entry) != {"name", "value"}
                or name in environment
                or name not in DEPLOYMENT_ENV_KEYS | {"RP_RESOURCE_CLASS"}
                or not isinstance(value, str)
            ):
                raise ValueError
            environment[name] = value
        if (
            environment.get("RP_ENV") != accepted.environment
            or environment.get("RP_CLOUD") != "azure"
            or environment.get("RP_RESOURCE_CLASS") != accepted.class_name
        ):
            raise ValueError
        AdmissionConfig.from_env(environment)
        if (
            len(args) not in (4, 5)
            or args[0] != "job"
            or args[1] not in CATALOG["jobs"]
            or args[2] != "--date"
            or date.fromisoformat(args[3]).isoformat() != args[3]
            or (len(args) == 5 and args[4] != "--force")
        ):
            raise ValueError
        if len(config["registries"]) != 1:
            raise ValueError
        for registry in config["registries"]:
            if (
                set(registry) != {"server", "identity"}
                or registry["server"] != accepted.image.split("/", 1)[0]
                or registry["identity"] not in identity["userAssignedIdentities"]
            ):
                raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError):
        raise AzureJobError(
            "Azure job definition or request differs from the accepted contract"
        ) from None
    result = copy.deepcopy(template)
    result["containers"][0]["args"] = list(args)
    return result


class Jobs:
    """A bounded ARM client with externally supplied workload authentication.

    Persist intent before calling start. This client does not retry starts,
    select mutable images, update definitions or grant identities.
    """

    def __init__(self, accepted: AcceptedJob, client: httpx.Client, token: Callable[[], str]):
        self.accepted, self.client, self.token = accepted, client, token

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        try:
            token = self.token()
            if not isinstance(token, str) or not token:
                raise ValueError
        except Exception:
            raise AzureJobError("Azure workload authentication unavailable") from None
        try:
            with self.client.stream(
                method,
                MANAGEMENT + path,
                params={"api-version": API_VERSION},
                headers={"Authorization": "Bearer " + token},
                json=body,
                timeout=30,
                follow_redirects=False,
            ) as response:
                if response.status_code not in (200, 202):
                    if method == "POST":
                        raise SubmissionUnresolved("Azure mutation outcome requires reconciliation")
                    raise AzureJobError("Azure job read failed")
                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)
                    if len(content) > 1_048_576:
                        raise ValueError
                parsed = json.loads(content) if content else {}
                if not isinstance(parsed, dict):
                    raise ValueError
                return response.status_code, parsed
        except (httpx.HTTPError, ValueError):
            if method == "POST":
                raise SubmissionUnresolved(
                    "Azure mutation outcome requires reconciliation"
                ) from None
            raise AzureJobError("Azure job read unavailable or invalid") from None

    def start(self, args: list[str]) -> str:
        _, document = self._request("GET", self.accepted.resource_id)
        request = execution_template(document, self.accepted, args)
        status, response = self._request("POST", self.accepted.resource_id + "/start", request)
        if (
            status != 200
            or not isinstance(response, dict)
            or not isinstance(response.get("id"), str)
        ):
            raise SubmissionUnresolved(
                "Azure start has no exact execution identity; reconcile before retry"
            )
        try:
            return self.accepted.execution_id(response["id"])
        except AzureJobError:
            raise SubmissionUnresolved(
                "Azure start returned an unexpected execution identity"
            ) from None

    def status(self, identifier: str) -> str:
        identifier = self.accepted.execution_id(identifier)
        # The pinned API exposes the job execution list. A missing row in this
        # bounded page is unknown, never an inferred success or pending state.
        _, inventory = self._request("GET", self.accepted.resource_id + "/executions")
        try:
            rows = inventory["value"]
            if not isinstance(rows, list) or len(rows) > 1000:
                raise ValueError
            matches = [row for row in rows if row["id"].lower() == identifier.lower()]
            if len(matches) != 1:
                raise ValueError
            execution = matches[0]
            return {
                "Processing": "pending",
                "Running": "running",
                "Succeeded": "succeeded",
                "Failed": "failed",
                "Stopped": "cancelled",
            }[execution["properties"]["status"]]
        except (AttributeError, KeyError, TypeError, ValueError):
            raise AzureJobError("Azure execution state is unknown") from None

    def cancel(self, identifier: str) -> str:
        self._request("POST", self.accepted.execution_id(identifier) + "/stop")
        return "cancelling"  # Terminal status must be observed separately.
