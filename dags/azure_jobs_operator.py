"""Airflow adapter for the bounded, reviewed Container Apps Jobs client."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from airflow.exceptions import AirflowException
from airflow.models import BaseOperator

from ctl.azure_jobs import connected, retry_failed_recorded, start_recorded
from jobs.common.resources import resource_class


class AzureJobsOperator(BaseOperator):
    template_fields = ("args", "overrides")

    def __init__(self, *, args: list[str], overrides: dict[str, str], class_name: str, **kwargs):
        retries = kwargs.pop("retries", 0)
        if type(retries) is not int or retries not in {0, 1}:
            raise ValueError("Azure Jobs permits at most one confirmed-failure retry")
        super().__init__(retries=retries, **kwargs)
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
        attempt = getattr(task, "try_number", 1)
        if type(attempt) is not int or not 1 <= attempt <= self.retries + 1:
            raise AirflowException("Azure task attempt exceeds its bounded retry policy")
        # Never clear an intent. A separate second intent is allowed only after
        # ARM confirms the first exact execution failed. Ambiguity blocks retry.
        with connected(config, self.class_name) as jobs:
            if attempt == 1:
                self.identifier = start_recorded(jobs, self.args, self.overrides, receipt)
            else:
                self.identifier = retry_failed_recorded(
                    jobs,
                    self.args,
                    self.overrides,
                    receipt,
                    receipt.with_name(key + "-attempt2.json"),
                )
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
