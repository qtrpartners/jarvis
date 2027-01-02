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


@pytest.mark.parametrize("outcome", [200, 403, 503])
def test_capacity_retry_is_bounded_and_always_rechecks_current_authority(monkeypatch, outcome):
    from jobs.common.dashboard import runtime

    binding = {"app": "demo", "viewer": "alice", "release": "a" * 32, "version": 1}
    monkeypatch.setattr(
        runtime,
        "settings",
        lambda: ({"binding": binding, "account": "app_alice"}, {"session_id": "b" * 32}, None),
    )
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "synthetic-only")
    calls = []

    def response(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            503 if len(calls) == 1 else outcome, json=binding | {"account": "app_alice"}
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        if outcome == 200:
            runtime.permission("query_started", "c" * 32, client=client)
        else:
            with pytest.raises(ResearchError):
                runtime.permission("query_started", "c" * 32, client=client)
    assert len(calls) == (6 if outcome == 503 else 2)
    assert all(c == {"event": "query_started", "query": "c" * 32} for c in calls)


def test_capacity_burst_can_drain_before_confirming_the_same_event(monkeypatch):
    from jobs.common.dashboard import runtime

    binding = {"app": "demo", "viewer": "alice", "release": "a" * 32, "version": 1}
    monkeypatch.setattr(
        runtime,
        "settings",
        lambda: ({"binding": binding, "account": "app_alice"}, {"session_id": "b" * 32}, None),
    )
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "synthetic-only")
    seen = []

    def response(request):
        seen.append(json.loads(request.content))
        return httpx.Response(
            503 if len(seen) <= 4 else 200, json=binding | {"account": "app_alice"}
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        runtime.permission("query_finished", "c" * 32, client=client)
    assert len(seen) == 5
    assert all(body == {"event": "query_finished", "query": "c" * 32} for body in seen)


def test_capacity_retry_never_renews_the_original_permission_deadline(monkeypatch):
    from types import SimpleNamespace

    from jobs.common.dashboard import runtime

    now = [10.0]
    monkeypatch.setattr(
        runtime,
        "time",
        SimpleNamespace(
            monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds)
        ),
    )
    monkeypatch.setattr(
        runtime,
        "settings",
        lambda: (
            {"binding": {"app": "demo"}, "account": "app_alice"},
            {"session_id": "b" * 32},
            None,
        ),
    )
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "synthetic-only")
    calls = []

    def response(request):
        calls.append(request.extensions["timeout"]["read"])
        now[0] += 0.02
        return httpx.Response(503)

    with (
        httpx.Client(transport=httpx.MockTransport(response)) as client,
        pytest.raises(ResearchError),
    ):
        runtime.permission("query_started", "c" * 32, client=client, deadline_at=10.05)
    assert len(calls) == 1 and calls[0] <= 0.051


def test_query_authority_io_uses_the_existing_total_budget_not_a_shorter_transport_cutoff(
    monkeypatch,
):
    from jobs.common.dashboard import runtime

    binding = {"app": "demo"}
    monkeypatch.setattr(
        runtime,
        "settings",
        lambda: ({"binding": binding, "account": "app_alice"}, {"session_id": "b" * 32}, None),
    )
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "synthetic-only")
    reads = []

    def response(request):
        reads.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json=binding | {"account": "app_alice"})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        runtime.permission(
            "query_finished", "c" * 32, client=client, deadline_at=time.monotonic() + 20
        )
        runtime.permission(
            "query_finished", "d" * 32, client=client, deadline_at=time.monotonic() + 0.05
        )
    assert reads[0] == 5 and 0 < reads[1] <= 0.05
