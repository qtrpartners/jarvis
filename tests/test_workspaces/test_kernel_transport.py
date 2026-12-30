"""Readiness recovery never replays execution or extends its original budget."""

import json
import re

import pytest
import websocket

from tests.test_workspaces import test_linux
from tests.test_workspaces.kernel_diagnostic import failure_observer, transport_observer


class Clock:
    now = 100.0

    def monotonic(self):
        return self.now


class Connection:
    def __init__(self, clock, mode):
        self.clock, self.mode = clock, mode
        self.sent, self.pending = [], []
        self.closed = False

    def settimeout(self, value):
        assert 0 < value <= 45

    def send(self, text):
        request = json.loads(text)
        self.sent.append(request)
        kind = request["header"]["msg_type"]
        if kind == "kernel_info_request":
            if self.mode in {"ready", "execution_stalls", "shell_only", "foreign_reply"}:
                parent = "foreign" if self.mode == "foreign_reply" else request["header"]["msg_id"]
                self.pending.append(
                    {
                        "channel": "shell",
                        "header": {"msg_type": "kernel_info_reply"},
                        "parent_header": {"msg_id": parent},
                    }
                )
            if self.mode != "shell_only":
                self.pending.append({"channel": "iopub", "header": {"msg_type": "status"}})
        elif kind == "execute_request" and self.mode != "execution_stalls":
            marker = re.search(r"REX006_COMPLETE_[a-f0-9]+", request["content"]["code"])[0]
            parent = {"msg_id": request["header"]["msg_id"]}
            self.pending.extend(
                [
                    {
                        "channel": "iopub",
                        "header": {"msg_type": "stream"},
                        "parent_header": parent,
                        "content": {"text": "RESULT\n" + marker + "\n"},
                    },
                    {
                        "channel": "shell",
                        "header": {"msg_type": "execute_reply"},
                        "parent_header": parent,
                        "content": {"status": "ok"},
                    },
                ]
            )

    def recv(self):
        self.clock.now += 1
        if self.pending:
            return json.dumps(self.pending.pop(0))
        raise websocket.WebSocketTimeoutException()

    def close(self, **kwargs):
        self.closed = True


@pytest.fixture
def transport(monkeypatch):
    clock = Clock()
    connections, options, observed, metrics = [], [], [], []
    modes = ["stalled", "ready"]
    handshake_delay = [0.0, 0.0]

    def connect(address, **kwargs):
        index = len(connections)
        assert index < len(modes), "unbounded connection retry"
        options.append((address, kwargs))
        clock.now += handshake_delay[index]
        connection = Connection(clock, modes[index])
        connections.append(connection)
        return connection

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

    monkeypatch.setattr(test_linux.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(test_linux.httpx, "Client", Client)
    monkeypatch.setattr(websocket, "create_connection", connect)
    failure = failure_observer.set(lambda *args: observed.append(not connections[-1].closed))
    recovery = transport_observer.set(metrics.append)
    try:
        yield clock, connections, options, observed, metrics, modes, handshake_delay
    finally:
        failure_observer.reset(failure)
        transport_observer.reset(recovery)


def execution_count(connections):
    return sum(
        request["header"]["msg_type"] == "execute_request"
        for connection in connections
        for request in connection.sent
    )


def test_stalled_startup_connection_recovers_before_sending_code(transport):
    clock, connections, options, observed, metrics, *_ = transport
    assert test_linux.execute_kernel(
        "http://fixture/user/alice/", "private-token", "code()", "k"
    ) == ("RESULT\n")
    assert len(connections) == 2 and execution_count(connections) == 1
    assert all(r["header"]["msg_type"] == "kernel_info_request" for r in connections[0].sent)
    assert all(c.closed for c in connections)
    assert clock.now < 145 and not observed
    assert metrics == ["reconnect_before_execute", "ready_after_reconnect"]
    assert options[0][0] != options[1][0]
    assert 0 < options[1][1]["timeout"] <= 40
    for _, kwargs in options:
        assert kwargs["header"] == ["Authorization: token private-token"]
        assert kwargs["origin"] == "http://fixture/user/alice"
        assert kwargs["http_no_proxy"] == ["*"]


@pytest.mark.parametrize("mode", ["stalled", "shell_only", "foreign_reply"])
def test_persistent_or_incomplete_readiness_still_fails_within_original_budget(transport, mode):
    clock, connections, _, observed, metrics, modes, _ = transport
    modes[:] = [mode, mode]
    with pytest.raises(AssertionError, match="native kernel readiness exceeded its budget"):
        test_linux.execute_kernel("http://fixture/", "private-token", "must_not_run()", "k")
    assert clock.now == 145 and len(connections) == 2
    assert execution_count(connections) == 0 and all(c.closed for c in connections)
    assert observed == [True] and metrics == ["reconnect_before_execute"]


def test_late_readiness_cannot_send_code_after_original_deadline(transport):
    clock, connections, _, observed, metrics, _, handshake_delay = transport
    handshake_delay[1] = 39
    with pytest.raises(AssertionError, match="native kernel readiness exceeded its budget"):
        test_linux.execute_kernel("http://fixture/", "private-token", "must_not_run()", "k")
    assert execution_count(connections) == 0 and all(c.closed for c in connections)
    assert observed == [True] and "ready_after_reconnect" not in metrics


def test_execution_timeout_never_reconnects_or_replays_code(transport):
    _, connections, _, observed, metrics, modes, _ = transport
    modes[:] = ["execution_stalls"]
    with pytest.raises(AssertionError, match="native kernel completion exceeded its budget"):
        test_linux.execute_kernel("http://fixture/", "private-token", "run_once()", "k")
    assert len(connections) == execution_count(connections) == 1
    assert all(c.closed for c in connections) and not observed and not metrics


def test_healthy_readiness_does_not_reconnect(transport):
    _, connections, _, observed, metrics, modes, _ = transport
    modes[:] = ["ready"]
    assert (
        test_linux.execute_kernel("http://fixture/", "private-token", "code()", "k") == "RESULT\n"
    )
    assert len(connections) == execution_count(connections) == 1
    assert connections[0].closed and not observed and not metrics
