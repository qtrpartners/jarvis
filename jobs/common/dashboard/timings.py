"""Opt-in bounded diagnostic timings; never source, parameters or query results."""

from __future__ import annotations

import json
import math
import os
import re
from collections import deque
from contextlib import suppress
from pathlib import Path

FILE = Path("/scratch/dashboard-timings.json")
FAILURE_FILE = Path("/scratch/dashboard-failures.json")
FAILURE_PHASES = frozenset({"validation", "start_authority", "evaluation", "finish_authority"})
FAILURE_KINDS = frozenset(
    {
        "TimeoutError",
        "ReadTimeout",
        "ConnectTimeout",
        "RemoteProtocolError",
        "ResearchError",
        "AnalysisDenied",
        "QueryTimeout",
        "QueryCancelled",
        "StateError",
        "OperationalError",
        "PermissionError",
        "ValueError",
        "TypeError",
        "KeyError",
        "Unavailable",
    }
)
FIELDS = frozenset(
    {
        "start_authority_seconds",
        "evaluation_seconds",
        "finish_authority_seconds",
        "worker_total_seconds",
        "worker_cpu_seconds",
    }
)

EPOCH_FIELDS = frozenset({"worker_start_unix_seconds", "worker_finish_unix_seconds"})


class TimingLog:
    def __init__(self):
        self.samples: deque[dict] = deque(maxlen=64)
        self.failures: deque[dict] = deque(maxlen=64)

    def failure(self, identifier, phase, kind, seconds):
        """Opt-in classification only; never retain exceptions or query data."""
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"[0-9a-f]{32}", identifier)
            or phase not in FAILURE_PHASES
            or kind not in FAILURE_KINDS
            or type(seconds) not in {int, float}
            or not math.isfinite(seconds)
            or not 0 <= seconds <= 120
        ):
            return
        self.failures.append({"id": identifier, "phase": phase, "kind": kind, "seconds": seconds})
        raw = json.dumps(list(self.failures), allow_nan=False).encode()
        temporary = FAILURE_FILE.with_name(FAILURE_FILE.name + "." + str(os.getpid()) + ".tmp")
        with suppress(OSError):
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(raw)
                os.replace(temporary, FAILURE_FILE)
            finally:
                with suppress(FileNotFoundError):
                    temporary.unlink()

    def record(self, identifier, values):
        if (
            not isinstance(identifier, str)
            or not re.fullmatch(r"[0-9a-f]{32}", identifier)
            or set(values) != FIELDS | EPOCH_FIELDS
            or any(
                type(v) not in {int, float} or not math.isfinite(v) or not 0 <= v <= 120
                for key, v in values.items()
                if key in FIELDS
            )
            or any(
                type(values[key]) not in {int, float}
                or not math.isfinite(values[key])
                or not 1e9 <= values[key] <= 4e9
                for key in EPOCH_FIELDS
            )
            or abs(
                values["worker_finish_unix_seconds"]
                - values["worker_start_unix_seconds"]
                - values["worker_total_seconds"]
            )
            > 0.1
        ):
            return
        self.samples.append({"id": identifier, **values})
        raw = json.dumps(list(self.samples), allow_nan=False).encode()
        temporary = FILE.with_name(FILE.name + "." + str(os.getpid()) + ".tmp")
        # Diagnostics do not supply authority or affect query availability.
        # The fixed private scratch path cannot follow a caller's symlink.
        with suppress(OSError):
            descriptor = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(raw)
                os.replace(temporary, FILE)
            finally:
                with suppress(FileNotFoundError):
                    temporary.unlink()
