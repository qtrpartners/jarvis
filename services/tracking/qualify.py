"""Owned synthetic native MLflow access and recovery fixture; never emits secrets."""

from __future__ import annotations

import hashlib
import json
import os
import secrets as random_secrets
import sys
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

import requests
from google.cloud import secretmanager
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from mlflow.server.auth.client import AuthServiceClient
from runtime import secrets, settings


def main() -> None:
    config = settings(Path("/etc/jarvis-tracking/config.json"))
    uri = f"http://127.0.0.1:{config.get('http_port', 5000)}"
    values = secrets(config)
    user_ref = "projects/qtr-jarvis-stage/secrets/jarvis-stage-mlflow-joshua/versions/1"
    user = json.loads(
        secretmanager.SecretManagerServiceClient()
        .access_secret_version(request={"name": user_ref}, retry=None, timeout=10)
        .payload.data
    )
    os.environ.update(
        {
            "MLFLOW_TRACKING_URI": uri,
            "MLFLOW_TRACKING_USERNAME": "jarvis-stage-admin",
            "MLFLOW_TRACKING_PASSWORD": values["admin_password"],
            "MLFLOW_DISABLE_TELEMETRY": "true",
            "MLFLOW_DISABLE_AGENT_HINT": "true",
        }
    )
    admin = AuthServiceClient(tracking_uri=uri)
    client = MlflowClient(tracking_uri=uri)
    action = sys.argv[1]
    if action == "restore":
        expected = json.loads(sys.argv[2])
        os.environ.update(
            {
                "MLFLOW_TRACKING_USERNAME": user["username"],
                "MLFLOW_TRACKING_PASSWORD": user["password"],
            }
        )
        run = client.get_run(expected["run_id"])
        assert (
            run.info.experiment_id == expected["experiment_id"]
            and run.data.params == expected["params"]
            and run.data.metrics == expected["metrics"]
        )
        assert (
            run.data.tags["jarvis.source_sha"] == expected["source_sha"]
            and run.data.tags["jarvis.fixture_id"] == expected["fixture_id"]
        )
        assert run.info.status == "FINISHED"
        with tempfile.TemporaryDirectory() as folder:
            downloaded = client.download_artifacts(
                expected["run_id"], "qualification/payload.json", folder
            )
            assert (
                hashlib.sha256(Path(downloaded).read_bytes()).hexdigest()
                == expected["artifact_sha256"]
            )
        print(
            json.dumps(
                {
                    "observed_at": datetime.now(UTC).isoformat(),
                    "experiment_restored": True,
                    "run_metadata_restored": True,
                    "named_user_and_permission_restored": True,
                    "source_and_input_references_match": True,
                    "artifact_sha256": expected["artifact_sha256"],
                    "run_id": expected["run_id"],
                    "experiment_id": expected["experiment_id"],
                }
            )
        )
        return
    assert action == "create" and config["mode"] == "primary"
    endpoint = uri + "/api/2.0/mlflow/experiments/search"
    assert requests.post(endpoint, json={"max_results": 1}, timeout=10).status_code in (401, 403)
    assert requests.post(
        endpoint,
        json={"max_results": 1},
        auth=(user["username"], "invalid-synthetic-password"),
        timeout=10,
    ).status_code in (401, 403)
    try:
        admin.get_user(user["username"])
    except MlflowException as error:
        if error.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        admin.create_user(user["username"], user["password"])
    fixture = uuid.uuid4().hex
    experiment = client.create_experiment(
        "jpr021-stage-recovery-" + fixture,
        tags={"jarvis.environment": "stage", "jarvis.owner": "joshua-myers"},
    )
    admin.grant_user_permission(user["username"], "experiment", experiment, "MANAGE")
    reader = "jpr021-reader-" + fixture[:8]
    denied = "jpr021-denied-" + fixture[:8]
    reader_password = random_secrets.token_urlsafe(36)
    denied_password = random_secrets.token_urlsafe(36)
    admin.create_user(reader, reader_password)
    admin.create_user(denied, denied_password)
    admin.grant_user_permission(reader, "experiment", experiment, "READ")
    source_sha = sys.argv[2]
    os.environ.update(
        {"MLFLOW_TRACKING_USERNAME": user["username"], "MLFLOW_TRACKING_PASSWORD": user["password"]}
    )
    run = client.create_run(
        experiment,
        tags={
            "jarvis.environment": "stage",
            "jarvis.fixture_id": fixture,
            "jarvis.source_sha": source_sha,
            "jarvis.input.snapshot_id": "synthetic-" + fixture,
            "jarvis.run_manifest_uri": "qualification/run-manifest.json",
        },
    )
    params = {"fixture": "owned-recovery", "input_snapshot_id": "synthetic-" + fixture}
    metrics = {"synthetic_loss": 0.125}
    for key, value in params.items():
        client.log_param(run.info.run_id, key, value)
    for key, value in metrics.items():
        client.log_metric(run.info.run_id, key, value)
    payload = json.dumps(
        {
            "fixture_id": fixture,
            "input_snapshot_id": params["input_snapshot_id"],
            "source_sha": source_sha,
            "synthetic_result": 42,
        },
        sort_keys=True,
    ).encode()
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "payload.json"
        p.write_bytes(payload)
        client.log_artifact(run.info.run_id, str(p), "qualification")
        p = Path(folder) / "run-manifest.json"
        p.write_text(
            json.dumps(
                {
                    "fixture_kind": "synthetic_tracking_service_recovery",
                    "source_sha": source_sha,
                    "fixture_id": fixture,
                    "input_snapshot_id": params["input_snapshot_id"],
                    "result_sha256": hashlib.sha256(payload).hexdigest(),
                },
                sort_keys=True,
            )
        )
        client.log_artifact(run.info.run_id, str(p), "qualification")
        downloaded = client.download_artifacts(
            run.info.run_id, "qualification/payload.json", folder
        )
        assert Path(downloaded).read_bytes() == payload
    client.set_terminated(run.info.run_id)
    query = uri + "/api/2.0/mlflow/runs/get"
    assert (
        requests.get(
            query, params={"run_id": run.info.run_id}, auth=(reader, reader_password), timeout=10
        ).status_code
        == 200
    )
    assert requests.post(
        uri + "/api/2.0/mlflow/runs/create",
        json={"experiment_id": experiment},
        auth=(reader, reader_password),
        timeout=10,
    ).status_code in (401, 403)
    assert requests.get(
        query, params={"run_id": run.info.run_id}, auth=(denied, denied_password), timeout=10
    ).status_code in (401, 403)
    # Test revocation across the real multi-worker server; restore the admin context.
    os.environ.update(
        {
            "MLFLOW_TRACKING_USERNAME": "jarvis-stage-admin",
            "MLFLOW_TRACKING_PASSWORD": values["admin_password"],
        }
    )
    admin.delete_user(reader)
    admin.delete_user(denied)
    for _ in range(5):
        assert requests.get(
            query, params={"run_id": run.info.run_id}, auth=(reader, reader_password), timeout=10
        ).status_code in (401, 403)
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "fixture_kind": "synthetic_tracking_service_recovery",
        "fixture_id": fixture,
        "source_sha": source_sha,
        "experiment_id": experiment,
        "run_id": run.info.run_id,
        "params": params,
        "metrics": metrics,
        "artifact_sha256": hashlib.sha256(payload).hexdigest(),
        "artifact_uri": run.info.artifact_uri,
        "anonymous_denied": True,
        "invalid_password_denied": True,
        "read_only_user_cannot_write": True,
        "ungranted_user_denied": True,
        "revocation_passed": True,
        "named_owner_roundtrip_passed": True,
    }
    assert report["artifact_uri"].startswith("mlflow-artifacts:/")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            json.dumps(
                {
                    "qualification": "failed",
                    "error_type": type(error).__name__,
                    "error_code": getattr(error, "error_code", None),
                }
            ),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
