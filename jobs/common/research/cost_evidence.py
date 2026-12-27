"""Turn complete, independently retained Cloud Run events into priced evidence.

Cloud Monitoring's sampled request/startup counter is diagnostic, not a job
lifetime. No interpolation, counter-derived calibration or billing-export claim
is made here. The collector must retain the original provider responses.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from jobs.common.data_access.models import Model
from jobs.common.research.observability import Billing, ContainerLifetime, RateCard, compare_cost
from jobs.common.resources import resource_class


class MeterMeasurement(Model):
    schema_version: int = Field(ge=1, le=1)
    elapsed_seconds: float = Field(gt=0, le=300, allow_inf_nan=False)
    cpu_seconds: float = Field(gt=0, allow_inf_nan=False)
    cpu_quota: float = Field(gt=0, allow_inf_nan=False)
    memory_limit_bytes: int = Field(gt=0)
    peak_memory_bytes: int = Field(gt=0)
    source: str = Field(pattern=r"^cgroup_v[12]$")


def gcp_container_billing(
    execution: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    environment: str,
    cost_project: str,
    cost_owner: str,
    allocation: Literal["small", "medium", "large-memory", "gpu-l4"],
    expected_image: str,
    expected_revision: str,
) -> Billing:
    """Qualify one pinned CPU container, one successful attempt, one meter.

    Started is container readiness, not execution.startTime (which includes
    provisioning). The matching system exit event ends the instance window;
    control-plane completion is only an ordering check. This deliberately rejects
    retries, fan-out, sidecars, GPU, CPU boost and incomplete/ambiguous logs.
    Operations, not an untrusted researcher, collects and publishes this evidence.
    """
    reference = execution.get("name", "")
    match = re.fullmatch(
        r"projects/([a-z0-9-]+)/locations/([a-z0-9-]+)/jobs/([a-z0-9-]+)"
        r"/executions/([a-z0-9-]+)",
        reference,
    )
    if match is None:
        raise ValueError("invalid native execution reference")
    project, region, job, attempt = match.groups()
    template = execution.get("template", {})
    if (
        execution.get("job") != job
        or execution.get("taskCount") != 1
        or execution.get("parallelism") != 1
        or execution.get("succeededCount") != 1
        or any(execution.get(k, 0) for k in ("failedCount", "cancelledCount", "runningCount"))
        or execution.get("generation") != execution.get("observedGeneration")
        or not execution.get("generation")
        or template.get("maxRetries") != 0
        or len(template.get("containers", [])) != 1
        or allocation == "gpu-l4"
    ):
        raise ValueError("unqualified execution topology or terminal state")
    container = template["containers"][0]
    if container.get("image") != expected_image:
        raise ValueError("native image differs from the accepted candidate")
    command_args = container.get("args", [])
    if (
        container.get("command") != ["python"]
        or len(command_args) != 5
        or command_args[:3] != ["-m", "jobs.common.research.meter", "--seconds"]
        or command_args[-1] != "--busy"
    ):
        raise ValueError("unqualified meter command")
    requested_seconds = int(command_args[3])
    if not 1 <= requested_seconds <= 300:
        raise ValueError("unqualified meter duration")
    resources = container.get("resources", {})
    shape = resource_class(allocation)
    if (
        resources.get("limits")
        != {"cpu": str(shape["cpu"]), "memory": str(shape["memory_gib"]) + "Gi"}
        or resources.get("startupCpuBoost", False)
        or resources.get("cpuIdle", False)
    ):
        raise ValueError("unqualified allocation or billing mode")
    variables = container.get("env", [])
    env = {item["name"]: item.get("value") for item in variables}
    if len(env) != len(variables) or any(
        env.get(key) != value
        for key, value in {
            "RP_ENV": environment,
            "RP_CLOUD": "gcp",
            "RP_PROJECT_ID": project,
            "RP_REGION": region,
            "RP_COST_PROJECT": cost_project,
            "RP_COST_OWNER": cost_owner,
            "RP_REX004_SOURCE_REVISION": expected_revision,
        }.items()
    ):
        raise ValueError("native cost attribution mismatch")
    conditions = execution.get("conditions", [])
    starts = [
        c["lastTransitionTime"]
        for c in conditions
        if c.get("type") == "Started" and c.get("state") == "CONDITION_SUCCEEDED"
    ]
    ends = [
        c["lastTransitionTime"]
        for c in conditions
        if c.get("type") == "Completed" and c.get("state") == "CONDITION_SUCCEEDED"
    ]
    if len(starts) != 1 or ends != [execution.get("completionTime")]:
        raise ValueError("complete native start and completion required")
    if len(events) != 2:
        raise ValueError("exactly one meter and one native exit required")
    meter, exited = None, None
    for event in events:
        if event.get("resource") != {
            "type": "cloud_run_job",
            "labels": {"project_id": project, "location": region, "job_name": job},
        } or any(
            event.get("labels", {}).get(key) != value
            for key, value in {
                "run.googleapis.com/execution_name": attempt,
                "run.googleapis.com/task_index": "0",
                "run.googleapis.com/task_attempt": "0",
            }.items()
        ):
            raise ValueError("native event scope mismatch")
        log = event.get("logName")
        if log == f"projects/{project}/logs/run.googleapis.com%2Fstdout" and meter is None:
            measurement = MeterMeasurement.model_validate(event.get("jsonPayload"))
            if (
                measurement.elapsed_seconds < requested_seconds
                or measurement.memory_limit_bytes != shape["memory_gib"] * 1024**3
                or measurement.peak_memory_bytes > measurement.memory_limit_bytes
                or measurement.cpu_quota > shape["cpu"]
            ):
                raise ValueError("meter does not match native workload allocation or duration")
            meter = event
        elif (
            log == f"projects/{project}/logs/run.googleapis.com%2Fvarlog%2Fsystem"
            and event.get("textPayload") == "Container called exit(0)."
            and exited is None
        ):
            exited = event
        else:
            raise ValueError("ambiguous or unsuccessful native events")
    if meter is None or exited is None:
        raise ValueError("incomplete native events")
    instance = meter["labels"].get("instanceId")
    if not instance or instance != exited["labels"].get("instanceId"):
        raise ValueError("container instance mismatch")
    lifetime = ContainerLifetime(
        started_at=starts[0],
        meter_emitted_at=meter["timestamp"],
        exited_at=exited["timestamp"],
        execution_completed_at=execution["completionTime"],
        instance_id=instance,
        image=container["image"],
        source_revision=env["RP_REX004_SOURCE_REVISION"],
        cpu=shape["cpu"],
        memory_gib=shape["memory_gib"],
        evidence_sha256=hashlib.sha256(
            json.dumps(
                {"execution": execution, "events": events}, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest(),
    )
    # Both provider clocks must describe a container within this execution. Never
    # substitute create/startTime for a missing Started condition or exit event.
    created = datetime.fromisoformat(execution["createTime"])
    if created.tzinfo is None or created > lifetime.started_at:
        raise ValueError("invalid native creation timestamp")
    return Billing(
        region=region,
        resource_class=allocation,
        workload_reference=reference,
        estimated_billable_seconds=meter["jsonPayload"]["elapsed_seconds"],
        observed_billable_seconds=lifetime.seconds,
        source="gcp_run_container_lifecycle",
        lifetime=lifetime,
    )


def main(argv: list[str] | None = None) -> int:
    """Reproduce the gate from retained provider evidence without cloud access."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("execution", "events", "candidate", "rate-card"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--environment", required=True, choices=("dev", "stage", "prod"))
    parser.add_argument("--cost-project", required=True)
    parser.add_argument("--cost-owner", required=True)
    parser.add_argument(
        "--resource-class", required=True, choices=("small", "medium", "large-memory")
    )
    args = parser.parse_args(argv)

    def read(path: Path) -> Any:
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("oversized evidence")
        return json.loads(raw)

    try:
        execution, events, candidate, rate = (
            read(getattr(args, name)) for name in ("execution", "events", "candidate", "rate_card")
        )
        if events.get("nextPageToken"):
            raise ValueError("truncated provider event response")
        value = gcp_container_billing(
            execution,
            events["entries"],
            environment=args.environment,
            cost_project=args.cost_project,
            cost_owner=args.cost_owner,
            allocation=args.resource_class,
            expected_image=candidate["image"],
            expected_revision=candidate["source"],
        )
        rate_card = RateCard.model_validate(rate)
        comparison = compare_cost(value, rate_card)
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        print(
            "cost qualification rejected: invalid or incomplete provider evidence", file=sys.stderr
        )
        return 2
    print(
        json.dumps(
            {
                "schema_version": 1,
                "billing": value.model_dump(mode="json"),
                "rate_card": rate_card.model_dump(mode="json"),
                "comparison": comparison,
            },
            allow_nan=False,
            sort_keys=True,
            indent=2,
        )
    )
    return 0 if comparison["state"] == "within_tolerance" else 1


if __name__ == "__main__":
    raise SystemExit(main())
