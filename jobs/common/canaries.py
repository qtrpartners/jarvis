"""GCP synthetic checks. Fixed scratch/secret boundaries; no market data inputs."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from jobs.common.metrics import event

CHECKS = ("object_io", "secret_access", "batch", "remote_logs", "notebook_tunnel")
SENTINEL = "jarvis-synthetic-canary-v1"


def scope():
    project = os.environ["RP_PROJECT_ID"]
    environment = os.environ["RP_ENV"]
    region = os.environ["RP_REGION"]
    bucket = os.environ["RP_CANARY_BUCKET"]
    if (
        not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project)
        or environment not in {"dev", "stage", "prod"}
        or not re.fullmatch(r"[a-z]+-[a-z0-9]+[0-9]", region)
        or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]", bucket)
    ):
        raise ValueError("invalid canary scope")
    return project, environment, region, bucket


def probe_id(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("invalid canary identifier")
    return value


def payload(identifier: str, environment: str) -> dict:
    return {
        "schema_version": 1,
        "probe_id": probe_id(identifier),
        "environment": environment,
        "synthetic": SENTINEL,
    }


def worker(identifier: str, *, objects=None, secrets=None, logger=None) -> bool:
    """One bounded synthetic object round trip and dedicated-secret access."""
    project, environment, _, bucket = scope()
    identifier = probe_id(identifier)
    if objects is None:
        from google.cloud.storage import Client

        objects = Client(project=project)
    if secrets is None:
        from google.cloud import secretmanager

        secrets = secretmanager.SecretManagerServiceClient()
    if logger is None:
        from google.cloud.logging_v2.services.logging_service_v2 import LoggingServiceV2Client

        logger = LoggingServiceV2Client()
    blob = objects.bucket(bucket).blob(f"canaries/{identifier}.json")
    # Avoid provider exception details/secret payloads in tracebacks.
    try:
        blob.upload_from_string(
            json.dumps(payload(identifier, environment)),
            content_type="application/json",
            timeout=20,
            retry=None,
        )
        if json.loads(blob.download_as_bytes(timeout=20, retry=None)) != payload(
            identifier, environment
        ):
            return False
        secret = secrets.access_secret_version(
            request={
                "name": f"projects/{project}/secrets/jarvis-{environment}-canary/versions/latest"
            },
            timeout=20,
            retry=None,
        )
        if secret.payload.data != SENTINEL.encode():
            return False
        logger.write_log_entries(
            request={
                "log_name": f"projects/{project}/logs/jarvis-canary-receipts",
                "resource": {
                    "type": "cloud_run_job",
                    "labels": {
                        "project_id": project,
                        "location": scope()[2],
                        "job_name": f"jarvis-{environment}-canary",
                    },
                },
                "entries": [
                    {
                        "json_payload": {
                            "msg": "platform.canary_receipt",
                            "probe_id": identifier,
                            "environment": environment,
                        }
                    }
                ],
            },
            timeout=10,
            retry=None,
        )
        return True
    except Exception:
        return False


def notebook_ready(port: int, *, opener=None) -> bool:
    """Exercise an explicitly provisioned loopback SSH forward, without tokens."""
    if not 1024 <= port <= 65535:
        return False
    try:
        # Disallow proxies and redirects: the probe must stay on the forward.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = (
            opener
            or urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open
        )
        with opener(f"http://127.0.0.1:{port}/api/status", timeout=5) as response:
            body = response.read(65537)
            if response.status != 200 or len(body) > 65536:
                return False
            status = json.loads(body)
            return (
                isinstance(status, dict)
                and all(
                    type(status.get(key)) is int and status[key] >= 0
                    for key in ("connections", "kernels")
                )
                and all(
                    isinstance(status.get(key), str)
                    and datetime.fromisoformat(status[key].replace("Z", "+00:00")).tzinfo
                    is not None
                    for key in ("started", "last_activity")
                )
            )
    except Exception:
        return False


def run(*, jobs=None, objects=None, logs=None, publish=None, sleep=time.sleep) -> dict[str, bool]:
    """One schedule obligation; independent results and no inferred successes."""
    project, environment, region, bucket = scope()
    if jobs is None:
        from google.cloud import run_v2

        jobs = run_v2.JobsClient()
    if objects is None:
        from google.cloud.storage import Client

        objects = Client(project=project)
    if logs is None:
        from google.cloud.logging_v2.services.logging_service_v2 import LoggingServiceV2Client

        logs = LoggingServiceV2Client()
    if publish is None:

        def publish(value):
            logs.write_log_entries(
                request={
                    "log_name": f"projects/{project}/logs/jarvis-canary-results",
                    "resource": {"type": "global", "labels": {"project_id": project}},
                    "entries": [{"json_payload": value}],
                },
                timeout=10,
                retry=None,
            )

    identifier = str(uuid4())
    started = datetime.now(UTC)
    results = dict.fromkeys(CHECKS, False)
    job_name = f"jarvis-{environment}-canary"
    blob = objects.bucket(bucket).blob(f"canaries/{identifier}.json")
    try:
        operation = jobs.run_job(
            request={
                "name": f"projects/{project}/locations/{region}/jobs/{job_name}",
                "overrides": {
                    "container_overrides": [{"args": ["--probe-id", identifier]}],
                    "task_count": 1,
                    "timeout": "90s",
                },
            },
            timeout=20,
            retry=None,
        )
        execution = operation.result(timeout=180)
        results["batch"] = (
            execution.succeeded_count == 1
            and execution.failed_count == 0
            and execution.cancelled_count == 0
        )
        if results["batch"]:
            results["object_io"] = json.loads(
                blob.download_as_bytes(timeout=20, retry=None)
            ) == payload(identifier, environment)
            # A successful worker only returns after verifying the dedicated secret.
            results["secret_access"] = results["object_io"]
    except Exception:
        pass
    # Bounded polling handles log ingestion delay. Exact run correlation excludes old receipts.
    try:
        for _ in range(6):
            entries = logs.list_log_entries(
                request={
                    "resource_names": [
                        f"projects/{project}/locations/global/buckets/_Default/views/jarvis-canary"
                    ],
                    "filter": (
                        f'resource.type="cloud_run_job" AND resource.labels.job_name="{job_name}" '
                        f'AND jsonPayload.msg="platform.canary_receipt" '
                        f'AND jsonPayload.probe_id="{identifier}" '
                        f'AND jsonPayload.environment="{environment}" '
                        f'AND timestamp>="{(started - timedelta(seconds=5)).isoformat()}"'
                    ),
                    "page_size": 1,
                },
                timeout=10,
                retry=None,
            )

            if any(True for _ in entries):
                results["remote_logs"] = True
                break
            sleep(5)
    except Exception:
        pass
    with suppress(ValueError):
        results["notebook_tunnel"] = notebook_ready(
            int(os.environ.get("RP_CANARY_NOTEBOOK_TUNNEL_PORT", "0"))
        )
    try:
        blob.delete(timeout=20, retry=None)
    except Exception:
        results["object_io"] = False  # Cleanup is part of the synthetic storage contract.
    # Delivery failure fails the task; success is never claimed from stdout alone.
    for check, good in results.items():
        publish(event("canary_result", int(good), canary=check))
    return results
