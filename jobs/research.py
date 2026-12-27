"""Durable research execution from a committed project baked into the image."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from jobs.common import storage
from jobs.common.harness import JobContext, JobResult, entrypoint
from jobs.common.research.models import (
    BuildContract,
    OutputReference,
    ResearchError,
    ResearchRequest,
)
from jobs.common.research.project import sha
from jobs.common.research.runner import evaluate, runtime_identity


def run(ctx: JobContext) -> JobResult:
    os.environ["RP_ANALYSIS_MODE"] = "governed"
    request = ResearchRequest.model_validate_json(os.environ.get("RP_RESEARCH_REQUEST", ""))
    if request.run_id != ctx.run_id or request.run_date != ctx.run_date:
        raise ResearchError("research job arguments differ from the submitted request")
    if os.environ.get("RP_IMAGE_DIGEST") != request.image_digest:
        raise ResearchError("research image differs from submission")
    if os.environ.get("RP_RESOURCE_CLASS") != request.resource_class:
        raise ResearchError("research allocation differs from submission")
    if os.environ.get("PYTHONHASHSEED") != str(request.seed):
        raise ResearchError("research worker must start with the recorded hash seed")
    from jobs.common.profiles import verify

    if Path("/app/runtime-profile.json").exists():
        if request.runtime_profile is None:
            raise ResearchError("profiled worker requires a pinned research runtime profile")
        verify(request.runtime_profile)
    elif request.runtime_profile is not None:
        raise ResearchError("worker has no baked runtime profile")
    project = Path(os.environ.get("RP_RESEARCH_PROJECT_ROOT", "/app/research-project"))
    build = BuildContract.model_validate_json(
        Path(os.environ.get("RP_RESEARCH_BUILD_FILE", "/app/research-build.json")).read_text()
    )
    lock = Path(os.environ.get("RP_RESEARCH_PLATFORM_LOCK", "/app/uv.lock"))
    if sha(lock.read_bytes()) != request.dependency_lock_hash:
        raise ResearchError("project lock does not match the executing platform lock")
    prefix = storage.artifact_prefix("research", request.run_id)
    if storage.exists(prefix):
        raise ResearchError(
            "research run IDs cannot replace prior or partial output; use a new run ID"
        )
    ctx.extra["output_prefix"] = prefix
    started = datetime.now(UTC)
    runtime, runtime_hash = runtime_identity()
    if request.expected_runtime_hash and request.expected_runtime_hash != runtime_hash:
        raise ResearchError("reproduction runtime differs from the original environment")
    temporal_receipt: dict = {}
    cache_receipt: dict = {}
    metrics = evaluate(
        request, project, build, temporal_receipt=temporal_receipt, cache_receipt=cache_receipt
    )
    result_uri = prefix + "/result.json"
    storage.write_json(result_uri, {"metrics": metrics})
    result = storage.artifact_manifest(prefix)[0]
    manifest = {
        "schema_version": 1,
        "request": request.model_dump(mode="json"),
        "code": build.model_dump(mode="json"),
        "started_at": started.isoformat(),
        "completed_at": datetime.now(UTC).isoformat(),
        "runtime": runtime,
        "runtime_hash": runtime_hash,
        "inputs": [pin.model_dump(mode="json") for pin in request.inputs],
        "point_in_time": temporal_receipt or None,
        "result_cache": cache_receipt if request.cache_mode != "off" else None,
        "metrics": metrics,
        "outputs": [
            OutputReference(
                uri=result_uri, sha256=result["sha256"], bytes=result["bytes"]
            ).model_dump()
        ],
    }
    return JobResult(
        prefix,
        1,
        {
            "manifest_uri": prefix + "/run-manifest.json",
            "result_uri": result_uri,
            "research_run_id": request.run_id,
        },
        expected_artifacts=("result.json", "run-manifest.json"),
        run_manifest=manifest,
    )


if __name__ == "__main__":
    entrypoint("research", run)
