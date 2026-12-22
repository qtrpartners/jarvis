"""Manual provider qualification DAGs. Business schedules remain independent."""

from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow.sdk import DAG

from dags._common import DEFAULT_ARGS, LOCAL_TZ, dispatch, verify

SCENARIOS = [
    ("success_small", "small", "success", 0),
    ("success_medium", "medium", "success", 0),
    ("success_large_memory", "large-memory", "success", 17408),
    ("failure_small", "small", "failure", 0),
    ("retry_small", "small", "retry", 0),
    ("timeout_small", "small", "timeout", 0),
]

for scenario, class_name, mode, allocation in SCENARIOS:
    with DAG(
        dag_id=f"provider_contract_{scenario}",
        description=f"Manual native provider contract: {scenario}",
        start_date=pendulum.datetime(2026, 1, 1, tz=LOCAL_TZ),
        schedule=None,
        catchup=False,
        max_active_runs=1,
        is_paused_upon_creation=True,
        default_args=DEFAULT_ARGS,
        tags=["staging", "provider-contract", "manual"],
    ) as contract_dag:
        probe = dispatch(
            "run_provider_probe",
            "provider_probe",
            env={
                "RP_STAGING_PROBE_ID": "{{ dag_run.conf['probe_id'] }}",
                "RP_PROVIDER_PROBE_MODE": mode,
                "RP_PROVIDER_PROBE_ATTEMPT": "{{ ti.try_number }}",
                "RP_PROVIDER_PROBE_ALLOCATION_MIB": str(allocation),
            },
            resource_class=class_name,
        )
        probe.retries = 1 if mode == "retry" else 0
        probe.retry_delay = timedelta(seconds=5)
        probe.retry_exponential_backoff = False
        if mode == "timeout":
            probe.execution_timeout = timedelta(seconds=120)
        check = verify.override(task_id="verify_provider_probe")(
            kind="integration",
            dataset="provider_probe",
            ds="{{ ds }}",
            probe_id="{{ dag_run.conf['probe_id'] }}",
        )
        probe >> check
    globals()[contract_dag.dag_id] = contract_dag
