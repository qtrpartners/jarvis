"""Manual, paused, staging-only six-case native Azure acceptance matrix.

Expected failure/timeout tasks intentionally leave this DAG red. Acceptance
requires independent execution, output, log and admission-ledger verification.
"""

import os
from datetime import UTC, datetime, timedelta

from airflow import DAG

from dags.azure_jobs_operator import AzureJobsOperator

CASES = (
    ("small_success", "small", "success", 0),
    ("medium_success", "medium", "success", 0),
    ("large_memory_success", "large-memory", "success", 24576),
    ("controlled_failure", "small", "failure", 0),
    ("known_failure_retry", "small", "retry", 0),
    ("started_timeout", "small", "timeout", 0),
)

if (
    os.environ.get("RP_CLOUD") == "azure"
    and os.environ.get("RP_ENV") == "stage"
    and os.environ.get("RP_AZURE_BATCH_SERVICE") == "container-apps-jobs"
):
    with DAG(
        "azure_release_qualification",
        schedule=None,
        start_date=datetime(2026, 1, 1, tzinfo=UTC),
        catchup=False,
        max_active_runs=1,
        max_active_tasks=1,
        is_paused_upon_creation=True,
        default_args={"retries": 0},
        tags=["staging", "synthetic", "release-gate"],
    ) as dag:
        for name, class_name, mode, allocation in CASES:
            AzureJobsOperator(
                task_id=name,
                args=["job", "provider_probe", "--date", "{{ ds }}"],
                overrides={
                    "RP_STAGING_PROBE_ID": "{{ dag_run.conf['qualification_id'] }}-" + name,
                    "RP_PROVIDER_PROBE_MODE": mode,
                    "RP_PROVIDER_PROBE_ATTEMPT": "{{ ti.try_number }}" if mode == "retry" else "1",
                    "RP_PROVIDER_PROBE_ALLOCATION_MIB": str(allocation),
                },
                class_name=class_name,
                retries=1 if mode == "retry" else 0,
                retry_delay=timedelta(seconds=30),
                execution_timeout=timedelta(seconds=120 if mode == "timeout" else 900),
            )
