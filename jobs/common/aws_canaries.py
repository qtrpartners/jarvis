"""AWS-only synthetic operations: dedicated identity, prefix and test secret.

No business harness, market-data profile or vendor access is accepted. The
notebook check uses a fixed, parameter-free SSM document, not a remote shell grant.
"""

from __future__ import annotations

import json
import os
import re
import time
from contextlib import suppress
from uuid import UUID, uuid4

from ctl.aws_batch import exact_definition
from jobs.common.metrics import emit

CHECKS = ("object_io", "secret_access", "batch", "remote_logs", "notebook_tunnel")
SENTINEL = "jarvis-synthetic-canary-v1"


def configuration() -> dict[str, str]:
    result = {
        key: os.environ.get(key, "")
        for key in [
            "RP_ENV",
            "RP_REGION",
            "RP_AWS_ACCOUNT_ID",
            "RP_CANARY_BUCKET",
            "RP_CANARY_SECRET_ARN",
            "RP_CANARY_DEFINITION",
            "RP_BATCH_JOB_QUEUE",
            "RP_CANARY_NOTEBOOK_INSTANCE",
            "RP_CANARY_NOTEBOOK_DOCUMENT",
        ]
    }
    env, account, region = (result[key] for key in ["RP_ENV", "RP_AWS_ACCOUNT_ID", "RP_REGION"])
    if env not in {"dev", "stage", "prod"} or not re.fullmatch(r"[0-9]{12}", account):
        raise ValueError("invalid AWS canary environment/account")
    if not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-[0-9]", region):
        raise ValueError("invalid AWS canary region")
    if not result["RP_CANARY_BUCKET"].startswith(f"jarvis-{env}-") or not re.fullmatch(
        r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", result["RP_CANARY_BUCKET"]
    ):
        raise ValueError("invalid dedicated canary bucket")
    if not result["RP_CANARY_SECRET_ARN"].startswith(
        f"arn:aws:secretsmanager:{region}:{account}:secret:jarvis-{env}/canary-"
    ):
        raise ValueError("invalid dedicated canary secret")
    return result


def identifier(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("invalid synthetic identifier")
    return value


def worker(probe: str, *, session=None) -> bool:
    import boto3

    c = configuration()
    probe = identifier(probe)
    session = session or boto3.Session(region_name=c["RP_REGION"])
    s3, secrets = session.client("s3"), session.client("secretsmanager")
    key = f"canaries/{probe}.json"
    body = json.dumps({"probe": probe, "environment": c["RP_ENV"], "synthetic": SENTINEL}).encode()
    checks = {"object_io": False, "secret_access": False}
    try:
        written = s3.put_object(Bucket=c["RP_CANARY_BUCKET"], Key=key, Body=body, IfNoneMatch="*")
        version = written["VersionId"]
        if not version or version == "null":
            raise ValueError("canary bucket must be versioned")
        result = s3.get_object(Bucket=c["RP_CANARY_BUCKET"], Key=key, VersionId=version)
        checks["object_io"] = (
            result["Body"].read(4097) == body and result.get("ServerSideEncryption") == "aws:kms"
        )
        checks["secret_access"] = (
            secrets.get_secret_value(SecretId=c["RP_CANARY_SECRET_ARN"])["SecretString"] == SENTINEL
        )
        print(
            json.dumps({"msg": "platform.canary_receipt", "probe_id": probe, "checks": checks}),
            flush=True,
        )
    except Exception:
        # No provider errors, secret values or object rows in telemetry.
        pass
    return all(checks.values())


def run(*, session=None, timeout: float = 300, sleep=time.sleep, clock=time.monotonic) -> dict:
    import boto3
    from botocore.config import Config

    c = configuration()
    if not 60 <= timeout <= 600:
        raise ValueError("synthetic observation deadline must be bounded")
    definition = exact_definition(c["RP_CANARY_DEFINITION"], region=c["RP_REGION"])
    if not definition.startswith(
        f"arn:aws:batch:{c['RP_REGION']}:{c['RP_AWS_ACCOUNT_ID']}:job-definition/jarvis-{c['RP_ENV']}-canary:"
    ):
        raise ValueError("canary cannot dispatch a business definition")
    if c["RP_BATCH_JOB_QUEUE"] != f"jarvis-{c['RP_ENV']}-queue":
        raise ValueError("canary queue crosses the selected environment")
    if (
        not re.fullmatch(r"i-[0-9a-f]{8,17}", c["RP_CANARY_NOTEBOOK_INSTANCE"])
        or c["RP_CANARY_NOTEBOOK_DOCUMENT"] != f"jarvis-{c['RP_ENV']}-notebook-status"
    ):
        raise ValueError("canary requires the fixed notebook status document")
    session = session or boto3.Session(region_name=c["RP_REGION"])
    sdk = Config(connect_timeout=3, read_timeout=10, retries={"total_max_attempts": 2})
    batch = session.client(
        "batch",
        config=Config(connect_timeout=3, read_timeout=10, retries={"total_max_attempts": 1}),
    )
    logs, ssm = (session.client(name, config=sdk) for name in ["logs", "ssm"])
    probe = str(uuid4())
    checks = dict.fromkeys(CHECKS, False)
    job_id = None
    deadline = clock() + timeout
    try:
        result = batch.submit_job(
            jobName="canary-" + probe,
            jobQueue=c["RP_BATCH_JOB_QUEUE"],
            jobDefinition=definition,
            parameters={},
            retryStrategy={"attempts": 1},
            timeout={"attemptDurationSeconds": 90},
            tags={
                "environment": c["RP_ENV"],
                "purpose": "synthetic_canary",
                "cost_project": "operations",
                "cost_owner": "platform",
                "resource_class": "small",
            },
            containerOverrides={
                "command": ["python", "-m", "jobs.aws_synthetic_canary", "--probe-id", probe]
            },
        )
        job_id = result["jobId"]
        while clock() < deadline:
            job = batch.describe_jobs(jobs=[job_id])["jobs"][0]
            if job.get("jobDefinition") != definition:
                raise ValueError("synthetic worker did not use its exact selected revision")
            if job["status"] in {"SUCCEEDED", "FAILED"}:
                checks["batch"] = job["status"] == "SUCCEEDED" and bool(job.get("startedAt"))
                break
            sleep(3)
        else:
            raise TimeoutError("synthetic worker deadline")
        stream = job.get("container", {}).get("logStreamName")
        while stream and clock() < deadline:
            events = logs.filter_log_events(
                logGroupName=f"/jarvis/{c['RP_ENV']}/canary",
                logStreamNames=[stream],
                filterPattern='{ $.msg = "platform.canary_receipt" && $.probe_id = "'
                + probe
                + '" }',
                limit=10,
            )["events"]
            if events:
                receipt = json.loads(events[-1]["message"])
                if receipt.get("probe_id") != probe:
                    raise ValueError("uncorrelated canary receipt")
                checks["remote_logs"] = True
                for key in ["object_io", "secret_access"]:
                    checks[key] = receipt.get("checks", {}).get(key) is True
                break
            sleep(3)
    except Exception:
        pass
    finally:
        if job_id:
            with suppress(Exception):
                current = batch.describe_jobs(jobs=[job_id])["jobs"][0]["status"]
                if current in {"SUBMITTED", "PENDING", "RUNNABLE"}:
                    batch.cancel_job(jobId=job_id, reason="Owned synthetic deadline cleanup")
                elif current in {"STARTING", "RUNNING"}:
                    batch.terminate_job(jobId=job_id, reason="Owned synthetic deadline cleanup")
    try:
        request = ssm.send_command(
            InstanceIds=[c["RP_CANARY_NOTEBOOK_INSTANCE"]],
            DocumentName=c["RP_CANARY_NOTEBOOK_DOCUMENT"],
            TimeoutSeconds=60,
        )["Command"]["CommandId"]
        notebook_deadline = clock() + 90
        while clock() < notebook_deadline:
            try:
                observed = ssm.get_command_invocation(
                    CommandId=request, InstanceId=c["RP_CANARY_NOTEBOOK_INSTANCE"]
                )
            except ssm.exceptions.InvocationDoesNotExist:
                sleep(2)
                continue
            if observed["Status"] in {"Success", "Failed", "TimedOut", "Cancelled"}:
                checks["notebook_tunnel"] = (
                    observed["Status"] == "Success"
                    and observed["StandardOutputContent"].strip() == "JARVIS_NOTEBOOK_READY"
                )
                break
            sleep(2)
    except Exception:
        pass
    for key, value in checks.items():
        emit("canary_result", int(value), canary=key)
    return {
        "probe_id": probe,
        "job_id": job_id,
        "checks": checks,
        "result": "pass" if all(checks.values()) else "failed",
    }
