import os
import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from jobs.common.lineage import Policy
from services.lineage.server import Store, create_app
from tests.test_lineage.test_delivery import event


class MetadataStore:
    def __init__(self):
        self.accepted = []

    def ingest(self, raw):
        self.accepted.append(raw)
        return {"accepted": True}

    def graph(self, key):
        return {"run_key": key, "edges": []}

    @contextmanager
    def connection(self):
        class Connection:
            def execute(self, *args):
                pass

        yield Connection()


def test_sink_denies_anonymous_wrong_identity_and_wrong_environment(tmp_path):
    policy = Policy(
        environment="dev", endpoint="http://127.0.0.1:15001", outbox_uri=tmp_path.as_uri()
    )
    store = MetadataStore()
    with TestClient(create_app(store, policy, "synthetic-unit-token", worker=False)) as client:
        assert client.post("/api/v1/lineage", json=event()).status_code == 401
        headers = {"Authorization": "Bearer synthetic-unit-token"}
        invalid = event()
        invalid["job"]["namespace"] = "jarvis://prod/harness"
        assert client.post("/api/v1/lineage", json=invalid, headers=headers).status_code == 422
        assert client.post("/api/v1/lineage", json=event(), headers=headers).status_code == 200
        assert client.get("/api/v1/graph/" + "a" * 64).status_code == 401
        assert len(store.accepted) == 1


@pytest.mark.skipif(
    not os.getenv("JARVIS_TEST_POSTGRES_PORT"),
    reason="real PostgreSQL integration requires its explicit test service",
)
def test_postgres_duplicate_events_have_no_duplicate_logical_edges():
    uri = (
        "postgresql://postgres:jarvis-test-only@127.0.0.1:"
        + os.environ["JARVIS_TEST_POSTGRES_PORT"]
        + "/jarvis_test"
    )
    store = Store(uri)
    raw = event()
    raw["run"]["runId"] = str(uuid.uuid4())
    first = store.ingest(raw)
    second = store.ingest(raw)
    assert first == second
    graph = store.graph(first["run_key"])
    assert len(graph["events"]) == 1 and len(graph["edges"]) == 2
