from __future__ import annotations

import sys
from importlib.util import find_spec
from pathlib import Path
from threading import BoundedSemaphore

import pytest


@pytest.fixture(autouse=True)
def isolated_registry_workers(monkeypatch):
    """Each synthetic Hub owns fresh worker, identity and rate-limit state."""
    # Independently frozen services (such as tracking) do not install the Hub's
    # optional Tornado dependency and never use its worker state.
    if find_spec("tornado") is None:
        yield
        return
    from tornado.httpserver import HTTPServer

    from jobs.common.workspaces import execution, work_limits

    # A native Hub start installs its process-wide transport policy. Synthetic
    # Hubs share this test process, so restore the listener factory as well as
    # their worker/rate state before the next independent server fixture.
    transport = HTTPServer._save_configuration()

    monkeypatch.setattr(execution, "POOLS", {})
    monkeypatch.setattr(execution, "LIMITS", dict(execution.LIMITS))
    monkeypatch.setattr(execution, "QUEUES", dict(execution.QUEUES))
    monkeypatch.setattr(execution, "QUOTAS", execution.QUOTAS)
    monkeypatch.setattr(execution, "PRINCIPAL_QUEUE", execution.PRINCIPAL_QUEUE)
    monkeypatch.setattr(execution, "LOGIN", None)
    monkeypatch.setattr(execution, "CLOSING", False)
    monkeypatch.setattr(work_limits, "PROJECT", work_limits.PROJECT)
    monkeypatch.setattr(work_limits, "HUB", work_limits.HUB)
    monkeypatch.setattr(work_limits, "INPUT", {})
    projects = sys.modules.get("jobs.common.projects.hub")
    if projects is not None:
        monkeypatch.setattr(projects, "POOL", None)
        monkeypatch.setattr(projects, "CLOSED", False)
        monkeypatch.setattr(projects, "GATE", BoundedSemaphore(8))
    token = work_limits.ACTIVE.set(None)
    yield
    execution.close()
    projects = sys.modules.get("jobs.common.projects.hub")
    if projects is not None:
        projects.close()
    work_limits.ACTIVE.reset(token)
    HTTPServer._restore_configuration(transport)


@pytest.fixture(autouse=True)
def local_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Point every test at a local directory instead of GCS.

    This is the payoff for routing all IO through fsspec: the storage layer is
    testable without a network, a bucket, or credentials.
    """
    monkeypatch.setenv("RP_LOCAL_ROOT", str(tmp_path))
    monkeypatch.setenv("RP_ENV", "dev")
    monkeypatch.delenv("RP_STORAGE_URI", raising=False)
    monkeypatch.delenv("RP_CLOUD", raising=False)

    from jobs.common.config import get_settings

    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()
