"""Offline ARM fixtures: immutable definitions and unresolved-start semantics."""

import copy
import json

import httpx
import pytest

from ctl.azure_jobs import (
    API_VERSION,
    ENTRYPOINT,
    AcceptedJob,
    AzureJobError,
    Jobs,
    SubmissionUnresolved,
    definition_fingerprint,
    execution_template,
)
from jobs.common.resources import resource_class

SCOPE = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/jarvis-stage"
JOB = SCOPE + "/providers/Microsoft.App/jobs/research-small"
IDENTITY = SCOPE + "/providers/Microsoft.ManagedIdentity/userAssignedIdentities/job"
IMAGE = "jarvis.azurecr.io/runtime@sha256:" + "a" * 64


def fixture(class_name="small", kind="batch"):
    shape = resource_class(class_name)
    env = {
        "RP_ENV": "stage",
        "RP_CLOUD": "azure",
        "RP_RESOURCE_CLASS": class_name,
        "RP_STORAGE_URI": "abfs://"
        + ("research" if kind == "research" else "scratch" if kind == "probe" else "artifacts")
        + "@jarvisfixture.dfs.core.windows.net",
        "RP_SCRATCH_URI": "abfs://scratch@jarvisfixture.dfs.core.windows.net",
        "RP_RESOURCE_CONFIG": json.dumps(
            {
                "state": {
                    "plugin": "postgresql",
                    "host": "admission.internal",
                    "database": "admission",
                    "user": "worker",
                    "sslmode": "verify-full",
                    "sslrootcert": "/etc/jarvis/ca.pem",
                    "credential_env": "LEDGER_PASSWORD",
                }
            }
        ),
    }
    document = {
        "id": JOB,
        "identity": {"type": "UserAssigned", "userAssignedIdentities": {IDENTITY: {}}},
        "tags": {"environment": "stage"},
        "properties": {
            "provisioningState": "Succeeded",
            "environmentId": SCOPE + "/providers/Microsoft.App/managedEnvironments/jarvis-stage",
            "workloadProfileName": "reviewed-dedicated-profile",
            "configuration": {
                "triggerType": "Manual",
                "replicaRetryLimit": 0,
                "replicaTimeout": shape["timeout_seconds"] + 30,
                "manualTriggerConfig": {"parallelism": 1, "replicaCompletionCount": 1},
                "registries": [{"server": "jarvis.azurecr.io", "identity": IDENTITY}],
            },
            "template": {
                "containers": [
                    {
                        "name": "worker",
                        "image": IMAGE,
                        "command": ENTRYPOINT,
                        "args": ["job", "staging_probe", "--date", "2026-12-24"],
                        "resources": {"cpu": shape["cpu"], "memory": f"{shape['memory_gib']}Gi"},
                        "env": [{"name": key, "value": value} for key, value in env.items()],
                    }
                ]
            },
        },
    }
    return document, AcceptedJob(
        JOB,
        definition_fingerprint(document),
        IMAGE,
        class_name,
        "stage",
        kind,
        env["RP_STORAGE_URI"],
        env["RP_SCRATCH_URI"],
    )


@pytest.mark.parametrize("name", ["small", "medium", "large-memory"])
def test_each_class_retains_the_entire_pinned_template(name):
    document, accepted = fixture(name)
    original = copy.deepcopy(document)
    request = execution_template(document, accepted, ["job", "build_pnl", "--date", "2026-12-20"])
    assert document == original
    expected = copy.deepcopy(original["properties"]["template"])
    expected["containers"][0]["args"] = ["job", "build_pnl", "--date", "2026-12-20"]
    assert request == expected


@pytest.mark.parametrize("field", ["image", "command", "resources", "env"])
def test_definition_drift_prevents_submission(field):
    document, accepted = fixture()
    document["properties"]["template"]["containers"][0][field] = "changed"
    with pytest.raises(AzureJobError, match="accepted contract"):
        execution_template(document, accepted, ["job", "build_pnl", "--date", "2026-12-20"])


@pytest.mark.parametrize(
    "args",
    [
        ["python", "-c", "print(1)"],
        ["job", "unknown", "--date", "2026-12-20"],
        ["job", "build_pnl", "--date", "invalid"],
        ["job", "build_pnl", "--date", "2026-12-20", "--image=other"],
    ],
)
def test_unregistered_or_inline_requests_fail(args):
    document, accepted = fixture()
    with pytest.raises(AzureJobError):
        execution_template(document, accepted, args)


def test_even_newly_fingerprinted_unsafe_definitions_are_rejected():
    for field, value in [("replicaRetryLimit", 2), ("secrets", [{"name": "password"}])]:
        document, _ = fixture()
        document["properties"]["configuration"][field] = value
        accepted = AcceptedJob(JOB, definition_fingerprint(document), IMAGE, "small", "stage")
        with pytest.raises(AzureJobError):
            execution_template(document, accepted, ["job", "build_pnl", "--date", "2026-12-20"])


def test_exact_start_status_cancel_and_no_redirects():
    document, accepted = fixture()
    identifier = JOB + "/executions/probe-123"
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.params["api-version"] == API_VERSION
        if request.method == "GET" and request.url.path == JOB:
            return httpx.Response(200, json=document)
        if request.url.path.endswith("/start"):
            assert json.loads(request.content)["containers"][0]["image"] == IMAGE
            return httpx.Response(200, json={"id": identifier})
        if request.url.path.endswith("/stop"):
            return httpx.Response(202)
        assert request.url.path == JOB + "/executions"
        return httpx.Response(
            200, json={"value": [{"id": identifier, "properties": {"status": "Succeeded"}}]}
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        jobs = Jobs(accepted, client, lambda: "fixture-token")
        assert jobs.start(["job", "build_pnl", "--date", "2026-12-20"]) == identifier
        assert jobs.status(identifier) == "succeeded"
        assert jobs.cancel(identifier) == "cancelling"
        with pytest.raises(AzureJobError):
            jobs.cancel(JOB.replace("jarvis-stage", "jarvis-prod") + "/executions/other")
    assert len(calls) == 4


@pytest.mark.parametrize("outcome", ["accepted", "connection_lost", "malformed", "redirect"])
def test_ambiguous_start_is_never_retried(outcome):
    document, accepted = fixture()
    posts = []

    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json=document)
        posts.append(request)
        if outcome == "connection_lost":
            raise httpx.ReadTimeout("private provider detail")
        if outcome == "malformed":
            return httpx.Response(200, text="private provider detail")
        if outcome == "redirect":
            return httpx.Response(307, headers={"Location": "https://other.example/start"})
        return httpx.Response(202, headers={"Location": "https://management.azure.com/operation"})

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(SubmissionUnresolved) as error,
    ):
        Jobs(accepted, client, lambda: "fixture-token").start(
            ["job", "build_pnl", "--date", "2026-12-20"],
        )
    assert len(posts) == 1
    assert "private provider detail" not in str(error.value)


@pytest.mark.parametrize(
    "inventory",
    [
        {"value": [], "nextLink": "https://other.example/page"},
        {"value": [{"id": JOB + "/executions/probe", "properties": {"status": "Unknown"}}]},
        {"value": "invalid"},
    ],
)
def test_missing_or_unknown_status_cannot_become_success(inventory):
    _, accepted = fixture()
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=inventory)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(AzureJobError, match="unknown"),
    ):
        Jobs(accepted, client, lambda: "fixture-token").status(JOB + "/executions/probe")
    assert len(calls) == 1
