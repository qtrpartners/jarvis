"""Retain bounded failed-call evidence privately without retrying commands."""

import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

FAILURES = Path(__file__).resolve().parent / "control-failures-private.jsonl"


def text(value):
    return value.decode(errors="replace") if isinstance(value, bytes) else (value or "")


def retain(args, started, *, result=None, timeout=None):
    item = {
        "observed_at": datetime.now(UTC).isoformat(),
        "command_prefix": args[:5],
        "control_call_seconds": round(time.monotonic() - started, 3),
        "duration_is_resource_runtime": False,
        "automatic_retry": False,
        "returncode": None if result is None else result.returncode,
        "timeout_seconds": None if timeout is None else timeout.timeout,
    }
    for field in ("stdout", "stderr"):
        value = text(getattr(result if result is not None else timeout, field, None))
        item[field + "_tail"] = value[-65536:]
        item[field + "_truncated"] = len(value) > 65536
        item[field + "_sha256"] = hashlib.sha256(value.encode()).hexdigest()
    fd = os.open(FAILURES, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as out:
        out.write(json.dumps(item) + "\n")


def run_control(args, *, timeout, check=True):
    started = time.monotonic()
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as error:
        retain(args, started, timeout=error)
        raise
    if result.returncode:
        retain(args, started, result=result)
        if check:
            result.check_returncode()
    return result
