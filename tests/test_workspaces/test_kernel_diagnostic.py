"""Failure observations preserve the required failure and never execute code."""

import json

import pytest
import websocket

from tests.test_workspaces.kernel_diagnostic import (
    capture_failure,
    failure_observer,
    metadata_probe,
)


def test_observer_is_scoped_and_does_not_replace_original_failure():
    calls = []

    def broken(*arguments):
        calls.append(arguments)
        raise RuntimeError("must-not-leak-private-error")

    marker = failure_observer.set(broken)
    try:
        assert capture_failure("server", "secret-token", "kernel") == {
            "observer_error": "RuntimeError"
        }
        assert len(calls) == 1
    finally:
        failure_observer.reset(marker)
    assert capture_failure("server", "secret-token", "kernel") is None


@pytest.mark.parametrize("backend", [None, "172.19.0.2:8888"])
def test_metadata_probe_keeps_auth_and_origin_without_executing_code(monkeypatch, backend):
    sent = []
    options = {}

    class Connection:
        closed = False

        def send(self, text):
            sent.append(json.loads(text))

        def recv(self):
            request = sent.pop(0)
            assert request["header"]["msg_type"] == "kernel_info_request"
            assert request["content"] == {}
            assert request["channel"] in {"shell", "control"}
            return json.dumps(
                {
                    "header": {"msg_type": "kernel_info_reply"},
                    "parent_header": {"msg_id": request["header"]["msg_id"]},
                    "channel": request["channel"],
                    "content": {"sensitive": "must-not-leak"},
                }
            )

        def settimeout(self, seconds):
            assert 0 < seconds <= 4

        def close(self, timeout):
            self.closed = True

    connection = Connection()

    def connect(address, **kwargs):
        options.update(kwargs)
        assert address.startswith(
            "ws://" + (backend or "user.fixture.test:8000") + "/user/fixture/api/kernels/"
        )
        return connection

    monkeypatch.setattr(websocket, "create_connection", connect)
    result = metadata_probe(
        "http://user.fixture.test:8000/user/fixture/", "private-token", "kernel", backend=backend
    )
    assert options["header"] == ["Authorization: token private-token"]
    assert options["host"] == "user.fixture.test:8000"
    assert options["origin"] == "http://user.fixture.test:8000/user/fixture"
    assert result["shell_reply"] and result["control_reply"] and connection.closed
    assert "private" not in json.dumps(result) and "sensitive" not in json.dumps(result)
    assert "must-not-leak" not in json.dumps(result)


def test_failed_connection_records_only_exception_class(monkeypatch):
    def fail(*args, **kwargs):
        raise websocket.WebSocketBadStatusException("private-token-and-response", 403)

    monkeypatch.setattr(websocket, "create_connection", fail)
    result = metadata_probe("http://fixture/", "private-token", "kernel")
    assert not result["connected"]
    assert result["error"] == "WebSocketBadStatusException"
    assert "private" not in json.dumps(result)


def test_successful_failure_observation_cannot_turn_timeout_into_a_pass(monkeypatch):
    from tests.test_workspaces import test_linux

    events = []

    class Connection:
        def settimeout(self, value):
            pass

        def close(self):
            events.append("closed")

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url):
            class Response:
                status_code = 200

                def json(self):
                    return {"execution_state": "idle", "connections": 1}

            return Response()

    moments = iter([0, 46])
    monkeypatch.setattr(test_linux.time, "monotonic", lambda: next(moments))
    monkeypatch.setattr(websocket, "create_connection", lambda *args, **kwargs: Connection())
    monkeypatch.setattr(test_linux.httpx, "Client", Client)
    marker = failure_observer.set(lambda *args: events.append("observed_before_close"))
    try:
        with pytest.raises(AssertionError, match="native kernel readiness exceeded its budget"):
            test_linux.execute_kernel("http://fixture/", "private-token", "never_executed()", "k")
    finally:
        failure_observer.reset(marker)
    assert events == ["observed_before_close", "closed"]
