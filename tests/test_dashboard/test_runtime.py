"""Actual pipe stalls cannot extend the governed query's total deadline."""

import json
import select
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
import pytest

from jobs.common.dashboard.runtime import bounded_reply
from jobs.common.research.models import ResearchError


def test_reused_http_transport_rechecks_authority_for_every_query_event(monkeypatch):
    from jobs.common.dashboard import runtime

    binding = {"app": "demo", "viewer": "alice", "release": "a" * 32, "version": 1}
    body = {"binding": binding, "account": "app_alice"}
    claims = {"session_id": "b" * 32}
    monkeypatch.setattr(runtime, "settings", lambda: (body, claims, None))
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "owned-fixture-token-only")
    calls = []
    allowed = True

    def response(request):
        calls.append(json.loads(request.content))
        return (
            httpx.Response(200, json=binding | {"account": "app_alice"})
            if allowed
            else httpx.Response(403)
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        runtime.permission("query_started", "c" * 32, client=client)
        runtime.permission("query_finished", "c" * 32, client=client)
        allowed = False
        with pytest.raises(ResearchError):
            runtime.permission("query_started", "d" * 32, client=client)
    assert [call["event"] for call in calls] == ["query_started", "query_finished", "query_started"]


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
