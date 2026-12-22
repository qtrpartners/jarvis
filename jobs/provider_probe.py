"""Staging-only provider contracts; no vendor or market-data input path."""

from __future__ import annotations

import os
import time

from jobs.common import storage
from jobs.common.harness import JobContext, JobResult, entrypoint
from jobs.common.resources import resource_class

PROBE = "provider_probe"


def run(ctx: JobContext) -> JobResult:
    if ctx.settings.env != "stage":
        raise RuntimeError("provider contracts require staging")
    mode = os.environ.get("RP_PROVIDER_PROBE_MODE", "success")
    attempt = int(os.environ.get("RP_PROVIDER_PROBE_ATTEMPT", "1"))
    if mode not in {"success", "failure", "retry", "timeout"} or not 1 <= attempt <= 2:
        raise ValueError("invalid provider probe scenario")
    prefix = storage.integration_prefix(PROBE, ctx.run_date, os.environ["RP_STAGING_PROBE_ID"])
    if mode == "failure" or (mode == "retry" and attempt == 1):
        raise RuntimeError("PROVIDER_PROBE_CONTROLLED_FAILURE")
    if mode == "timeout":
        # The manually triggered timeout DAG has a shorter controller deadline.
        # Real provider termination must stop this process and retain the charge.
        time.sleep(3600)
        raise RuntimeError("provider termination deadline was not enforced")
    shape = resource_class(os.environ["RP_RESOURCE_CLASS"])
    allocation = int(os.environ.get("RP_PROVIDER_PROBE_ALLOCATION_MIB", "0"))
    if not 0 <= allocation <= (shape["memory_gib"] * 1024 - 1024):
        raise ValueError("probe allocation exceeds the accepted envelope")
    memory = bytearray(allocation * 1024 * 1024)
    # Touch pages so an accepted large-memory receipt reflects resident work.
    for position in range(0, len(memory), 4096):
        memory[position] = 1
    payload = {
        "schema_version": 1,
        "probe_id": os.environ["RP_STAGING_PROBE_ID"],
        "run_id": ctx.run_id,
        "mode": mode,
        "attempt": attempt,
        "resource_class": os.environ["RP_RESOURCE_CLASS"],
        "allocated_mib": allocation,
        "result": "pass",
        "padding": "synthetic-provider-contract-" * 8,
    }
    storage.write_json(f"{prefix}/result.json", payload)
    return JobResult(output_prefix=prefix, rows=1, metadata=payload)


if __name__ == "__main__":
    entrypoint(PROBE, run)
