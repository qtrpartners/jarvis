"""Fault-only executable selected by tests replacing the private worker launcher."""

import json
import os
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

from jobs.common import cloud, read_worker

mode = os.environ["JARVIS_TEST_READ_FAULT"]
marker = Path(os.environ["JARVIS_TEST_READ_MARKER"])


def stall(*args, **kwargs):
    observed = {"pid": os.getpid()}
    if mode == "descendant":
        child = subprocess.Popen(
            [sys.executable, "-c", "import time;time.sleep(20)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        observed["child"] = child.pid
    # A marker proves the actual fault stage was entered after IPC bootstrap,
    # and descendants were created only after parent containment was installed.
    marker.write_text(json.dumps(observed))
    time.sleep(10)
    marker.write_text("late-value")
    return '{"password":"synthetic-never-release"}'


if mode == "partial":
    if sys.argv[1] == "share":
        factory = socket.fromshare
        channel = factory(bytes.fromhex(sys.stdin.buffer.readline(4096).decode().strip()))
    else:
        channel = socket.socket(fileno=int(sys.argv[1]))
    size = struct.unpack("!I", read_worker.receive(channel, 4))[0]
    read_worker.receive(channel, size)
    channel.sendall(struct.pack("!I", 1024) + b'{"sta')
    stall()
elif mode == "descendant":
    cloud.fetch_secret = stall
    read_worker.main()
else:
    if mode == "dns":
        socket.getaddrinfo = stall
    else:
        cloud.fetch_secret = stall
    read_worker.main()
