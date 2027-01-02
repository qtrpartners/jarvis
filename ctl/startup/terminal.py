"""Native TTY adapter for the authenticated Jupyter terminal websocket protocol."""

from __future__ import annotations

import importlib
import json
import logging
import os
import select
import shutil
import sys
from contextlib import contextmanager

from ctl.startup.context import StartupError


@contextmanager
def raw_terminal():
    if os.name == "nt":
        yield
    else:
        import termios
        import tty

        descriptor = sys.stdin.fileno()
        previous = termios.tcgetattr(descriptor)
        try:
            tty.setraw(descriptor)
            yield
        finally:
            termios.tcsetattr(descriptor, termios.TCSADRAIN, previous)


def read_input() -> str:
    if os.name == "nt":
        msvcrt = importlib.import_module("msvcrt")

        if msvcrt.kbhit():
            value = msvcrt.getwch()
            if value in {"\x00", "\xe0"}:
                return {"H": "\x1b[A", "P": "\x1b[B", "M": "\x1b[C", "K": "\x1b[D"}.get(
                    msvcrt.getwch(), ""
                )
            return value
        return ""
    if select.select([sys.stdin], [], [], 0)[0]:
        return os.read(sys.stdin.fileno(), 4096).decode("utf-8", errors="replace")
    return ""


def attach(address: str, token: str) -> int:
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect

    try:
        # No redirect, proxy environment or bearer material in URLs/arguments.
        # Websocket debug traces include request headers; keep this authenticated
        # transport out of global debug logging as well as normal CLI output.
        logger = logging.Logger("jarvis.terminal", level=logging.WARNING)
        logger.addHandler(logging.NullHandler())
        logger.propagate = False
        with (
            connect(
                address,
                additional_headers={"Authorization": "token " + token},
                proxy=None,
                open_timeout=15,
                close_timeout=5,
                max_size=1048576,
                logger=logger,
            ) as connection,
            raw_terminal(),
        ):
            dimensions = None
            while True:
                size = shutil.get_terminal_size((80, 24))
                if dimensions != size:
                    connection.send(json.dumps(["set_size", size.lines, size.columns]))
                    dimensions = size
                value = read_input()
                if value == "\x1d":  # Explicit client disconnect; retain workspace/process memory.
                    return 0
                if value:
                    connection.send(json.dumps(["stdin", value]))
                try:
                    message = json.loads(connection.recv(timeout=0.05))
                except TimeoutError:
                    continue
                if not isinstance(message, list) or len(message) < 2:
                    raise ValueError
                if message[0] == "stdout" and isinstance(message[1], str):
                    sys.stdout.write(message[1])
                    sys.stdout.flush()
                elif message[0] == "disconnect":
                    # Jupyter's disconnect frame does not expose the shell exit status.
                    return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, WebSocketException):
        raise StartupError(
            "connection_lost",
            "The terminal connection ended unexpectedly.",
            "Retry ctl start; saved files and the managed workspace remain retained.",
        ) from None
