"""Actual Airflow adapter with an offline provider, durable intent and no retry."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from airflow.exceptions import AirflowException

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
