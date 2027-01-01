"""Exercise the actual websocket transport with a private local terminal fixture."""

from __future__ import annotations

import json
import threading
from contextlib import nullcontext

import pytest
from websockets.sync.server import serve

from ctl.startup import terminal
from ctl.startup.context import StartupError


def test_real_terminal_frames_header_auth_resize_and_output(monkeypatch, capsys):
    received = []

    def handler(connection):
        assert connection.request.headers["Authorization"] == "token private-fixture-canary"
        received.append(json.loads(connection.recv(timeout=5)))
        received.append(json.loads(connection.recv(timeout=5)))
        connection.send(json.dumps(["stdout", "synthetic terminal résultat\n"]))
        connection.send(json.dumps(["disconnect", 1]))

    monkeypatch.setattr(terminal, "raw_terminal", nullcontext)
    values = iter(["printf synthetic\r"])
    monkeypatch.setattr(terminal, "read_input", lambda: next(values, ""))
    with serve(handler, "127.0.0.1", 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            endpoint = "ws://127.0.0.1:" + str(server.socket.getsockname()[1]) + "/terminal"
            assert terminal.attach(endpoint, "private-fixture-canary") == 0
        finally:
            server.shutdown()
            thread.join(timeout=5)
    assert received[0][0] == "set_size"
    assert received[1] == ["stdin", "printf synthetic\r"]
    output = capsys.readouterr().out
    assert "synthetic terminal résultat" in output and "private-fixture-canary" not in output


def test_websocket_redirect_never_sends_token_to_redirect_target(monkeypatch):
    followed = []

    def target(connection):
        followed.append(True)

    with serve(target, "127.0.0.1", 0) as destination:
        destination_thread = threading.Thread(target=destination.serve_forever, daemon=True)
        destination_thread.start()
        destination_address = "ws://127.0.0.1:" + str(destination.socket.getsockname()[1])

        def redirect(connection, request):
            response = connection.respond(302, "redirect fixture")
            response.headers["Location"] = destination_address
            return response

        with serve(target, "127.0.0.1", 0, process_request=redirect) as source:
            source_thread = threading.Thread(target=source.serve_forever, daemon=True)
            source_thread.start()
            try:
                address = "ws://127.0.0.1:" + str(source.socket.getsockname()[1])
                with pytest.raises(StartupError) as error:
                    terminal.attach(address, "private-fixture-canary")
                assert error.value.code == "connection_lost"
                assert not followed
            finally:
                source.shutdown()
                source_thread.join(timeout=5)
                destination.shutdown()
                destination_thread.join(timeout=5)
