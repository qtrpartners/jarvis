"""The job harness.

Every job module is a function ``run(ctx) -> JobResult`` plus one line of
boilerplate. The harness supplies the things that must be identical across all
jobs and are easy to get subtly wrong in each one:

* an explicit ``--date`` (never ``today()`` inside job logic -- that makes
  backfills and reruns non-reproducible)
* idempotency: a completed partition is skipped unless ``--force``
* an output-size assertion, so a job that writes an empty file fails loudly
  instead of reporting success
* the ``_SUCCESS`` marker that downstream tasks check
* a machine-readable result line on stdout for the dispatching DAG to read
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from jobs.common import storage
from jobs.common.config import Settings, get_settings
from jobs.common.data_access import DataAccessError
from jobs.common.data_access.contracts import validation_session
from jobs.common.logging import get_logger
from jobs.common.metrics import bounded, emit

RESULT_PREFIX = "JOB_RESULT "


@dataclass(frozen=True)
class JobContext:
    name: str
    run_date: date
    run_id: str
    force: bool
    settings: Settings
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class JobResult:
    output_prefix: str
    rows: int
    metadata: dict[str, Any] = field(default_factory=dict)
    archive_prefix: str | None = None
    expected_artifacts: tuple[str, ...] | None = None
    run_manifest: dict[str, Any] | None = None


JobFn = Callable[[JobContext], JobResult]


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:  # pragma: no cover - argparse renders this
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from exc


def build_parser(name: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"jobs.{name}")
    parser.add_argument(
        "--date",
        required=True,
        type=_parse_date,
        help="Logical date for this run (YYYY-MM-DD). Never defaulted on purpose.",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Airflow run id, or any correlation id. Defaults to a timestamp.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Recompute even if the partition is already marked complete.",
    )
    return parser


def main(name: str, run: JobFn, argv: list[str] | None = None) -> int:
    """Measure attempts independently of business state and publication validity."""
    args = build_parser(name).parse_args(argv)
    labels = {
        "job": bounded("job", name),
        "resource_class": bounded("resource_class", os.environ.get("RP_RESOURCE_CLASS", "")),
    }
    started, state = time.monotonic(), "failed"
    emit("job_attempts", 1, **labels, state="started")
    try:
        code = _execute(name, run, args)
        state = "succeeded" if code == 0 else "failed"
        return code
    finally:
        emit("job_attempts", 1, **labels, state=state)
        emit("job_duration_seconds", time.monotonic() - started, **labels, state=state)


def _execute(name: str, run: JobFn, args: argparse.Namespace) -> int:
    log = get_logger(f"jobs.{name}")

    settings = get_settings()
    if settings.env == "prod" and not os.environ.get("RP_RESOURCE_ATTEMPT"):
        log.error("job.resource_admission_required", extra={"job": name})
        return 1
    run_id = args.run_id or f"manual__{int(time.time())}"
    ctx = JobContext(
        name=name,
        run_date=args.date,
        run_id=run_id,
        force=args.force,
        settings=settings,
        extra={},
    )

    log.info(
        "job.start",
        extra={
            "job": name,
            "run_date": ctx.run_date.isoformat(),
            "run_id": run_id,
            "env": settings.env,
        },
    )
    started = time.monotonic()

    try:
        with validation_session() as reads:
            result = run(ctx)
        ctx.extra["output_prefix"] = result.output_prefix
        if any(
            not evidence.get("completed")
            or not evidence.get("contract_validation", {}).get("verified")
            for evidence in reads
        ):
            raise DataAccessError("job inputs lack complete contract verification")
        if result.metadata.get("skipped"):
            previous = storage.read_json(f"{result.output_prefix}/{storage.SUCCESS_MARKER}")
            storage.require_artifacts(
                storage.artifact_manifest(result.output_prefix), result.expected_artifacts
            )
            if previous.get("publication_schema_version") != 1 or (
                storage.artifact_manifest(result.output_prefix) != previous.get("artifacts")
            ):
                raise DataAccessError(
                    "cached artifact evidence is missing or changed; rerun explicitly"
                )
            emit("publication_events", 1, job=bounded("job", name), state="cached")
            print(
                RESULT_PREFIX + json.dumps(asdict(result) | {"bytes": previous["bytes"]}),
                flush=True,
            )
            return 0
        if result.run_manifest is not None:
            from jobs.common.research.models import RunManifest

            manifest = RunManifest.model_validate(result.run_manifest)
            for output in manifest.outputs:
                if not output.uri.startswith(result.output_prefix.rstrip("/") + "/"):
                    raise DataAccessError("research output escapes the run prefix")
                path = output.uri.removeprefix(result.output_prefix.rstrip("/") + "/")
                matches = [
                    item
                    for item in storage.artifact_manifest(result.output_prefix)
                    if item["path"] == path
                ]
                if len(matches) != 1 or (matches[0]["sha256"], matches[0]["bytes"]) != (
                    output.sha256,
                    output.bytes,
                ):
                    raise DataAccessError("research output does not resolve to recorded bytes")
            storage.write_json(
                result.output_prefix + "/run-manifest.json", manifest.model_dump(mode="json")
            )
        artifacts = storage.artifact_manifest(result.output_prefix)
        storage.require_artifacts(artifacts, result.expected_artifacts)
        if result.archive_prefix and storage.artifact_manifest(result.archive_prefix) != artifacts:
            raise DataAccessError("derived archive does not match the candidate output")
    except DataAccessError as error:
        prefix = ctx.extra.get("output_prefix")
        if prefix:
            storage.clear_success(prefix)
        log.error("job.input_rejected", extra={"job": name, "error_code": type(error).__name__})
        return 1
    except Exception:
        prefix = ctx.extra.get("output_prefix")
        if prefix:
            storage.clear_success(prefix)
        log.error("job.failed", extra={"job": name, "trace": traceback.format_exc()})
        return 1

    written = sum(entry["bytes"] for entry in artifacts)
    if written < settings.min_output_bytes:
        # The failure mode this exists to catch: an upstream API returns an
        # empty body, the job writes a zero-row parquet, every downstream task
        # succeeds, and the gap is discovered a month later.
        log.error(
            "job.output_too_small",
            extra={"job": name, "bytes": written, "minimum": settings.min_output_bytes},
        )
        return 1

    resource = {}
    if os.environ.get("RP_RESOURCE_CLASS"):
        from jobs.common.resources import cost_labels

        resource = {
            "resource": cost_labels(os.environ["RP_RESOURCE_CLASS"]),
            "resource_attempt": os.environ.get("RP_RESOURCE_ATTEMPT"),
        }
    metadata = {
        **resource,
        "job": name,
        "run_date": ctx.run_date.isoformat(),
        "run_id": run_id,
        "rows": result.rows,
        "bytes": written,
        **result.metadata,
        "completed_at": datetime.now().astimezone().isoformat(),
        "publication_schema_version": 1,
        "inputs": reads,
        "artifacts": artifacts,
        "expected_artifacts": result.expected_artifacts,
        "recovered_temporary_objects": ctx.extra.get("recovered_temporary_objects", 0),
    }
    if os.environ.get("RP_LINEAGE_CONFIG"):
        from jobs.common.lineage import publication_event

        try:
            metadata["lineage"] = {
                "state": "journalled",
                "event": publication_event(metadata, result.output_prefix, result.run_manifest),
            }
        except Exception as error:
            metadata["lineage"] = {
                "state": "needs_reconciliation",
                "error_type": type(error).__name__,
            }
            log.error("lineage.intent_failed", extra={"error_code": type(error).__name__})
    try:
        if result.archive_prefix and not storage.is_complete(result.archive_prefix):
            storage.mark_success(result.archive_prefix, metadata)
        storage.mark_success(result.output_prefix, metadata)
    except Exception:
        emit("publication_events", 1, job=bounded("job", name), state="failed")
        raise
    emit("publication_events", 1, job=bounded("job", name), state="published")
    emit("publication_bytes", written, job=bounded("job", name))
    if metadata.get("lineage", {}).get("state") == "journalled":
        from jobs.common.lineage import Outbox, Policy

        try:
            identity = Outbox(Policy.from_env()).enqueue(metadata["lineage"]["event"])
            log.info("lineage.indexed", extra={"event_id": identity})
        except Exception as error:
            log.warning(
                "lineage.index_deferred",
                extra={
                    "error_code": type(error).__name__,
                    "publication_uri": result.output_prefix + "/_SUCCESS",
                },
            )

    elapsed = time.monotonic() - started
    log.info(
        "job.done",
        extra={"job": name, "rows": result.rows, "bytes": written, "seconds": round(elapsed, 2)},
    )
    # Parsed by the dispatching DAG; keep the format stable.
    print(
        RESULT_PREFIX
        + json.dumps(
            {key: value for key, value in asdict(result).items() if key != "run_manifest"}
            | {"bytes": written}
        ),
        flush=True,
    )
    return 0


def entrypoint(name: str, run: JobFn) -> None:
    """``if __name__ == '__main__': entrypoint('pull_ohlcv', run)``"""
    sys.exit(main(name, run))


def skip_if_complete(ctx: JobContext, prefix: str) -> bool:
    """True when this partition is already done and the run is not forced."""
    ctx.extra["output_prefix"] = prefix
    if ctx.force:
        storage.clear_success(prefix)
    if not storage.is_complete(prefix):
        ctx.extra["recovered_temporary_objects"] = storage.recover_temporary_objects(prefix)
        return False
    if storage.is_complete(prefix):
        get_logger(f"jobs.{ctx.name}").info(
            "job.skipped_complete", extra={"job": ctx.name, "prefix": prefix}
        )
        return True
    return False
