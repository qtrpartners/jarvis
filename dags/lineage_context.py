"""Propagate the maintained provider's exact task-attempt UUID to batch jobs."""

from __future__ import annotations

import json

from jobs.common.lineage import Policy


def inject_parent(context):
    from airflow.providers.openlineage.utils.utils import get_task_instance_run_id

    policy = Policy.from_env()
    task = context["task"]
    instance = context["ti"]
    parent = {
        "job": {
            "namespace": "jarvis://" + policy.environment + "/airflow",
            "name": instance.dag_id + "." + instance.task_id,
        },
        "run": {"runId": get_task_instance_run_id(instance, logical_date=context["logical_date"])},
    }
    value = json.dumps(parent, sort_keys=True, separators=(",", ":"))
    # These are non-secret overrides on the existing provider operators.
    if hasattr(task, "container_overrides"):
        task.container_overrides.setdefault("environment", []).append(
            {"name": "RP_LINEAGE_PARENT", "value": value}
        )
    elif (
        isinstance(getattr(task, "overrides", None), dict)
        and "container_overrides" in task.overrides
    ):
        task.overrides["container_overrides"][0].setdefault("env", []).append(
            {"name": "RP_LINEAGE_PARENT", "value": value}
        )
    elif isinstance(getattr(task, "overrides", None), dict):
        task.overrides["RP_LINEAGE_PARENT"] = value
    elif hasattr(task, "environment_variables"):
        task.environment_variables["RP_LINEAGE_PARENT"] = value
    else:
        raise ValueError("provider does not expose the qualified task environment contract")
