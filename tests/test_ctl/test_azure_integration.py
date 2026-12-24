"""Reviewed Azure dispatch, durable intent, identity auth and workflow boundaries."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from typer.testing import CliRunner

from ctl import azure_jobs, azure_sql
from ctl.commands import run
from ctl.main import app
from ctl.research import backends
from ctl.research.scaffold import initialize
from jobs.common.data_access.adapters import _credentials
from jobs.common.data_access.models import Source
from jobs.common.research.api import prepare
from jobs.common.research.fixture import seed
from tests.test_ctl.test_azure_jobs import IMAGE, JOB, fixture

WORKSPACE = "00000000-0000-0000-0000-000000000005"


def contract(accepted):
    return {
        "schema_version": 1,
        "log_workspace_id": WORKSPACE,
        "jobs": {
            accepted.class_name
            if accepted.kind == "batch"
            else f"research-{accepted.class_name}"
            if accepted.kind == "research"
            else accepted.kind: {
                key: getattr(accepted, key) for key in accepted.__dataclass_fields__
            }
        },
    }


def test_reviewed_contract_rejects_missing_wrong_environment_and_unknown_service():
    _, accepted = fixture()
    config = {"RP_ENV": "stage", "RP_AZURE_JOBS_CONFIG": json.dumps(contract(accepted))}
    assert azure_jobs.accepted_job(config, "small") == accepted
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.accepted_job(config | {"RP_ENV": "prod"}, "small")
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.accepted_job(config, "medium")
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.service({"RP_AZURE_BATCH_SERVICE": "automatic-fallback"})


def test_unknown_start_retains_intent_and_blocks_a_second_call(tmp_path):
    _, accepted = fixture()
    target = SimpleNamespace(
        accepted=accepted, start=Mock(side_effect=azure_jobs.SubmissionUnresolved("unknown"))
    )
    receipt = tmp_path / "intent.json"
    with pytest.raises(azure_jobs.SubmissionUnresolved):
        azure_jobs.start_recorded(
            target, ["job", "staging_probe", "--date", "2026-12-24"], {}, receipt
        )
    assert json.loads(receipt.read_text())["status"] == "submitting"
    with pytest.raises(FileExistsError):
        azure_jobs.start_recorded(target, [], {}, receipt)
    assert target.start.call_count == 1


def test_static_authority_cannot_be_overridden_and_parameters_are_checked():
    document, accepted = fixture()
    args = ["job", "build_pnl", "--date", "2026-12-20"]
    for override in (
        {"RP_RESOURCE_CONFIG": "{}"},
        {"AZURE_CLIENT_SECRET": "secret"},
        {"RP_VAR_LOOKBACK_DAYS": "10\nIMAGE=other"},
    ):
        with pytest.raises((azure_jobs.AzureJobError, ValueError)):
            azure_jobs.execution_template(document, accepted, args, override)
    template = azure_jobs.execution_template(
        document, accepted, args, {"RP_VAR_LOOKBACK_DAYS": "500"}
    )
    assert {row["name"]: row["value"] for row in template["containers"][0]["env"]}[
        "RP_VAR_LOOKBACK_DAYS"
    ] == "500"


def test_research_uses_accepted_policy_identity_image_and_exact_run_id(tmp_path, monkeypatch):
    project = tmp_path / "project"
    initialize(project, "alpha", "alice")
    values = seed(tmp_path / "fixture", "alpha", "alice")
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    request = prepare(
        project,
        date(2026, 12, 20),
        image_digest="sha256:" + "a" * 64,
        image_reference=IMAGE,
        seed=17,
    )
    document, base = fixture("medium", "research")
    accepted = replace(base, kind="research", environment="dev")
    environment = {
        row["name"]: row["value"]
        for row in document["properties"]["template"]["containers"][0]["env"]
    }
    # Cloud admission and audit are real PostgreSQL profiles, never fixture SQLite.
    state = json.loads(environment["RP_RESOURCE_CONFIG"])["state"]
    policy = json.loads(values["RP_ANALYSIS_CONFIG"])
    policy["audit"] = state | {"user": "audit_writer"}
    policy["data"]["sources"] = {
        key: state | {"user": "market_reader"} for key in policy["data"]["sources"]
    }
    environment |= {"RP_ENV": "dev", "RP_ANALYSIS_CONFIG": json.dumps(policy)}
    document["tags"]["environment"] = "dev"
    document["properties"]["template"]["containers"][0]["env"] = [
        {"name": key, "value": value} for key, value in environment.items()
    ]
    accepted = replace(accepted, definition_sha256=azure_jobs.definition_fingerprint(document))
    dynamic = {
        "RP_RESEARCH_REQUEST": request.model_dump_json(),
        "RP_IMAGE_DIGEST": request.image_digest,
        "RP_ANALYSIS_MODE": "governed",
        "RP_COST_OWNER": "alice",
        "RP_COST_PROJECT": "alpha",
    }
    args = backends.arguments(request)
    result = azure_jobs.execution_template(document, accepted, args, dynamic)
    assert result["containers"][0]["image"] == IMAGE
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.execution_template(document, accepted, args[:-1] + ["different"], dynamic)
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.execution_template(
            document, accepted, args, dynamic | {"RP_ANALYSIS_CONFIG": "{}"}
        )


def test_logs_are_bounded_and_exact_execution_scoped_and_cancel_sends_json():
    _, accepted = fixture()
    identifier = JOB + "/executions/probe-123"

    def handler(request):
        if request.url.host == "api.loganalytics.azure.com":
            query = json.loads(request.content)["query"]
            assert "probe-123-" in query and "top 100" in query and "ago(24h)" in query
            return httpx.Response(
                200,
                json={
                    "tables": [
                        {"columns": [{"name": "Log_s", "type": "string"}], "rows": [["synthetic"]]}
                    ]
                },
            )
        assert request.url.path.endswith("/executions/probe-123/stop")
        assert json.loads(request.content) == {}
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        jobs = azure_jobs.Jobs(
            accepted, client, lambda: "token", log_token=lambda: "logs", workspace=WORKSPACE
        )
        assert jobs.logs(identifier) == "synthetic"
        assert jobs.cancel(identifier) == "cancelling"
        with pytest.raises(azure_jobs.AzureJobError):
            jobs.logs(JOB + "/executions/quote'injection")


def test_manual_cli_routes_to_new_client_without_aci_or_image_lookup(tmp_path, monkeypatch):
    _, accepted = fixture()
    values = {
        "RP_ENV": "stage",
        "RP_CLOUD": "azure",
        "RP_AZURE_BATCH_SERVICE": "container-apps-jobs",
        "RP_AZURE_JOBS_CONFIG": json.dumps(contract(accepted)),
        "RP_RESOURCE_CONFIG": json.dumps(
            {
                "state": {
                    "plugin": "postgresql",
                    "host": "admission.internal",
                    "database": "admission",
                    "user": "worker",
                    "sslmode": "verify-full",
                    "sslrootcert": "/cert",
                    "credential_env": "TEST_AUTH",
                }
            }
        ),
        "RP_AZURE_INTENT_DIRECTORY": str(tmp_path),
    }
    # The deployment payload validates the whole class inventory, not just the
    # selected class. Supply each separately reviewed target in this fixture.
    jobs = contract(accepted)
    for name in ("medium", "large-memory"):
        _, other = fixture(name)
        jobs["jobs"][name] = contract(other)["jobs"][name]
    values["RP_AZURE_JOBS_CONFIG"] = json.dumps(jobs)
    monkeypatch.setattr(run, "load_env", lambda: values)
    target = SimpleNamespace(accepted=accepted, start=Mock(return_value=JOB + "/executions/exact"))

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(azure_jobs, "connected", connected)
    monkeypatch.setattr(run, "sh", lambda *args: pytest.fail("ACI fallback executed"))
    result = CliRunner().invoke(app, ["run", "pull_ohlcv", "--date", "2026-12-20", "--remote"])
    assert result.exit_code == 0, result.exception
    assert JOB + "/executions/exact" in result.stdout
    assert target.start.call_count == 1
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_managed_database_identity_has_no_password_or_developer_fallback(monkeypatch):
    import sys
    from types import ModuleType

    selected = []

    class Credential:
        def __init__(self, **kwargs):
            selected.append(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_token(self, scope):
            assert scope == "https://ossrdbms-aad.database.windows.net/.default"
            return SimpleNamespace(token="ephemeral")

    fake = ModuleType("azure.identity")
    fake.ManagedIdentityCredential = Credential
    monkeypatch.setitem(sys.modules, "azure.identity", fake)
    source = Source(
        plugin="postgresql", azure_identity=True, azure_managed_identity_client_id=WORKSPACE
    )
    assert _credentials(source, {}) == {"password": "ephemeral"}
    assert selected[0]["client_id"] == WORKSPACE and selected[0]["retry_total"] == 0
    with pytest.raises(ValueError):
        source.model_validate(source.model_dump() | {"credential_env": "INLINE"})


def test_owner_initialization_commits_roles_before_ledger_grants():
    owner, ledger = Mock(), Mock()
    owner.execute.return_value.fetchone.side_effect = [
        None,
        (False, False, False, False, False, False, True),
        (0,),
    ]
    events = []
    owner.commit.side_effect = lambda: events.append("roles-committed")

    def execute(statement, *args):
        assert events == ["roles-committed"]
        result = Mock()
        result.fetchone.return_value = (False, False, False, False)
        return result

    ledger.execute.side_effect = execute
    azure_sql.initialize(
        owner, ledger, {"small": {"name": "worker-small", "object_id": WORKSPACE}}, "admission"
    )
    assert owner.commit.call_count == 1
    sql = " ".join(str(call.args[0]) for call in ledger.execute.call_args_list)
    assert "UPDATE(status)" in sql and "SELECT,INSERT,UPDATE" in sql
    assert "PASSWORD" not in sql


def test_cli_lifecycle_uses_exact_execution_without_submission(monkeypatch):
    from ctl.commands import azure as commands

    seen = []
    target = SimpleNamespace(
        status=lambda identifier: seen.append(("status", identifier)) or "succeeded",
        logs=lambda identifier: seen.append(("logs", identifier)) or "synthetic log",
        cancel=lambda identifier: seen.append(("cancel", identifier)) or "cancelling",
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(
        commands, "load_env", lambda: {"RP_AZURE_BATCH_SERVICE": "container-apps-jobs"}
    )
    monkeypatch.setattr(commands, "connected", connected)
    identifier = JOB + "/executions/exact"
    for action in ("status", "logs", "cancel"):
        result = CliRunner().invoke(app, ["azure", action, identifier, "--resource-class", "small"])
        assert result.exit_code == 0, result.exception
    assert seen == [(action, identifier) for action in ("status", "logs", "cancel")]


def test_candidate_fingerprints_snapshots_without_approving_or_calling_azure(tmp_path):
    from dataclasses import asdict

    from scripts.azure_jobs_contract import candidate

    inventory = {"environment": "stage", "log_workspace_id": WORKSPACE, "jobs": {}}
    for name in ("small", "medium", "large-memory", "probe"):
        document, accepted = fixture(
            "small" if name == "probe" else name, "probe" if name == "probe" else "batch"
        )
        document["id"] = JOB + "-" + name
        accepted = replace(
            accepted, resource_id=document["id"], kind="probe" if name == "probe" else "batch"
        )
        entry = asdict(accepted)
        entry.pop("definition_sha256")
        entry.pop("environment")
        inventory["jobs"][name] = entry
        (tmp_path / (name + ".json")).write_text(json.dumps(document))
    result = candidate(inventory, tmp_path)
    assert result["jobs"]["small"]["definition_sha256"]
    assert "RP_AZURE_BATCH_SERVICE" not in result
    document["id"] = JOB + "-another"
    (tmp_path / "probe.json").write_text(json.dumps(document))
    with pytest.raises(azure_jobs.AzureJobError):
        candidate(inventory, tmp_path)


def test_controller_profile_is_ambient_and_never_replaces_worker_admission():
    document, accepted = fixture()
    controller = {"RP_RESOURCE_CONFIG": "controller-owned-profile"}
    parameters = azure_jobs.batch_parameters(
        controller | {"RP_RESOURCE_CLASS": "small", "RP_VAR_LOOKBACK_DAYS": "500"},
        controller,
        "small",
    )
    assert parameters == {"RP_VAR_LOOKBACK_DAYS": "500"}
    template = azure_jobs.execution_template(
        document,
        accepted,
        ["job", "build_pnl", "--date", "2026-12-20"],
        parameters,
    )
    values = {row["name"]: row["value"] for row in template["containers"][0]["env"]}
    assert json.loads(values["RP_RESOURCE_CONFIG"])["state"]["user"] == "worker"
    with pytest.raises(azure_jobs.AzureJobError, match="static profiles"):
        azure_jobs.batch_parameters({"RP_RESOURCE_CONFIG": "changed"}, controller, "small")


def test_maintained_provider_probe_parameters_are_bounded_and_staging_only():
    document, accepted = fixture()
    args = ["job", "provider_probe", "--date", "2026-12-20"]
    values = {
        "RP_STAGING_PROBE_ID": "native-qualification",
        "RP_PROVIDER_PROBE_MODE": "timeout",
        "RP_PROVIDER_PROBE_ATTEMPT": "1",
        "RP_PROVIDER_PROBE_ALLOCATION_MIB": "256",
    }
    parameters = azure_jobs.batch_parameters(values, {}, "small")
    azure_jobs.execution_template(document, accepted, args, parameters)
    for change in (
        {"RP_PROVIDER_PROBE_ALLOCATION_MIB": "999999"},
        {"RP_PROVIDER_PROBE_ATTEMPT": "3"},
        {"RP_STAGING_PROBE_ID": "../escape"},
    ):
        with pytest.raises(azure_jobs.AzureJobError):
            azure_jobs.execution_template(document, accepted, args, parameters | change)
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.execution_template(
            document, accepted, ["job", "build_pnl", "--date", "2026-12-20"], parameters
        )


def private_config(environment="stage", research=False):
    result = {"RP_ENV": environment, "RP_AZURE_BATCH_SERVICE": "container-apps-jobs"}
    inventory = {"schema_version": 1, "log_workspace_id": WORKSPACE, "jobs": {}}
    entries = [(name, "batch") for name in ("small", "medium", "large-memory")]
    entries += [("small", "probe")]
    if research:
        entries += [(name, "research") for name in ("small", "medium", "large-memory")]
    for name, kind in entries:
        _, accepted = fixture(name, kind)
        accepted = replace(accepted, environment=environment)
        inventory["jobs"].update(contract(accepted)["jobs"])
    result["RP_AZURE_JOBS_CONFIG"] = json.dumps(inventory)
    return result


def test_private_placement_binds_worker_and_controller_roots():
    values = private_config(research=True)
    normalized = azure_jobs.controller_environment(values)
    assert normalized["RP_STORAGE_URI"] == "abfs://artifacts@jarvisfixture.dfs.core.windows.net"
    assert (
        normalized["RP_RESEARCH_STORAGE_URI"]
        == "abfs://research@jarvisfixture.dfs.core.windows.net"
    )
    document, accepted = fixture()
    changed = replace(accepted, storage_uri="abfs://other@jarvisfixture.dfs.core.windows.net")
    with pytest.raises(azure_jobs.AzureJobError):
        azure_jobs.execution_template(
            document, changed, ["job", "build_pnl", "--date", "2026-12-20"]
        )
    inventory = json.loads(values["RP_AZURE_JOBS_CONFIG"])
    inventory["jobs"]["probe"]["storage_uri"] = accepted.storage_uri
    with pytest.raises(azure_jobs.AzureJobError, match="artifact roots"):
        azure_jobs.placement_environment(values | {"RP_AZURE_JOBS_CONFIG": json.dumps(inventory)})


def test_native_auth_does_not_treat_worker_identity_references_as_credentials(monkeypatch):
    import sys
    from types import ModuleType

    selected = []

    class Credential:
        def __init__(self, name, options):
            selected.append((name, options))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_token(self, scope):
            return SimpleNamespace(token="ephemeral")

    fake = ModuleType("azure.identity")
    fake.DefaultAzureCredential = lambda **options: Credential("native", options)
    fake.ManagedIdentityCredential = lambda **options: Credential("managed", options)
    monkeypatch.setitem(sys.modules, "azure.identity", fake)
    config = private_config() | {"RP_AZURE_MANAGED_IDENTITY_CLIENT_ID": WORKSPACE}
    with azure_jobs.connected(config, "small") as jobs:
        assert jobs.token() == "ephemeral"
    assert selected[-1][0] == "native"
    assert selected[-1][1]["exclude_managed_identity_credential"]
    with azure_jobs.connected(config | {"RP_AZURE_CONTROLLER_AUTH": "managed-identity"}, "small"):
        pass
    assert selected[-1][0] == "managed" and selected[-1][1]["client_id"] == WORKSPACE


def test_research_receipt_uses_accepted_private_root_without_worker_credentials(
    tmp_path, monkeypatch
):
    from ctl.research import service

    project = tmp_path / "project"
    initialize(project, "alpha", "alice")
    for key, value in seed(tmp_path / "fixture", "alpha", "alice").items():
        monkeypatch.setenv(key, value)
    request = prepare(
        project,
        date(2026, 12, 20),
        image_digest="sha256:" + "a" * 64,
        image_reference=IMAGE,
        seed=17,
    )
    values = private_config("dev", research=True)
    target = SimpleNamespace(
        accepted=azure_jobs.accepted_job(values, "medium", kind="research"),
        start=Mock(return_value=JOB + "/executions/research-exact"),
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(azure_jobs, "connected", connected)
    record = service.submit(request, IMAGE, "azure", values, tmp_path / "receipt.json")
    assert record["output_uri"].startswith("abfs://research@jarvisfixture.dfs.core.windows.net/")
    assert target.start.call_count == 1
    assert set(target.start.call_args.args[1]) == {
        "RP_RESEARCH_REQUEST",
        "RP_IMAGE_DIGEST",
        "RP_ANALYSIS_MODE",
        "RP_COST_OWNER",
        "RP_COST_PROJECT",
    }


def test_private_artifact_auth_is_nonanonymous_and_context_specific(monkeypatch):
    from jobs.common import storage

    calls = []

    def filesystem(uri, **options):
        calls.append(options)
        return object(), "path"

    monkeypatch.setattr(storage.fsspec.core, "url_to_fs", filesystem)
    monkeypatch.setenv("RP_AZURE_MANAGED_IDENTITY_CLIENT_ID", WORKSPACE)
    monkeypatch.setenv("RP_AZURE_CONTROLLER_AUTH", "default")
    storage._fs_and_path("abfs://research@jarvisfixture.dfs.core.windows.net")
    assert calls[-1]["anon"] is False and calls[-1]["exclude_managed_identity_credential"]
    assert "managed_identity_client_id" not in calls[-1]
    monkeypatch.setenv("RP_AZURE_CONTROLLER_AUTH", "managed-identity")
    storage._fs_and_path("abfs://research@jarvisfixture.dfs.core.windows.net")
    assert calls[-1]["managed_identity_client_id"] == WORKSPACE
    assert calls[-1]["exclude_cli_credential"] and calls[-1]["anon"] is False
