"""Experimental Container Apps Jobs contract; no deployment or implicit retry."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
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
    kind: str = "batch"
    storage_uri: str | None = None
    scratch_uri: str | None = None

    def __post_init__(self) -> None:
        if (
            self.kind not in {"batch", "research", "probe"}
            or not JOB_ID.fullmatch(self.resource_id)
            or not re.fullmatch(r"[a-f0-9]{64}", self.definition_sha256)
            or not re.fullmatch(
                r"[a-z0-9.-]+\.azurecr\.io/[a-z0-9/_-]+@sha256:[a-f0-9]{64}", self.image
            )
            or self.environment not in {"dev", "stage", "prod"}
        ):
            raise AzureJobError("invalid accepted Azure job identity")
        for uri in (self.storage_uri, self.scratch_uri):
            if uri is not None and not re.fullmatch(
                r"abfs://[a-z0-9-]{3,63}@[a-z0-9]{3,24}\.dfs\.core\.windows\.net", uri
            ):
                raise AzureJobError("invalid private Azure artifact root")
        resource_class(self.class_name)

    def execution_id(self, identifier: str) -> str:
        prefix = self.resource_id + "/executions/"
        if not identifier.lower().startswith(prefix.lower()) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,100}",
            identifier[len(prefix) :],
        ):
            raise AzureJobError("execution belongs to another Azure job")
        return identifier


def execution_template(
    document: dict[str, Any],
    accepted: AcceptedJob,
    args: list[str],
    overrides: dict[str, str] | None = None,
) -> dict:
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
            (
                accepted.storage_uri is not None
                and environment.get("RP_STORAGE_URI") != accepted.storage_uri
            )
            or (
                accepted.scratch_uri is not None
                and environment.get("RP_SCRATCH_URI") != accepted.scratch_uri
            )
            or environment.get("RP_ENV") != accepted.environment
            or environment.get("RP_CLOUD") != "azure"
            or environment.get("RP_RESOURCE_CLASS") != accepted.class_name
        ):
            raise ValueError
        if accepted.kind != "probe":
            AdmissionConfig.from_env(environment)
        effective = dict(environment)
        dynamic = (
            BATCH_PARAMETER_KEYS
            if accepted.kind == "batch"
            else {
                "RP_RESEARCH_REQUEST",
                "RP_IMAGE_DIGEST",
                "RP_ANALYSIS_MODE",
                "RP_COST_OWNER",
                "RP_COST_PROJECT",
            }
        )
        for key, value in (overrides or {}).items():
            if not isinstance(value, str) or "\n" in value or "\r" in value:
                raise ValueError
            if key not in dynamic and environment.get(key) != value:
                raise ValueError
            effective[key] = value
        if accepted.kind == "batch":
            if (
                len(args) not in (4, 5)
                or args[0] != "job"
                or args[1] not in set(CATALOG["jobs"]) | {"provider_probe"}
                or (args[1] == "provider_probe" and accepted.environment != "stage")
                or args[2] != "--date"
                or date.fromisoformat(args[3]).isoformat() != args[3]
                or (len(args) == 5 and args[4] != "--force")
            ):
                raise ValueError
            supplied_probe = PROBE_PARAMETER_KEYS.intersection(overrides or {})
            if supplied_probe:
                if accepted.environment != "stage" or args[1] not in {
                    "staging_probe",
                    "provider_probe",
                }:
                    raise ValueError
                identifier = effective.get("RP_STAGING_PROBE_ID", "")
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", identifier):
                    raise ValueError
                if args[1] == "staging_probe":
                    if supplied_probe - {
                        "RP_STAGING_PROBE_ID",
                        "RP_STAGING_PROBE_MODE",
                    } or effective.get("RP_STAGING_PROBE_MODE", "success") not in {
                        "success",
                        "failure",
                    }:
                        raise ValueError
                else:
                    if "RP_STAGING_PROBE_MODE" in supplied_probe or effective.get(
                        "RP_PROVIDER_PROBE_MODE", "success"
                    ) not in {"success", "failure", "retry", "timeout"}:
                        raise ValueError
                    if effective.get("RP_PROVIDER_PROBE_ATTEMPT", "1") not in {"1", "2"}:
                        raise ValueError
                    allocation = effective.get("RP_PROVIDER_PROBE_ALLOCATION_MIB", "0")
                    if (
                        not re.fullmatch(r"0|[1-9][0-9]{0,5}", allocation)
                        or int(allocation) > shape["memory_gib"] * 1024 - 1024
                    ):
                        raise ValueError
            from ctl.commands._util import deployment_env

            deployment_env(
                {key: value for key, value in effective.items() if key != "RP_RESOURCE_CLASS"}
            )
        elif accepted.kind == "probe":
            if (
                len(args) != 5
                or args[:2] != ["release-probe", "--release-id"]
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", args[2])
                or args[3:] != ["--expected-cloud", "azure"]
                or overrides
            ):
                raise ValueError
        else:
            from jobs.common.analysis import AnalysisPolicy
            from jobs.common.research.models import ResearchRequest

            request = ResearchRequest.model_validate_json(effective["RP_RESEARCH_REQUEST"])
            policy = AnalysisPolicy.from_env(effective)
            if (
                args
                != [
                    "job",
                    "research",
                    "--date",
                    request.run_date.isoformat(),
                    "--run-id",
                    request.run_id,
                ]
                or request.image_digest != accepted.image.rsplit("@", 1)[1]
                or request.image_reference != accepted.image
                or request.resource_class != accepted.class_name
                or (request.environment, request.project, request.actor)
                != (policy.environment, policy.project, policy.principal)
                or effective.get("RP_IMAGE_DIGEST") != request.image_digest
                or effective.get("RP_ANALYSIS_MODE") != "governed"
                or effective.get("RP_COST_OWNER") != request.actor.lower()
                or effective.get("RP_COST_PROJECT") != request.project.lower()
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
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise AzureJobError(
            "Azure job definition or request differs from the accepted contract"
        ) from None
    result = copy.deepcopy(template)
    result["containers"][0]["args"] = list(args)
    if overrides:
        result["containers"][0]["env"] = [
            {"name": key, "value": value} for key, value in sorted(effective.items())
        ]
    return result


class Jobs:
    """A bounded ARM client with externally supplied workload authentication.

    Persist intent before calling start. This client does not retry starts,
    select mutable images, update definitions or grant identities.
    """

    def __init__(
        self,
        accepted: AcceptedJob,
        client: httpx.Client,
        token: Callable[[], str],
        *,
        log_token: Callable[[], str] | None = None,
        workspace: str = "",
    ):
        self.accepted, self.client, self.token = accepted, client, token
        self.log_token, self.workspace = log_token, workspace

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

    def start(self, args: list[str], overrides: dict[str, str] | None = None) -> str:
        _, document = self._request("GET", self.accepted.resource_id)
        request = execution_template(document, self.accepted, args, overrides)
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
        self._request("POST", self.accepted.execution_id(identifier) + "/stop", {})
        return "cancelling"  # Terminal status must be observed separately.

    def logs(self, identifier: str) -> str:
        identifier = self.accepted.execution_id(identifier)
        if not self.log_token or not re.fullmatch(r"[a-fA-F0-9-]{36}", self.workspace):
            raise AzureJobError("Azure log workspace is not configured")
        name = identifier.rsplit("/", 1)[1]
        query = (
            "ContainerAppConsoleLogs_CL | where TimeGenerated > ago(24h) "
            f"| where ContainerGroupName_s == '{name}' "
            f"or ContainerGroupName_s startswith '{name}-' "
            "| top 100 by TimeGenerated desc | order by TimeGenerated asc | project Log_s"
        )
        try:
            with self.client.stream(
                "POST",
                f"https://api.loganalytics.azure.com/v1/workspaces/{self.workspace}/query",
                headers={"Authorization": "Bearer " + self.log_token()},
                json={"query": query, "timespan": "P1D"},
                timeout=30,
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    raise ValueError
                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)
                    if len(content) > 1_048_576:
                        raise ValueError
                result = json.loads(content)
                (table,) = result["tables"]
                if (
                    table["columns"] != [{"name": "Log_s", "type": "string"}]
                    or len(table["rows"]) > 100
                ):
                    raise ValueError
                return "\n".join(str(row[0])[:4096] for row in table["rows"] if len(row) == 1)
        except Exception:
            raise AzureJobError("Azure execution logs unavailable") from None


PROBE_PARAMETER_KEYS = frozenset(
    {
        "RP_STAGING_PROBE_ID",
        "RP_STAGING_PROBE_MODE",
        "RP_PROVIDER_PROBE_MODE",
        "RP_PROVIDER_PROBE_ATTEMPT",
        "RP_PROVIDER_PROBE_ALLOCATION_MIB",
    }
)
BATCH_PARAMETER_KEYS = PROBE_PARAMETER_KEYS | frozenset(
    {
        "RP_DERIVED_KNOWN_AT",
        "RP_DERIVED_MODE",
        "RP_DERIVED_INPUT_PLAN",
        "RP_DERIVED_INPUT_PLAN_URI",
        "RP_VAR_LOOKBACK_DAYS",
    }
)
BATCH_STATIC_KEYS = frozenset(
    {
        "RP_RESOURCE_CONFIG",
        "RP_DATA_ACCESS_CONFIG",
        "RP_DATA_QUARANTINE_CONFIG",
        "RP_DERIVED_POLICY",
        "RP_COST_OWNER",
        "RP_COST_PROJECT",
    }
)


def batch_parameters(
    overrides: dict[str, str], baseline: dict[str, str], class_name: str
) -> dict[str, str]:
    """Keep ambient controller profiles out of per-worker execution templates."""
    selected = {}
    for key, value in overrides.items():
        if key in BATCH_PARAMETER_KEYS:
            selected[key] = value
        elif key == "RP_RESOURCE_CLASS":
            if value != class_name:
                raise AzureJobError("requested Azure resource class differs from accepted job")
        elif key in BATCH_STATIC_KEYS:
            if value != baseline.get(key):
                raise AzureJobError("Azure static profiles require a reviewed job deployment")
        else:
            raise AzureJobError("unsupported Azure per-run setting")
    return selected


def service(config: dict[str, str]) -> str:
    selected = config.get("RP_AZURE_BATCH_SERVICE", "aci")
    if selected not in {"aci", "container-apps-jobs"}:
        raise AzureJobError("unknown Azure batch service")
    return selected


def accepted_job(config: dict[str, str], class_name: str, *, kind: str = "batch") -> AcceptedJob:
    try:
        raw = config["RP_AZURE_JOBS_CONFIG"]
        if len(raw) > 65536:
            raise ValueError
        contract = json.loads(raw)
        if (
            set(contract) != {"schema_version", "jobs", "log_workspace_id"}
            or contract["schema_version"] != 1
        ):
            raise ValueError
        if not re.fullmatch(
            r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", contract["log_workspace_id"]
        ):
            raise ValueError
        if set(contract["jobs"]) - {
            "small",
            "medium",
            "large-memory",
            "probe",
            "research-small",
            "research-medium",
            "research-large-memory",
        }:
            raise ValueError
        entry = contract["jobs"][
            class_name
            if kind == "batch"
            else f"research-{class_name}"
            if kind == "research"
            else kind
        ]
        accepted = AcceptedJob(**entry)
        if not accepted.storage_uri or not accepted.scratch_uri:
            raise ValueError
        if (accepted.environment, accepted.class_name, accepted.kind) != (
            config["RP_ENV"],
            class_name,
            kind,
        ):
            raise ValueError
        return accepted
    except (KeyError, TypeError, ValueError):
        raise AzureJobError("missing or invalid reviewed Azure jobs configuration") from None


def placement_environment(config: dict[str, str]) -> dict[str, str]:
    batches = [accepted_job(config, name) for name in ("small", "medium", "large-memory")]
    probe = accepted_job(config, "small", kind="probe")
    storage = {job.storage_uri for job in batches}
    scratch = {job.scratch_uri for job in batches}
    if (
        len(storage) != 1
        or len(scratch) != 1
        or probe.storage_uri != batches[0].scratch_uri
        or probe.scratch_uri != batches[0].scratch_uri
    ):
        raise AzureJobError("Azure artifact roots differ across accepted job classes")
    result = {
        "RP_AZURE_JOBS_STORAGE_URI": batches[0].storage_uri or "",
        "RP_AZURE_JOBS_SCRATCH_URI": batches[0].scratch_uri or "",
    }
    contract = json.loads(config["RP_AZURE_JOBS_CONFIG"])
    research = [name for name in contract["jobs"] if name.startswith("research-")]
    if research:
        targets = [
            accepted_job(config, name.removeprefix("research-"), kind="research")
            for name in research
        ]
        if (
            len(targets) != 3
            or len({job.storage_uri for job in targets}) != 1
            or any(job.scratch_uri != batches[0].scratch_uri for job in targets)
        ):
            raise AzureJobError("research requires consistent, separately accepted artifact roots")
        result["RP_AZURE_JOBS_RESEARCH_URI"] = targets[0].storage_uri or ""
    return result


def controller_environment(config: dict[str, str]) -> dict[str, str]:
    placement = placement_environment(config)
    result = config | {
        "RP_STORAGE_URI": placement["RP_AZURE_JOBS_STORAGE_URI"],
        "RP_SCRATCH_URI": placement["RP_AZURE_JOBS_SCRATCH_URI"],
    }
    if placement.get("RP_AZURE_JOBS_RESEARCH_URI"):
        result["RP_RESEARCH_STORAGE_URI"] = placement["RP_AZURE_JOBS_RESEARCH_URI"]
    return result


@contextmanager
def connected(config: dict[str, str], class_name: str, *, kind: str = "batch") -> Iterator[Jobs]:
    from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

    accepted = accepted_job(config, class_name, kind=kind)
    credential: DefaultAzureCredential | ManagedIdentityCredential
    mode = config.get("RP_AZURE_CONTROLLER_AUTH", "default")
    if mode == "managed-identity":
        credential = ManagedIdentityCredential(
            client_id=config.get("RP_AZURE_MANAGED_IDENTITY_CLIENT_ID") or None,
            connection_timeout=5,
            read_timeout=5,
            retry_total=0,
        )
    elif mode == "default":
        # Native controllers authenticate as the operator, independently of the
        # managed-identity references inside a deployed worker configuration.
        credential = DefaultAzureCredential(
            exclude_managed_identity_credential=True, exclude_interactive_browser_credential=True
        )
    else:
        raise AzureJobError("unknown Azure controller authentication mode")
    with credential, httpx.Client(trust_env=False) as client:
        workspace = json.loads(config["RP_AZURE_JOBS_CONFIG"])["log_workspace_id"]
        yield Jobs(
            accepted,
            client,
            lambda: credential.get_token(MANAGEMENT + "/.default").token,
            log_token=lambda: credential.get_token("https://api.loganalytics.io/.default").token,
            workspace=workspace,
        )


def request_fingerprint(args: list[str], overrides: dict[str, str], *, retry: bool = False) -> str:
    selected = dict(overrides)
    if (
        retry
        and args[:2] == ["job", "provider_probe"]
        and selected.get("RP_PROVIDER_PROBE_MODE") == "retry"
    ):
        selected.pop("RP_PROVIDER_PROBE_ATTEMPT", None)
    return hashlib.sha256(
        json.dumps({"args": args, "overrides": selected}, sort_keys=True).encode()
    ).hexdigest()


def retry_failed_recorded(
    jobs: Jobs,
    args: list[str],
    overrides: dict[str, str],
    previous: Path,
    receipt: Path,
) -> str:
    """A new start needs a matching intent and native confirmation of exact failure."""
    from jobs.common.private_files import assert_private

    if receipt.exists() or receipt.is_symlink():
        raise FileExistsError("Azure attempt intent already exists")
    try:
        assert_private(previous)
        if previous.is_symlink() or not previous.is_file() or previous.stat().st_size > 65536:
            raise ValueError
        record = json.loads(previous.read_text())
        if (
            record["status"] != "submitted"
            or record["job"] != jobs.accepted.resource_id
            or record["definition_sha256"] != jobs.accepted.definition_sha256
            or record["retry_request_sha256"] != request_fingerprint(args, overrides, retry=True)
            or jobs.status(jobs.accepted.execution_id(record["identifier"])) != "failed"
        ):
            raise ValueError
    except (ValueError, KeyError, OSError, TypeError):
        raise AzureJobError(
            "retry requires a matching, natively confirmed failed execution"
        ) from None
    return start_recorded(jobs, args, overrides, receipt)


def start_recorded(jobs: Jobs, args: list[str], overrides: dict[str, str], receipt: Path) -> str:
    """The durable intent precedes the single start. Existing intent forbids retry."""
    from ctl.research.service import persist

    receipt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt.touch(mode=0o600, exist_ok=False)
    record = {
        "schema_version": 1,
        "status": "submitting",
        "job": jobs.accepted.resource_id,
        "definition_sha256": jobs.accepted.definition_sha256,
        "request_sha256": request_fingerprint(args, overrides),
        "retry_request_sha256": request_fingerprint(args, overrides, retry=True),
    }
    persist(receipt, record)
    identifier = jobs.start(args, overrides)
    persist(receipt, record | {"status": "submitted", "identifier": identifier})
    return identifier
