"""Actual pipe stalls cannot extend the governed query's total deadline."""

import json
import select
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

from jobs.common.dashboard.runtime import bounded_reply
from jobs.common.research.models import ResearchError


@contextmanager
def reply_worker(script):
    process = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE)
    try:
        yield process.stdout
    finally:
        process.kill()
        process.wait(timeout=5)
        process.stdout.close()


def test_partial_worker_reply_cannot_block_past_total_deadline():
    script = "import sys,time; sys.stdout.write('{'); sys.stdout.flush(); time.sleep(10)"
    with reply_worker(script) as stream:
        assert select.select([stream], [], [], 2)[0]
        started = time.monotonic()
        with pytest.raises(ResearchError, match="timed out"):
            bounded_reply(stream, started + 0.25)
        assert time.monotonic() - started < 2


def test_legitimate_chunked_reply_is_read_completely():
    script = (
        "import sys,time; sys.stdout.write('{'); sys.stdout.flush(); time.sleep(0.05); "
        "sys.stdout.write('\"metrics\": {}}\\n'); sys.stdout.flush(); time.sleep(10)"
    )
    with reply_worker(script) as stream:
        assert json.loads(bounded_reply(stream, time.monotonic() + 2)) == {"metrics": {}}


def test_oversized_or_truncated_reply_fails_closed():
    for script in ("import sys; sys.stdout.write('x'*32769)", "print('{',end='')"):
        with reply_worker(script) as stream, pytest.raises(ResearchError):
            bounded_reply(stream, time.monotonic() + 2)
