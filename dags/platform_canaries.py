"""Opt-in continuous synthetic checks; no business partitions or market queries."""

from datetime import timedelta

import pendulum
from airflow.sdk import DAG, task

with DAG(
    dag_id="platform_canaries",
    description="Scratch object, tiny batch, remote log, dedicated secret and notebook forward",
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    schedule="*/15 * * * *",
    catchup=False,
    default_args={"owner": "platform", "retries": 0},
    max_active_runs=1,
    is_paused_upon_creation=True,
    dagrun_timeout=timedelta(minutes=7),
    tags=["operations", "synthetic"],
) as dag:

    @task(task_id="verify_canaries", retries=0, execution_timeout=timedelta(minutes=6))
    def exercise():
        from jobs.common.canaries import run

        try:
            results = run()
        except Exception:
            raise RuntimeError("canary configuration or result delivery unavailable") from None
        if not all(results.values()):
            raise RuntimeError("synthetic canary failed; inspect bounded canary_result metrics")

    exercise()
