"""Diagnostic traces contain only bounded timings and cannot overwrite links."""

import json

from jobs.common.dashboard import timings
from tests.test_dashboard.load_diagnostics import server_timing


def test_diagnostic_samples_are_bounded_and_reject_values_or_invalid_identity(
    tmp_path, monkeypatch
):
    path = tmp_path / "timings.json"
    monkeypatch.setattr(timings, "FILE", path)
    log = timings.TimingLog()
    values = dict.fromkeys(timings.FIELDS, 0.25) | {
        "worker_start_unix_seconds": 2e9,
        "worker_finish_unix_seconds": 2e9 + 0.25,
    }
    for index in range(100):
        log.record(f"{index:032x}", values)
    records = json.loads(path.read_bytes())
    assert len(records) == 64 and len(path.read_bytes()) < 32768
    assert all(set(record) == timings.FIELDS | timings.EPOCH_FIELDS | {"id"} for record in records)
    before = path.read_bytes()
    log.record("bad", values)
    log.record("a" * 32, values | {"metrics": "SENTINEL_PRIVATE_OUTPUT"})
    log.record("a" * 32, values | {"evaluation_seconds": float("nan")})
    assert path.read_bytes() == before and b"SENTINEL" not in before


def test_diagnostic_temporary_file_does_not_follow_symlinks(tmp_path, monkeypatch):
    import os

    path = tmp_path / "timings.json"
    monkeypatch.setattr(timings, "FILE", path)
    victim = tmp_path / "private"
    victim.write_text("protected")
    path.with_name(path.name + "." + str(os.getpid()) + ".tmp").symlink_to(victim)
    timings.TimingLog().record(
        "a" * 32,
        dict.fromkeys(timings.FIELDS, 0.25)
        | {"worker_start_unix_seconds": 2e9, "worker_finish_unix_seconds": 2e9 + 0.25},
    )
    assert victim.read_text() == "protected" and not path.exists()


def test_proxy_timing_parser_accepts_only_bounded_known_metrics():
    assert server_timing("dashboard_viewer_auth;dur=50.000, dashboard_activity;dur=25.000") == {
        "dashboard_viewer_auth_seconds": 0.05,
        "dashboard_activity_seconds": 0.025,
    }
    assert server_timing("private;dur=4, dashboard_activity;dur=999999") == {}


def test_profiled_worker_keeps_reply_and_both_fresh_permission_checks(tmp_path, monkeypatch):
    import io
    import time
    from types import SimpleNamespace

    from jobs.common.dashboard import runtime
    from jobs.common.research import runner

    path = tmp_path / "timings.json"
    monkeypatch.setattr(timings, "FILE", path)
    monkeypatch.setenv("RP_DASHBOARD_PROFILE", "1")
    release = SimpleNamespace(
        app="demo",
        parameter_schema={},
        limits=SimpleNamespace(query_seconds=30),
        manifest=SimpleNamespace(
            request=SimpleNamespace(model_copy=lambda **_: object()), code=object()
        ),
    )
    monkeypatch.setattr(runtime, "settings", lambda: ({}, {}, release))
    monkeypatch.setattr(
        runtime.AnalysisPolicy,
        "from_env",
        staticmethod(lambda: SimpleNamespace(principal="dashboard_demo", grants={})),
    )
    monkeypatch.setattr(runtime, "validate", lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(runtime, "permission", lambda event, query, **_: calls.append(event))
    monkeypatch.setattr(runner, "evaluate", lambda *a, **k: {"PRIVATE_RESULT_KEY": 7331.117})
    monkeypatch.setattr(runtime.signal, "signal", lambda *a: None)
    monkeypatch.setattr(runtime.signal, "setitimer", lambda *a: None)
    message = {"id": "a" * 32, "parameters": {}, "deadline": time.monotonic() + 20}
    output = io.StringIO()
    monkeypatch.setattr(
        runtime.sys,
        "stdin",
        SimpleNamespace(buffer=io.BytesIO((json.dumps(message) + "\n").encode())),
    )
    monkeypatch.setattr(runtime.sys, "stdout", output)
    assert runtime._query_worker(None) == 0
    assert calls == ["query_started", "query_finished"]
    assert json.loads(output.getvalue()) == {
        "id": "a" * 32,
        "metrics": {"PRIVATE_RESULT_KEY": 7331.117},
    }
    assert b"PRIVATE_RESULT_KEY" not in path.read_bytes()
    assert len(json.loads(path.read_bytes())) == 1
