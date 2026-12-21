"""Admission safety under contention, quota exhaustion and process deadlines."""

from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from jobs.common.data_access import ConfigurationError
from jobs.common.resources import (
    CATALOG,
    Admission,
    AdmissionConfig,
    ResourceError,
    cloud_job_name,
    cost_labels,
    resource_class,
    select_class,
    supervise,
)


@pytest.fixture(params=["sqlite", "postgresql"])
def admission_config(request, tmp_path):
    if request.param == "postgresql":
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("requires disposable PostgreSQL")
        profile = {
            "plugin": "postgresql",
            "host": "127.0.0.1",
            "port": int(port),
            "database": "jarvis_test",
            "user": "postgres",
            "sslmode": "disable",
            "credential_env": "JARVIS_RESOURCE_TEST_AUTH",
        }
        env = {"JARVIS_RESOURCE_TEST_AUTH": '{"password":"jarvis-test-only"}'}
    else:
        profile, env = {"plugin": "sqlite", "path": str(tmp_path / "admission.sqlite")}, {}
    config = AdmissionConfig.model_validate({"state": profile, "initialize": True})
    store = Admission(config, env)
    store.store.execute("DELETE FROM resource_attempt")
    store.store.execute("DELETE FROM resource_scope")
    store.store.connection.commit()
    store.close()
    return config.model_copy(update={"initialize": False}), env


def test_contention_never_exceeds_class_limit(admission_config):
    config, env = admission_config

    def acquire(_):
        admission = Admission(config, env)
        try:
            return admission.acquire("small", cost_labels("small", {}))
        except ResourceError:
            return None
        finally:
            admission.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(acquire, range(8)))
    assert len([result for result in results if result]) == 4


def test_aggregate_capacity_and_failed_attempt_quota(admission_config):
    config, env = admission_config
    admission = Admission(config, env)
    try:
        medium = [admission.acquire("medium", cost_labels("medium", {})) for _ in range(2)]
        with pytest.raises(ResourceError, match="aggregate"):
            admission.acquire("large-memory", cost_labels("large-memory", {}))
        for attempt in medium:
            admission.finish(attempt, "failed")
        for _ in range(2):
            attempt = admission.acquire("large-memory", cost_labels("large-memory", {}))
            with pytest.raises(ResourceError, match="concurrency"):
                admission.acquire("small", cost_labels("small", {}))
            admission.finish(attempt, "failed")
        # Full reservations, including failed attempts, exhaust the daily envelope.
        with pytest.raises(ResourceError, match="quota"):
            admission.acquire("large-memory", cost_labels("large-memory", {}))
    finally:
        admission.close()


def test_expiry_policy_drift_and_missing_schema_fail_closed(admission_config):
    config, env = admission_config
    admission = Admission(config, env)
    try:
        first = admission.acquire("medium", cost_labels("medium", {}))
        admission.acquire("medium", cost_labels("medium", {}))
        with pytest.raises(ResourceError, match="concurrency"):
            admission.acquire("medium", cost_labels("medium", {}))
        admission.store.execute("UPDATE resource_attempt SET expires=0 WHERE id=?", (first,))
        admission.store.connection.commit()
        admission.acquire("medium", cost_labels("medium", {}))
        admission.store.execute("UPDATE resource_scope SET revision='different-policy'")
        admission.store.connection.commit()
        with pytest.raises(ResourceError, match="migration"):
            admission.acquire("small", cost_labels("small", {}))
        admission.store.execute("DROP TABLE resource_attempt")
        admission.store.connection.commit()
        with pytest.raises(ResourceError):
            admission.acquire("small", cost_labels("small", {}))
    finally:
        admission.close()


def test_timeout_kills_descendants_before_return(tmp_path):
    pidfile = tmp_path / "descendant.pid"
    command = (
        "import subprocess,sys,time; "
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        f"open({str(pidfile)!r},'w').write(str(p.pid)); time.sleep(60)"
    )
    started = time.monotonic()
    assert supervise([sys.executable, "-c", command], 0.4, grace=0.1) == 124
    assert time.monotonic() - started < 5
    pid = int(pidfile.read_text())
    # A killed descendant may briefly be a zombie until init reaps it.
    import subprocess

    status = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    assert not status.stdout.strip() or status.stdout.strip().startswith("Z")
    assert supervise([sys.executable, "-c", "raise SystemExit(7)"], 2, grace=0.1) == 7


def test_catalog_and_remote_configuration_failures():
    assert select_class("run_var") == "large-memory"
    assert resource_class("small")["cpu"] == 1
    assert cloud_job_name("research-job", "medium") == "research-job"
    assert cloud_job_name("research-job", "small") == "research-job-small"
    assert CATALOG["max_cpu"] == 8
    for module, name in [("../secret", None), ("unknown", None), ("build_pnl", "gpu")]:
        with pytest.raises(ResourceError):
            select_class(module, name)
    with pytest.raises(ResourceError):
        cost_labels("small", {"RP_COST_OWNER": "contains spaces"})
    for env in ({}, {"RP_CLOUD": "gcp"}, {"RP_ENV": "prod"}):
        raw = json.dumps({"state": {"plugin": "sqlite", "path": "/private/state.sqlite"}})
        if env:
            with pytest.raises(ConfigurationError):
                AdmissionConfig.from_env(env | {"RP_RESOURCE_CONFIG": raw})
        else:
            with pytest.raises(ConfigurationError):
                AdmissionConfig.from_env(env)


def test_cancellation_stops_supervised_work(tmp_path):
    import signal
    import subprocess

    ready = tmp_path / "ready"
    worker = f"import time; open({str(ready)!r},'w').close(); time.sleep(60)"
    script = (
        "import sys; from jobs.common.resources import supervise; "
        f"sys.exit(supervise([sys.executable,'-c',{worker!r}],30,grace=0.1))"
    )
    process = subprocess.Popen([sys.executable, "-c", script])
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists()
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=5) == 143
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
