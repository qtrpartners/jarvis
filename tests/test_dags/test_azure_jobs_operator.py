"""Airflow adapter: durable intents and native confirmation before bounded retry."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from airflow.exceptions import AirflowException

from ctl.azure_jobs import AzureJobError, SubmissionUnresolved
from dags import _providers
from dags import azure_jobs_operator as module
from tests.test_ctl.test_azure_jobs import JOB, fixture


def test_dispatch_selects_explicit_new_service_and_preserves_templates(monkeypatch):
    monkeypatch.setenv("RP_AZURE_BATCH_SERVICE", "container-apps-jobs")
    operator = _providers.dispatch_azure(
        "daily", ["job", "build_pnl", "--date", "{{ ds }}"], {}, "medium"
    )
    assert isinstance(operator, module.AzureJobsOperator)
    assert operator.retries == 0
    assert operator.execution_timeout.total_seconds() == 4200
    assert operator.template_fields == ("args", "overrides")


@pytest.mark.parametrize("state", ["succeeded", "failed", "cancelled"])
def test_execute_records_intent_once_and_tracks_terminal_state(tmp_path, monkeypatch, state):
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    _, accepted = fixture()
    target = SimpleNamespace(
        accepted=accepted,
        start=Mock(return_value=JOB + "/executions/exact"),
        status=Mock(return_value=state),
        cancel=Mock(),
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(module, "connected", connected)
    operator = module.AzureJobsOperator(
        task_id="daily",
        args=["job", "staging_probe", "--date", "2026-12-24"],
        overrides={},
        class_name="small",
    )
    context = {
        "ti": SimpleNamespace(dag_id="daily", task_id="daily", map_index=-1),
        "run_id": "scheduled-exact",
    }
    if state == "succeeded":
        assert operator.execute(context) == JOB + "/executions/exact"
    else:
        with pytest.raises(AirflowException, match="without success"):
            operator.execute(context)
    assert len(list((tmp_path / "logs/azure-intents").glob("*.json"))) == 1
    with pytest.raises(FileExistsError):
        operator.execute(context)
    assert target.start.call_count == 1
    operator.on_kill()
    target.cancel.assert_called_once_with(JOB + "/executions/exact")


@pytest.mark.parametrize("state", ["running", "unknown", "succeeded", "cancelled", "cancelling"])
def test_retry_never_starts_until_exact_prior_execution_failed(tmp_path, monkeypatch, state):
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    _, accepted = fixture()
    target = SimpleNamespace(
        accepted=accepted,
        start=Mock(return_value=JOB + "/executions/first"),
        status=Mock(return_value="failed"),
        cancel=Mock(),
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(module, "connected", connected)
    operator = module.AzureJobsOperator(
        task_id="daily",
        args=["job", "staging_probe", "--date", "2026-12-24"],
        overrides={},
        class_name="small",
        retries=1,
    )
    task = SimpleNamespace(dag_id="daily", task_id="daily", map_index=-1, try_number=1)
    context = {"ti": task, "run_id": "exact"}
    with pytest.raises(AirflowException):
        operator.execute(context)
    task.try_number = 2
    target.status.return_value = state
    with pytest.raises(AzureJobError, match="natively confirmed"):
        operator.execute(context)
    assert target.start.call_count == 1


def test_confirmed_failure_retry_has_own_durable_intent_and_no_third_start(tmp_path, monkeypatch):
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    _, accepted = fixture()
    target = SimpleNamespace(
        accepted=accepted,
        start=Mock(side_effect=[JOB + "/executions/first", JOB + "/executions/second"]),
        status=Mock(side_effect=["failed", "failed", "succeeded"]),
        cancel=Mock(),
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(module, "connected", connected)
    operator = module.AzureJobsOperator(
        task_id="daily",
        args=["job", "provider_probe", "--date", "2026-12-24"],
        overrides={"RP_PROVIDER_PROBE_MODE": "retry", "RP_PROVIDER_PROBE_ATTEMPT": "1"},
        class_name="small",
        retries=1,
    )
    task = SimpleNamespace(dag_id="daily", task_id="daily", map_index=-1, try_number=1)
    context = {"ti": task, "run_id": "exact"}
    with pytest.raises(AirflowException):
        operator.execute(context)
    task.try_number = 2
    operator.overrides["RP_PROVIDER_PROBE_ATTEMPT"] = "2"
    assert operator.execute(context) == JOB + "/executions/second"
    assert target.status.call_args_list[1].args == (JOB + "/executions/first",)
    assert len(list((tmp_path / "logs/azure-intents").glob("*.json"))) == 2
    with pytest.raises(FileExistsError):
        operator.execute(context)
    task.try_number = 3
    with pytest.raises(AirflowException, match="bounded"):
        operator.execute(context)
    assert target.start.call_count == 2


def test_unresolved_start_blocks_retry_even_if_provider_might_have_completed(tmp_path, monkeypatch):
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    _, accepted = fixture()
    target = SimpleNamespace(
        accepted=accepted,
        start=Mock(side_effect=SubmissionUnresolved("reconcile")),
        status=Mock(return_value="failed"),
        cancel=Mock(),
    )

    @contextmanager
    def connected(*args, **kwargs):
        yield target

    monkeypatch.setattr(module, "connected", connected)
    operator = module.AzureJobsOperator(
        task_id="daily",
        args=["job", "staging_probe", "--date", "2026-12-24"],
        overrides={},
        class_name="small",
        retries=1,
    )
    task = SimpleNamespace(dag_id="daily", task_id="daily", try_number=1)
    context = {"ti": task, "run_id": "exact"}
    with pytest.raises(SubmissionUnresolved):
        operator.execute(context)
    task.try_number = 2
    with pytest.raises(AzureJobError, match="natively confirmed"):
        operator.execute(context)
    target.status.assert_not_called()
    assert target.start.call_count == 1
