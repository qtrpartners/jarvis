"""Single-request private helper for opaque DNS/credential calls.

Executed as a fresh interpreter, never by importing the user's entrypoint.
Only the inherited socket carries configuration or credential values. SDK output
is discarded by the parent; exceptions are represented by an allowlisted code.
"""

from __future__ import annotations

import json
import socket
import struct
import sys
import time
from typing import Any, cast

MAX_MESSAGE = 1048576


def receive(channel: socket.socket, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = channel.recv(size - len(result))
        if not chunk:
            raise EOFError
        result.extend(chunk)
    return bytes(result)


def main() -> None:
    if sys.argv[1] == "share":
        channel = cast(Any, socket).fromshare(
            bytes.fromhex(sys.stdin.buffer.readline(4096).decode().strip())
        )
    else:
        channel = socket.socket(fileno=int(sys.argv[1]))
    with channel:
        size = struct.unpack("!I", receive(channel, 4))[0]
        if not 0 < size <= MAX_MESSAGE:
            return
        request = json.loads(receive(channel, size))
        value: Any
        try:
            remaining = request["expires"] - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            if request["action"] == "dns":
                rows = socket.getaddrinfo(request["host"], request["port"], type=socket.SOCK_STREAM)
                value = list(dict.fromkeys(row[4][0] for row in rows))[:32]
            elif request["action"] == "secret":
                from jobs.common.cloud import fetch_secret

                value = fetch_secret(
                    request["provider"],
                    request["reference"],
                    request["env"],
                    deadline_at=request["expires"],
                )
            elif request["action"] == "azure_identity":
                from jobs.common.cloud import azure_database_token

                value = azure_database_token(request["client_id"], deadline_at=request["expires"])
            else:
                raise ValueError
            if time.monotonic() >= request["expires"]:
                raise TimeoutError
            response = {"status": "ok", "value": value}
        except Exception:
            response = {"status": "unavailable"}
        payload = json.dumps(response).encode()
        if len(payload) <= MAX_MESSAGE:
            channel.sendall(struct.pack("!I", len(payload)) + payload)


if __name__ == "__main__":
    main()
