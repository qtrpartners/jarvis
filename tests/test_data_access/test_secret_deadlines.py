"""Deadline/retry/close contracts at each supported SDK boundary."""

from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import pytest

from jobs.common import cloud


def test_gcp_rpc_gets_only_remaining_time_and_disables_implicit_retries(monkeypatch):
    from google.cloud import secretmanager

    now = [10.0]
    seen = {}

    class Client:
        def __init__(self):
            now[0] += 0.25
            self.transport = SimpleNamespace(close=lambda: seen.update(closed=True))

        def access_secret_version(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(payload=SimpleNamespace(data=b"synthetic"))

    monkeypatch.setattr(cloud, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(secretmanager, "SecretManagerServiceClient", Client)
    assert cloud.fetch_secret("gcp", "key", {"RP_PROJECT_ID": "fixture"}, timeout=1) == "synthetic"
    assert seen == {
        "closed": True,
        "request": {"name": "projects/fixture/secrets/key/versions/latest"},
        "retry": None,
        "timeout": 0.75,
    }


def test_aws_transport_and_credential_stage_share_the_outer_worker_bound(monkeypatch):
    import boto3

    seen = {}

    class Client:
        def get_secret_value(self, **kwargs):
            seen.update(kwargs)
            return {"SecretString": "synthetic"}

        def close(self):
            seen["closed"] = True

    def create(service, **kwargs):
        seen.update(service=service, **kwargs)
        return Client()

    monkeypatch.setattr(boto3, "client", create)
    assert cloud.fetch_secret("aws", "key", {"RP_REGION": "fixture"}, timeout=0.5) == "synthetic"
    assert 0 < seen["config"].connect_timeout <= 0.5
    assert seen["config"].read_timeout == seen["config"].connect_timeout
    assert seen["config"].retries == {"total_max_attempts": 1}
    assert seen["SecretId"] == "key" and seen["closed"]


def test_azure_auth_and_transport_bounds_and_deterministic_close(monkeypatch):
    seen = {}
    identity = ModuleType("azure.identity")
    secrets = ModuleType("azure.keyvault.secrets")

    class Credential:
        def __init__(self, **kwargs):
            seen["identity"] = kwargs

        def close(self):
            seen["identity_closed"] = True

    class Client:
        def __init__(self, **kwargs):
            seen["transport"] = kwargs

        def get_secret(self, reference):
            seen["reference"] = reference
            return SimpleNamespace(value="synthetic")

        def close(self):
            seen["transport_closed"] = True

    identity.DefaultAzureCredential = Credential
    secrets.SecretClient = Client
    monkeypatch.setitem(sys.modules, "azure.identity", identity)
    monkeypatch.setitem(sys.modules, "azure.keyvault.secrets", secrets)
    assert (
        cloud.fetch_secret(
            "azure", "key", {"RP_AZURE_KEY_VAULT_URI": "https://fixture.invalid"}, timeout=1
        )
        == "synthetic"
    )
    assert seen["identity"]["retry_total"] == seen["transport"]["retry_total"] == 0
    for options in [seen["identity"], seen["transport"]]:
        assert 0 < options["connection_timeout"] <= 1
        assert 0 < options["read_timeout"] <= 1
    assert 0 < seen["identity"]["process_timeout"] <= 1
    assert seen["identity_closed"] and seen["transport_closed"]


def test_sdk_transport_is_closed_on_failure_without_renewing_the_deadline(monkeypatch):
    from google.cloud import secretmanager

    closed = []

    class Client:
        transport = SimpleNamespace(close=lambda: closed.append(True))

        def access_secret_version(self, **kwargs):
            assert kwargs["retry"] is None and 0 < kwargs["timeout"] <= 1
            raise RuntimeError("synthetic provider error")

    monkeypatch.setattr(secretmanager, "SecretManagerServiceClient", Client)
    with pytest.raises(RuntimeError):
        cloud.fetch_secret("gcp", "key", {"RP_PROJECT_ID": "fixture"}, timeout=1)
    assert closed == [True]
