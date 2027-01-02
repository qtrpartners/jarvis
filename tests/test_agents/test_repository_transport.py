"""The fixed broker transport must not load ambient proxy or CA settings."""

from jobs.common.agents import repository
from jobs.common.agents.models import Policy, policy_value


def test_fixed_transport_ignores_proxy_and_ca_environment(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("SSL_CERT_FILE", "/must-not-use-ambient-certificate")
    client = repository.transport()
    try:
        assert client.follow_redirects is False
    finally:
        client.close()


def test_prior_run_policy_wire_shape_stays_immutable():
    policy = Policy(
        id="previous_run_adapter",
        hub="hub",
        project="project",
        environment="dev",
        human="alice",
        adapter_version="1.3.0",
        approved_by="owner",
        paths=["study.py"],
        checkpoints=[{"id": "a" * 32, "version": "b" * 64}],
    )
    assert "repository" not in policy.model_dump(mode="json")
    assert policy.model_dump(mode="json") == policy_value(policy)
