"""Pinned stage tracking bootstrap. Secret values remain in memory and tmpfs."""

from __future__ import annotations

import base64
import configparser
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


def settings(path: Path) -> dict:
    value = json.loads(path.read_text())
    if value["environment"] != "stage" or value["mode"] not in {"primary", "restore"}:
        raise ValueError("tracking environment or recovery mode differs")
    if not re.fullmatch(
        r"projects/qtr-jarvis-stage/secrets/jarvis-stage-tracking-runtime/versions/[0-9]+",
        value["runtime_secret_version"],
    ):
        raise ValueError("a numeric stage tracking secret version is required")
    if value["mode"] == "primary":
        expected = (
            "qtr-jarvis-stage:us-central1:research-stage-tracking-db",
            "qtr-jarvis-stage-mlflow-artifacts",
            5432,
        )
        if (value["connection_name"], value["artifact_bucket"], value["database_port"]) != expected:
            raise ValueError("primary tracking storage identity differs")
    elif not (
        re.fullmatch(
            r"qtr-jarvis-stage:us-central1:jpr021-restore-[a-f0-9]{8}", value["connection_name"]
        )
        and re.fullmatch(r"qtr-jarvis-stage-mlflow-restore-[a-f0-9]{8}", value["artifact_bucket"])
        and value["database_port"] == 55432
    ):
        raise ValueError("restore requires distinct approved database and artifact identities")
    if value["backup_bucket"] != "qtr-jarvis-stage-mlflow-backups":
        raise ValueError("tracking backup boundary differs")
    if value.get("http_port", 5000) != (5000 if value["mode"] == "primary" else 15500):
        raise ValueError("primary and recovery HTTP listeners must remain distinct")
    return value


def secrets(config: dict) -> dict:
    from google.cloud import secretmanager

    response = secretmanager.SecretManagerServiceClient().access_secret_version(
        request={"name": config["runtime_secret_version"]}, retry=None, timeout=10
    )
    values = json.loads(response.payload.data)
    if set(values) != {
        "database_password",
        "admin_password",
        "csrf_secret",
        "lineage_token",
    } or not all(re.fullmatch(r"[!-~]{32,128}", value) for value in values.values()):
        raise ValueError("tracking secret bundle is invalid")
    return values


def database_uri(config: dict, values: dict, database: str) -> str:
    if database not in {"mlflow", "mlflow_auth", "lineage"}:
        raise ValueError("unknown tracking database")
    password = quote(values["database_password"], safe="")
    return (
        f"postgresql+psycopg2://jarvis_tracking:{password}"
        f"@127.0.0.1:{config['database_port']}/{database}"
    )


def configure(config: dict, values: dict, directory: Path) -> dict[str, str]:
    from sqlalchemy import create_engine, inspect, text

    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    auth_uri = database_uri(config, values, "mlflow_auth")
    engine = create_engine(auth_uri, connect_args={"connect_timeout": 10})
    try:
        initialized = inspect(engine).has_table("users")
        if initialized:
            with engine.connect() as connection:
                initialized = (
                    connection.execute(
                        text("SELECT 1 FROM users WHERE username=:name AND is_admin=true"),
                        {"name": "jarvis-stage-admin"},
                    ).first()
                    is not None
                )
    finally:
        engine.dispose()
    ini = configparser.ConfigParser(interpolation=None)
    ini["mlflow"] = {
        "default_permission": "NO_PERMISSIONS",
        "database_uri": auth_uri,
        "admin_username": "jarvis-stage-admin",
        "grant_default_workspace_access": "false",
        "auth_cache_ttl_seconds": "0",
    }
    if not initialized:
        ini["mlflow"]["admin_password"] = values["admin_password"]
    # MLflow reads this file with ConfigParser interpolation enabled.
    for key in ini["mlflow"]:
        ini["mlflow"][key] = ini["mlflow"][key].replace("%", "%%")
    auth_path = directory / "auth.ini"
    with auth_path.open("w") as output:
        ini.write(output)
    auth_path.chmod(0o600)
    return {
        "MLFLOW_AUTH_CONFIG_PATH": str(auth_path),
        "MLFLOW_FLASK_SERVER_SECRET_KEY": values["csrf_secret"],
        "MLFLOW_BACKEND_STORE_URI": database_uri(config, values, "mlflow"),
        "MLFLOW_DISABLE_TELEMETRY": "true",
        "MLFLOW_DISABLE_AGENT_HINT": "true",
        "MLFLOW_SERVER_ENABLE_JOB_EXECUTION": "false",
        "MLFLOW_BASIC_AUTH_FAIL_CLOSED": "true",
    }


def serve(config: dict) -> None:
    values = secrets(config)
    env = os.environ | configure(config, values, Path("/run/jarvis-tracking"))
    os.environ.update(env)
    # Invoke the pinned CLI's migration callback in-process: no secret URI in argv.
    from mlflow.db import upgrade

    upgrade.callback(env["MLFLOW_BACKEND_STORE_URI"])
    os.execvpe(
        "mlflow",
        [
            "mlflow",
            "server",
            "--app-name",
            "basic-auth",
            "--host",
            "127.0.0.1",
            "--port",
            str(config.get("http_port", 5000)),
            "--workers",
            "2",
            "--serve-artifacts",
            "--artifacts-destination",
            "gs://" + config["artifact_bucket"] + "/artifacts",
            "--allowed-hosts",
            "127.0.0.1,127.0.0.1:*,localhost,localhost:*",
            "--cors-allowed-origins",
            "http://127.0.0.1:*,http://localhost:*",
            "--x-frame-options",
            "DENY",
        ],
        env,
    )


def health(config: dict) -> None:
    port = config.get("http_port", 5000)
    with urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("tracking liveness failed")


def check(config: dict) -> None:
    health(config)
    endpoint = f"http://127.0.0.1:{config.get('http_port', 5000)}/api/2.0/mlflow/experiments/search"
    body = b'{"max_results":1}'
    try:
        with urlopen(
            Request(endpoint, data=body, headers={"Content-Type": "application/json"}), timeout=5
        ):
            raise ValueError("anonymous tracking access was accepted")
    except HTTPError as error:
        if error.code not in {401, 403}:
            raise
    values = secrets(config)
    authorization = base64.b64encode(
        ("jarvis-stage-admin:" + values["admin_password"]).encode()
    ).decode()
    request = Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Basic " + authorization},
    )
    with urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("authenticated tracking metadata query failed")
    print(
        json.dumps(
            {"service": "tracking", "anonymous_denied": True, "authenticated_metadata_ready": True}
        )
    )


def main() -> None:
    os.umask(0o077)
    config = settings(
        Path(os.environ.get("RP_TRACKING_CONFIG", "/etc/jarvis-tracking/config.json"))
    )
    if sys.argv[1] == "serve":
        serve(config)
    elif sys.argv[1] == "health":
        health(config)
    elif sys.argv[1] == "check":
        check(config)
    else:
        raise ValueError("unknown tracking action")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Upstream exceptions may include driver connection parameters.
        print(
            json.dumps(
                {"service": "tracking", "status": "failed", "error_type": type(error).__name__}
            ),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
