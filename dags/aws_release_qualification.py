"""Manual-only, admission-accounted synthetic release acceptance."""

import os
from datetime import UTC, datetime

from airflow import DAG

from dags._providers import dispatch_aws

if os.environ.get("RP_CLOUD") == "aws":
    with DAG(
        "aws_release_qualification",
        schedule=None,
        start_date=datetime(2026, 1, 1, tzinfo=UTC),
        catchup=False,
        max_active_runs=1,
        is_paused_upon_creation=True,
        default_args={"retries": 0},
        tags=["operations", "synthetic", "release"],
    ) as dag:
        dispatch_aws(
            "probe",
            [
                "python",
                "-m",
                "jobs.aws_release_probe",
                "--release-id",
                "{{ dag_run.conf['release_id'] }}",
            ],
            {
                "RP_RESOURCE_CLASS": "small",
                "RP_CONFIG_FINGERPRINT": os.environ.get("RP_CONFIG_FINGERPRINT", ""),
                "RP_COST_PROJECT": os.environ.get("RP_COST_PROJECT", "jarvis"),
                "RP_COST_OWNER": os.environ.get("RP_COST_OWNER", "platform"),
            },
            "small",
        )
