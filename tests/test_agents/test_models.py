import pytest

from ctl.agent_mcp import Server
from jobs.common.agents.models import AgentSourceRequest, Connection, Policy, source_path


@pytest.mark.parametrize(
    "path",
    [
        "../study.py",
        "/root/study.py",
        "foo\\study.py",
        ".env",
        ".ssh/key.py",
        "AGENTS.md",
        "config.toml",
        "credential.key",
        "data.csv",
        "x" * 240 + ".py",
    ],
)
def test_source_contract_rejects_credential_and_unsupported_paths(path):
    with pytest.raises(ValueError):
        source_path(path)
    with pytest.raises(ValueError):
        AgentSourceRequest(path=path)


@pytest.mark.parametrize(
    "values",
    [
        {"environment": "prod"},
        {"classification": "internal"},
        {"model_access": "enabled"},
        {"client_version": "unqualified"},
        {"capabilities": ["kernel.execute"]},
        {"max_calls": 257},
        {"max_seconds": 901},
        {"paths": ["study.py", "study.py"]},
    ],
)
def test_unapproved_modes_versions_and_capabilities_are_not_inferred(values):
    value = {
        "id": "synthetic",
        "hub": "hub",
        "project": "project",
        "human": "alice",
        "environment": "dev",
        "checkpoints": [{"id": "a" * 32, "version": "b" * 64}],
        "paths": ["study.py"],
        "approved_by": "owner",
    }
    with pytest.raises(ValueError):
        Policy.model_validate(value | values)


@pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)
def test_stdio_protocol_rejects_unknown_methods_and_client_versions_without_source(
    agents, tmp_path
):
    from tests.test_agents.test_native import connect

    token, _, grant = connect(agents)
    path = tmp_path / "connection.json"
    path.write_text(
        Connection(origin="http://127.0.0.1:1", token=token, grant=grant).model_dump_json()
    )
    path.chmod(0o600)
    server = Server(path)
    value = server.message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "clientInfo": {"name": "codex", "version": "wrong"},
            },
        }
    )
    assert value["error"]["code"] == -32602
    assert server.message({"jsonrpc": "2.0", "method": "notifications/unknown"}) is None
    assert (
        server.message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["error"]["code"]
        == -32602
    )


def test_published_agent_policy_does_not_overwrite_research_record_policy():
    from jobs.common.projects.schema import contract

    schemas = contract()["components"]["schemas"]
    assert schemas["Policy"]["properties"]["classification"]["enum"] == ["internal", "restricted"]
    assert schemas["AgentPolicy"]["properties"]["classification"]["const"] == "synthetic"
    assert schemas["AgentPolicy"]["properties"]["model_access"]["const"] == "disabled"
    assert schemas["AgentPolicy"]["properties"]["capabilities"]["items"]["enum"] == [
        "inspect.context",
        "inspect.source",
        "inspect.evidence",
        "source.write",
        "kernel.execute",
        "run.submit",
        "repo.propose",
    ]


def test_inspection_serialization_preserves_existing_immutable_policy_shape():
    from jobs.common.agents.models import policy_value

    value = Policy(
        id="legacy",
        hub="hub",
        project="project",
        environment="dev",
        human="alice",
        checkpoints=[{"id": "a" * 32, "version": "b" * 64}],
        paths=["study.py"],
        approved_by="owner",
    )
    body = value.model_dump(mode="json")
    assert "retention_policy" not in body and "max_retained_bytes" not in body
    assert body == policy_value(value)
    assert body["adapter_version"] == "1.0.0"
    assert body["capabilities"] == ["inspect.context", "inspect.source", "inspect.evidence"]
