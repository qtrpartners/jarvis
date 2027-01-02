"""Candidate qualification reaches the same immutable route as its launcher."""

import hashlib
from types import SimpleNamespace

import httpx

from jobs.common.dashboard import probe, runtime
from jobs.common.data_access.contracts import canonical_json


def test_candidate_checks_authenticated_exact_session_and_preserves_authority_recheck(
    monkeypatch, tmp_path
):
    session = "a" * 32
    metrics = {"mean_close": 1.25}
    digest = hashlib.sha256(canonical_json(metrics)).hexdigest()
    checks, requests, closed = [], [], []

    def permission():
        checks.append(True)
        return {"candidate": "b" * 32}, {"session_id": session}

    monkeypatch.setattr(runtime, "permission", permission)
    monkeypatch.setattr(
        runtime,
        "Context",
        lambda: SimpleNamespace(
            release=SimpleNamespace(
                limits=SimpleNamespace(cold_seconds=1),
                entrypoint="synthetic.py",
                readiness_parameters={},
                readiness_metrics_sha256=digest,
            ),
            query=lambda parameters: metrics,
            close=lambda: closed.append(True),
        ),
    )
    monkeypatch.setattr(probe, "Path", lambda name: tmp_path / "token")
    monkeypatch.setattr(
        probe.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            poll=lambda: None,
            terminate=lambda: None,
            wait=lambda **kwargs: 0,
        ),
    )
    monkeypatch.setattr(
        probe.runpy,
        "run_path",
        lambda path: {"app": SimpleNamespace(run=lambda: None)},
    )
    client = httpx.Client

    def respond(request):
        requests.append(request)
        if request.url.path != "/candidate/dashboard/sessions/" + session + "/":
            return httpx.Response(404)
        return httpx.Response(200 if request.headers.get("Authorization") else 403)

    monkeypatch.setattr(
        probe.httpx,
        "Client",
        lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs),
    )
    assert probe.check() == {
        "candidate": "b" * 32,
        "authenticated": True,
        "metrics_sha256": digest,
    }
    assert len(requests) == 2 and len(checks) == 2 and closed == [True]
    assert not (tmp_path / "token").exists()
