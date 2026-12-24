"""Airflow adapter for the bounded, reviewed Container Apps Jobs client."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from airflow.exceptions import AirflowException
from airflow.models import BaseOperator

from ctl.azure_jobs import connected, start_recorded
from jobs.common.resources import resource_class


class AzureJobsOperator(BaseOperator):
    template_fields = ("args", "overrides")

    def __init__(self, *, args: list[str], overrides: dict[str, str], class_name: str, **kwargs):
        if kwargs.pop("retries", 0):
            raise ValueError("Azure Jobs requires explicit reconciliation before retry")
        super().__init__(retries=0, **kwargs)
        self.args, self.overrides, self.class_name = args, overrides, class_name
        self.identifier: str | None = None

    def execute(self, context):
        config = dict(os.environ)
        task = context["ti"]
        logical = [task.dag_id, context["run_id"], task.task_id, getattr(task, "map_index", -1)]
        key = hashlib.sha256(json.dumps(logical).encode()).hexdigest()
        receipt = (
            Path(config.get("AIRFLOW_HOME", "/opt/airflow"))
            / "logs/azure-intents"
            / (key + ".json")
        )
        # Existing intent blocks a manual rerun too. Operators reconcile the
        # exact provider execution before clearing this durable admission record.
        with connected(config, self.class_name) as jobs:
            self.identifier = start_recorded(jobs, self.args, self.overrides, receipt)
            self.log.info("Azure execution: %s", self.identifier)
            deadline = time.monotonic() + resource_class(self.class_name)["timeout_seconds"] + 300
            while time.monotonic() < deadline:
                state = jobs.status(self.identifier)
                if state == "succeeded":
                    return self.identifier
                if state in {"failed", "cancelled"}:
                    raise AirflowException("Azure job terminated without success")
                time.sleep(10)
            jobs.cancel(self.identifier)
            raise AirflowException("Azure execution deadline reached; cancellation requested")

    def on_kill(self):
        if self.identifier:
            with connected(dict(os.environ), self.class_name) as jobs:
                jobs.cancel(self.identifier)
