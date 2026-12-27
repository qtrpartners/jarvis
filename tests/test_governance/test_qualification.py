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


@pytest.mark.parametrize("failure", ["submission", "execution_read"])
def test_ambiguous_submission_retains_child_reservation(monkeypatch, failure):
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

    def submitted(**kwargs):
        return SimpleNamespace(metadata=SimpleNamespace(name=kwargs["name"] + "/executions/owned"))

    monkeypatch.setattr(qualification, "guard", lambda: env)
    monkeypatch.setattr(qualification, "append_observation", lambda *args, **kwargs: None)
    monkeypatch.setattr(qualification.AdmissionConfig, "from_env", lambda *args: None)
    monkeypatch.setattr(qualification, "Admission", lambda *args: Ledger())
    monkeypatch.setattr(
        run_v2,
        "JobsClient",
        lambda: SimpleNamespace(run_job=ambiguous if failure == "submission" else submitted),
    )
    monkeypatch.setattr(
        run_v2, "ExecutionsClient", lambda: SimpleNamespace(get_execution=ambiguous)
    )
    with pytest.raises(TimeoutError):
        qualification.controller()
    assert acquired == ["controller", "child"]
    assert finished == [("controller", "failed")]


def test_job_scoped_polling_never_requests_location_wide_operation_access(monkeypatch):
    from google.cloud import run_v2

    job = "projects/qtr-jarvis-stage/locations/us-central1/jobs/rex004-alice"
    execution = job + "/executions/owned"
    env = {
        "RP_RESEARCH_OBSERVATION_WRITER_CONFIG": json.dumps(
            {"plugin": "postgresql", "host": "localhost", "database": "rex004_test"}
        ),
        "RP_REX004_RATE_CARD": Path("config/research/gcp-rate-card.example.json").read_text(),
        "RP_REX004_CHILD_JOBS": json.dumps({"alice": job}),
        "RP_REX004_SOURCE_REVISION": "owned_source",
    }
    acquired, finished, reads = [], [], []

    class Ledger:
        def acquire(self, *args):
            value = "controller" if not acquired else "child"
            acquired.append(value)
            return value

        def finish(self, *args):
            finished.append(args)

        def close(self):
            pass

    operation = SimpleNamespace(
        metadata=SimpleNamespace(name=execution),
        result=lambda **kwargs: pytest.fail("location-wide operation polling must not be used"),
    )

    def read_execution(**kwargs):
        assert kwargs == {"name": execution, "timeout": 30, "retry": None}
        reads.append(kwargs["name"])
        return SimpleNamespace(
            name=execution, completion_time=len(reads) == 2, succeeded_count=1, failed_count=0
        )

    monkeypatch.setattr(qualification, "guard", lambda: env)
    monkeypatch.setattr(qualification, "append_observation", lambda *args, **kwargs: None)
    monkeypatch.setattr(qualification.AdmissionConfig, "from_env", lambda *args: None)
    monkeypatch.setattr(qualification, "Admission", lambda *args: Ledger())
    monkeypatch.setattr(qualification.time, "sleep", lambda *args: None)
    monkeypatch.setattr(
        qualification.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout='{"cpu_seconds":2}'),
    )
    monkeypatch.setattr(
        run_v2, "JobsClient", lambda: SimpleNamespace(run_job=lambda **kwargs: operation)
    )
    monkeypatch.setattr(
        run_v2, "ExecutionsClient", lambda: SimpleNamespace(get_execution=read_execution)
    )
    result = qualification.controller()
    assert result["children"] == [{"actor": "alice", "attempt": "child", "execution": execution}]
    assert reads == [execution, execution]
    assert finished == [("child", "complete"), ("controller", "complete")]
