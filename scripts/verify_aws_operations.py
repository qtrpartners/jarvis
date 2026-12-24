"""Read-only AWS metric delivery verification; absent/stale never becomes zero."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta


def inventory(environment: str, hosts: dict, databases: dict) -> list[dict]:
    if (
        environment not in {"dev", "stage", "prod"}
        or set(hosts) != {"control", "feed", "notebook"}
        or set(databases) != {"metadata", "admission"}
    ):
        raise ValueError("metric inventory requires the exact environment/host/SQL bindings")
    result = []

    def add(name, metric, dimensions, *, namespace="Jarvis/v1", stat="Average", age=900):
        result.append(
            {
                "name": name,
                "namespace": namespace,
                "metric": metric,
                "dimensions": dimensions,
                "stat": stat,
                "max_age_seconds": age,
            }
        )

    env = {"environment": environment}
    for metric in ["control_up", "scheduler_heartbeat_age_seconds"]:
        add(metric, metric, env)
    for role, instance in hosts.items():
        for metric in ["host_role_up", "host_memory_used_percent", "host_disk_used_percent"]:
            add(role + "/" + metric, metric, {**env, "role": role})
        add(
            role + "/cpu", "CPUUtilization", {"InstanceId": instance}, namespace="AWS/EC2", age=1800
        )
    for role, identifier in databases.items():
        for metric in [
            "CPUUtilization",
            "DatabaseConnections",
            "FreeStorageSpace",
            "FreeableMemory",
        ]:
            add(
                role + "/" + metric,
                metric,
                {"DBInstanceIdentifier": identifier},
                namespace="AWS/RDS",
                age=1800,
            )
    for check in ["object_io", "secret_access", "batch", "remote_logs", "notebook_tunnel"]:
        add("canary/" + check, "canary_result", {**env, "canary": check}, stat="Minimum", age=3600)
    for metric, state in [("job_attempts", "succeeded"), ("resource_attempts", "complete")]:
        add(
            metric,
            metric,
            {**env, "job": "staging_probe", "state": state, "resource_class": "small"},
            stat="Sum",
            age=7200,
        )
    add(
        "publication_events",
        "publication_events",
        {**env, "job": "staging_probe", "state": "published"},
        stat="Sum",
        age=7200,
    )
    return result


def verify(client, metrics: list[dict], *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    if now.tzinfo is None or not metrics or len(metrics) > 100:
        raise ValueError("metric observation requires an aware clock and bounded inventory")
    queries = []
    for index, metric in enumerate(metrics):
        queries.append(
            {
                "Id": "m" + str(index),
                "ReturnData": True,
                "MetricStat": {
                    "Metric": {
                        "Namespace": metric["namespace"],
                        "MetricName": metric["metric"],
                        "Dimensions": [
                            {"Name": key, "Value": value}
                            for key, value in sorted(metric["dimensions"].items())
                        ],
                    },
                    "Period": 60 if metric["namespace"] == "Jarvis/v1" else 300,
                    "Stat": metric["stat"],
                },
            }
        )
    rows = {
        query["Id"]: {"name": metric["name"], "state": "unavailable"}
        for query, metric in zip(queries, metrics, strict=True)
    }
    try:
        response = client.get_metric_data(
            MetricDataQueries=queries,
            StartTime=now - timedelta(seconds=7200),
            EndTime=now,
            ScanBy="TimestampDescending",
            MaxDatapoints=10000,
        )
        if response.get("NextToken"):
            raise ValueError("metric observation exceeds the data bound")
        seen = set()
        for data in response.get("MetricDataResults", []):
            key = data["Id"]
            if key not in rows or key in seen:
                raise ValueError("unknown or duplicate metric response")
            seen.add(key)
            if data.get("StatusCode") != "Complete":
                rows[key]["state"] = "error"
                continue
            stamps, values = data.get("Timestamps", []), data.get("Values", [])
            if not stamps or len(stamps) != len(values):
                continue
            latest = max(zip(stamps, values, strict=True), key=lambda pair: pair[0])
            age = (now - latest[0]).total_seconds()
            if (
                isinstance(latest[1], bool)
                or not math.isfinite(latest[1])
                or latest[1] < 0
                or age < 0
            ):
                rows[key]["state"] = "error"
            elif age > metrics[int(key[1:])]["max_age_seconds"]:
                rows[key]["state"] = "stale"
            else:
                rows[key].update(
                    state="observed", value=latest[1], observed_at_utc=latest[0].isoformat()
                )
    except Exception:
        for row in rows.values():
            row["state"] = "error"
            row.pop("value", None)
            row.pop("observed_at_utc", None)
    return {
        "at_utc": now.isoformat(),
        "result": "pass" if all(row["state"] == "observed" for row in rows.values()) else "failed",
        "metrics": list(rows.values()),
        "proves_notification_delivery": False,
    }
