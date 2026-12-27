"""The native qualification cannot escape staging or release an ambiguous child lease."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobs.common.research import governance_qualification as qualification


def test_fixture_requires_explicit_nonroot_owned_staging_context(monkeypatch):
    monkeypatch.delenv("RP_REX004_QUALIFICATION", raising=False)
    monkeypatch.setattr(
        qualification, "verify", lambda *args: pytest.fail("unsafe context reached profile access")
    )
    with pytest.raises(RuntimeError, match="explicit owned GCP staging context"):
        qualification.guard()


def test_ambiguous_submission_retains_child_reservation(monkeypatch):
    from google.cloud import run_v2

    env = {
        "RP_RESEARCH_OBSERVATION_WRITER_CONFIG": json.dumps(
            {"plugin": "postgresql", "host": "localhost", "database": "rex004_test"}
        ),
        "RP_REX004_RATE_CARD": Path("config/research/gcp-rate-card.example.json").read_text(),
        "RP_REX004_CHILD_JOBS": json.dumps(
            {"alice": "projects/qtr-jarvis-stage/locations/us-central1/jobs/rex004-alice"}
        ),
    }
    acquired, finished = [], []

    class Ledger:
        def acquire(self, *args):
            attempt = "controller" if not acquired else "child"
            acquired.append(attempt)
            return attempt

        def finish(self, attempt, state):
            finished.append((attempt, state))

        def close(self):
            pass

    def ambiguous(**kwargs):
        raise TimeoutError("provider may already have started the child")

    monkeypatch.setattr(qualification, "guard", lambda: env)
    monkeypatch.setattr(qualification, "append_observation", lambda *args, **kwargs: None)
    monkeypatch.setattr(qualification.AdmissionConfig, "from_env", lambda *args: None)
    monkeypatch.setattr(qualification, "Admission", lambda *args: Ledger())
    monkeypatch.setattr(run_v2, "JobsClient", lambda: SimpleNamespace(run_job=ambiguous))
    with pytest.raises(TimeoutError):
        qualification.controller()
    assert acquired == ["controller", "child"]
    assert finished == [("controller", "failed")]
