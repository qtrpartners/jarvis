from __future__ import annotations

from datetime import date

import pytest

from jobs.common import storage
from jobs.common.config import get_settings
from jobs.common.harness import main
from jobs.provider_probe import PROBE, run


def configure(monkeypatch, mode, attempt=1, allocation=0):
    monkeypatch.setenv("RP_ENV", "stage")
    monkeypatch.setenv("RP_RESOURCE_CLASS", "small")
    monkeypatch.setenv("RP_STAGING_PROBE_ID", "provider-test")
    monkeypatch.setenv("RP_PROVIDER_PROBE_MODE", mode)
    monkeypatch.setenv("RP_PROVIDER_PROBE_ATTEMPT", str(attempt))
    monkeypatch.setenv("RP_PROVIDER_PROBE_ALLOCATION_MIB", str(allocation))
    get_settings.cache_clear()


def execute():
    return main(PROBE, run, ["--date", "2026-12-22", "--run-id", "provider-test"])


def prefix():
    return storage.integration_prefix(PROBE, date(2026, 12, 22), "provider-test")


def test_retry_requires_real_second_attempt_before_verified_publication(monkeypatch):
    configure(monkeypatch, "retry")
    assert execute() == 1
    assert not storage.is_complete(prefix())
    monkeypatch.setenv("RP_PROVIDER_PROBE_ATTEMPT", "2")
    assert execute() == 0
    assert storage.read_json(f"{prefix()}/result.json")["attempt"] == 2
    assert storage.is_complete(prefix())


@pytest.mark.parametrize("mode,allocation", [("failure", 0), ("unknown", 0), ("success", 99999)])
def test_failed_or_invalid_probe_cannot_publish_success(monkeypatch, mode, allocation):
    configure(monkeypatch, mode, allocation=allocation)
    assert execute() == 1
    assert not storage.is_complete(prefix())


def test_touched_allocation_is_recorded_without_market_rows(monkeypatch):
    configure(monkeypatch, "success", allocation=2)
    assert execute() == 0
    payload = storage.read_json(f"{prefix()}/result.json")
    assert payload["allocated_mib"] == 2
    assert payload["resource_class"] == "small"


def test_refuses_non_staging_execution(monkeypatch):
    configure(monkeypatch, "success")
    monkeypatch.setenv("RP_ENV", "dev")
    get_settings.cache_clear()
    assert execute() == 1
