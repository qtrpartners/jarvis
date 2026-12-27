import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest

from jobs.common import harness, storage
from jobs.common.lineage import Outbox, Policy, canonical, reconcile, replay, sanitize


def event():
    return {
        "eventType": "COMPLETE",
        "eventTime": datetime.now(UTC).isoformat(),
        "producer": "https://github.com/qtrpartners/jarvis",
        "run": {
            "runId": str(uuid.uuid4()),
            "facets": {"environmentVariables": {"password": "synthetic-not-a-real-secret"}},
        },
        "job": {"namespace": "jarvis://dev/harness", "name": "owned-fixture"},
        "inputs": [
            {
                "namespace": "jarvis://dev/database/fixture",
                "name": "prices",
                "facets": {"sql": {"query": "must not persist"}},
            }
        ],
        "outputs": [{"namespace": "jarvis://dev/results", "name": "owned-result"}],
    }


@pytest.fixture
def policy(tmp_path, monkeypatch):
    p = Policy(
        environment="dev",
        endpoint="http://127.0.0.1:15001",
        outbox_uri=(tmp_path / "journal").as_uri(),
    )
    monkeypatch.setenv("RP_LINEAGE_CONFIG", p.model_dump_json())
    monkeypatch.setenv("RP_LINEAGE_DEV_TOKEN", "synthetic-unit-token")
    return p


def test_immutable_journal_survives_sink_failure_and_replays_the_same_event(policy, monkeypatch):
    journal = Outbox(policy)
    raw = event()
    identity = journal.enqueue(raw)
    assert journal.enqueue(raw) == identity
    persisted = journal.get("events/" + identity + ".json")
    assert b"must not persist" not in persisted and b"synthetic-not-a-real-secret" not in persisted
    attempted = []
    available = [False]

    def send(request):
        attempted.append(request.content)
        assert request.headers["Authorization"] == "Bearer synthetic-unit-token"
        return httpx.Response(200, json={"accepted": True}) if available[0] else httpx.Response(503)

    original = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: original(**kw, transport=httpx.MockTransport(send))
    )
    assert replay(policy, outbox=journal)["pending"] == 1
    assert journal.get("acks/" + identity + ".json") is None
    available[0] = True
    assert replay(policy, outbox=journal)["delivered"] == 1
    assert replay(policy, outbox=journal)["delivered"] == 0
    assert replay(policy, outbox=journal, force=True)["delivered"] == 1
    assert len(attempted) == 3 and all(x == persisted for x in attempted)


def test_successful_publication_retains_intent_when_delivery_index_fails(
    policy, tmp_path, monkeypatch
):
    def run(ctx):
        prefix = str(tmp_path / "owned-output")
        storage.write_json(prefix + "/result.json", {"synthetic": "x" * 100})
        return harness.JobResult(prefix, 1, expected_artifacts=("result.json",))

    def failed_index(*args):
        raise OSError("synthetic delivery index outage")

    with monkeypatch.context() as scope:
        scope.setattr(Outbox, "enqueue", failed_index)
        assert (
            harness.main(
                "lineage_fixture", run, ["--date", "2026-12-20", "--run-id", "owned-attempt"]
            )
            == 0
        )
    marker = str(tmp_path / "owned-output/_SUCCESS")
    record = storage.read_json(marker)
    assert record["lineage"]["state"] == "journalled" and storage.is_complete(
        str(tmp_path / "owned-output")
    )
    identity = reconcile(marker)
    assert Outbox(policy).get("events/" + identity + ".json") == canonical(
        record["lineage"]["event"]
    )


def test_wrong_environment_and_mutated_immutable_intent_are_rejected(policy, tmp_path, monkeypatch):
    monkeypatch.setenv("RP_ENV", "stage")
    with pytest.raises(ValueError):
        Policy.from_env()
    journal = Outbox(policy)
    journal.put("events/owned.json", b"original")
    with pytest.raises(ValueError, match="changed"):
        journal.put("events/owned.json", b"changed")
    assert journal.get("events/owned.json") == b"original"
    invalid = event()
    invalid["eventTime"] = "2026-12-20T12:00:00"
    with pytest.raises(ValueError):
        sanitize(invalid)
    with pytest.raises(ValueError):
        Policy(environment="stage", endpoint="http://attacker.invalid", outbox_uri="file:///tmp")


def test_maintained_openlineage_client_loads_durable_transport(policy):
    from openlineage.client.event_v2 import Job, Run, RunEvent, RunState
    from openlineage.client.transport.factory import DefaultTransportFactory

    transport = DefaultTransportFactory().create(
        {"type": "jobs.common.lineage_transport.DurableTransport"}
    )
    raw = RunEvent(
        eventType=RunState.START,
        eventTime=datetime.now(UTC).isoformat(),
        run=Run(str(uuid.uuid4())),
        job=Job(namespace="jarvis://dev/airflow", name="owned.task"),
        producer="https://github.com/qtrpartners/jarvis",
    )
    identity = transport.emit(raw)
    saved = json.loads(Outbox(policy).get("events/" + identity + ".json"))
    assert saved["eventType"] == "START" and saved["job"]["name"] == "owned.task"
