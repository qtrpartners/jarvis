"""Initially paused AWS operations canaries; no market-data task."""

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


def check() -> None:
    from jobs.common.aws_canaries import run

    if run()["result"] != "pass":
        raise RuntimeError("AWS synthetic operations check failed; inspect bounded canary metrics")


if os.environ.get("RP_CLOUD") == "aws":
    with DAG(
        "aws_synthetic_canaries",
        schedule="*/15 * * * *",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        max_active_runs=1,
        max_consecutive_failed_dag_runs=1,
        is_paused_upon_creation=True,
        default_args={"retries": 0, "execution_timeout": timedelta(minutes=8)},
        tags=["operations", "synthetic"],
    ) as dag:
        PythonOperator(task_id="check", python_callable=check)
