"""Compile the retained application against strictly local rehearsal fixtures.

This is a disposable-copy contract, not production configuration. The original
files are hashed and preserved by maintenance_copy_contract; they are never used
as an environment file. The final Compose JSON is checked before any application
container can be created. Neither this module nor a JSON flag opens production.
"""

from __future__ import annotations

import copy
import re

from scripts.maintenance_copy_contract import digest

APP_DIGEST = "sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d"
APP_IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base@" + APP_DIGEST
APP_CONFIG = "sha256:a9282aaf8bf4b268e732eba573e703f4ec5fadfe0b59b14f687e3b047aae5415"
PG_IMAGE = "sha256:ed7ec702e8139f8857382358c4cdd18602c4f57bfc30e03d7f53ddc1ca3fe4e5"
VERSIONS = {"apache-airflow": "3.3.2", "pyarrow": "26.0.1", "arrow_cpp": "26.0.1"}
COMMANDS = {
    "control": {
        "scheduler": ["scheduler"],
        "api-server": ["python", "/opt/airflow-api-bootstrap.py"],
        "dag-processor": ["airflow", "dag-processor"],
    },
    "feed": {"feed": ["feed"]},
    "notebook": {"jupyter": ["jupyter"]},
}
FIXTURE_ROOT = "/run/jarvis-copy-rehearsal"


def daemon_image_store_policy() -> dict:
    """Keep strict config-ID contracts independent of Docker29's fresh-install default."""
    return {"features": {"containerd-snapshotter": False}, "storage-driver": "overlay2"}


def require_config_id_store(info: dict) -> None:
    status = info.get("DriverStatus") if isinstance(info, dict) else None
    if (
        not isinstance(info, dict)
        or info.get("Driver") != "overlay2"
        or not isinstance(status, list)
        or not 1 <= len(status) <= 32
        or any(
            not isinstance(row, list)
            or len(row) != 2
            or any(not isinstance(v, str) for v in row)
            or row[0] == "driver-type"
            for row in status
        )
    ):
        raise ValueError("Verified classic overlay2 config-ID image store required")


def prefix_valid(prefix: str) -> None:
    if not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", prefix):
        raise ValueError("Exact new rehearsal prefix required")


def fixture_environment(prefix: str, password: str) -> dict[str, str]:
    prefix_valid(prefix)
    if not re.fullmatch(r"[0-9a-f]{64}", password):
        raise ValueError("Fresh task-only random credential required")
    return {
        "RP_ENV": "dev",
        "RP_CLOUD": "local",
        "RP_LOCAL_ROOT": "/rehearsal-output",
        "RP_STORAGE_URI": "",
        "RP_SCRATCH_URI": "",
        "RP_PROJECT_ID": "",
        "RP_REGION": "",
        "RP_BATCH_JOB_NAME": prefix,
        "RP_FEED_CREDENTIAL_SECRET_ID": "",
        "RP_VENDOR_CREDENTIAL_SECRET_ID": "",
        "RP_FEED_WS_URL": "ws://copy-feed-fixture:8765",
        "RP_FEED_SOURCE": "rehearsal",
        "RP_FEED_DATASET": "ticks",
        "RP_FEED_FLUSH_SECONDS": "1",
        "RP_FEED_FLUSH_ROWS": "2",
        "AIRFLOW_API_PASSWORDS_SECRET_ID": "",
        "AIRFLOW__DATABASE__SQL_ALCHEMY_CONN": f"postgresql+psycopg2://rehearsal:{password}@copy-db:5432/airflow",
        "AIRFLOW__SECRETS__BACKEND": "",
        "AIRFLOW__SECRETS__BACKEND_KWARGS": "{}",
        "AIRFLOW__LOGGING__REMOTE_LOGGING": "False",
        "AIRFLOW__LOGGING__REMOTE_BASE_LOG_FOLDER": "",
        "AIRFLOW__CORE__EXECUTOR": "LocalExecutor",
        "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
        "AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION": "True",
        "AIRFLOW__CORE__FERNET_KEY": "",
        "AIRFLOW__API_AUTH__JWT_SECRET": password,
        "AIRFLOW__CORE__PARALLELISM": "2",
        "AIRFLOW__CORE__MAX_ACTIVE_TASKS_PER_DAG": "2",
        "PYTHONPATH": "/opt/airflow:/app",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def compile_application(
    role: str, retained: dict, prefix: str, password: str, notebook_directory: str | None = None
) -> dict:
    prefix_valid(prefix)
    if role not in COMMANDS or not isinstance(retained.get("services"), dict):
        raise ValueError("Known role and retained Compose services required")
    expected = COMMANDS[role]
    if not set(expected).issubset(retained["services"]):
        raise ValueError("Retained application role is incomplete")
    environment = fixture_environment(prefix, password)
    services = {}
    for name, command in expected.items():
        old = retained["services"][name]
        if old.get("command") != command or any(
            k in old for k in ("build", "entrypoint", "privileged", "devices", "external_links")
        ):
            raise ValueError("Retained application command or execution contract differs")
        # A fresh, explicit runtime model prevents inherited secret/env_file,
        # mounts, ports, capabilities or cloud handles from crossing the boundary.
        value = {
            "image": APP_IMAGE,
            "command": command,
            "restart": "no",
            "pull_policy": "never",
            "environment": dict(environment),
            "networks": ["default"],
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "init": True,
            "logging": {"driver": "json-file", "options": {"max-size": "2m", "max-file": "2"}},
        }
        if name == "api-server":
            value["ports"] = ["127.0.0.1:8080:8080"]
            value["volumes"] = [
                {
                    "type": "bind",
                    "source": FIXTURE_ROOT + "/airflow_api_bootstrap.py",
                    "target": "/opt/airflow-api-bootstrap.py",
                    "read_only": True,
                }
            ]
        if role == "feed":
            value["volumes"] = [
                {"type": "bind", "source": FIXTURE_ROOT + "/output", "target": "/rehearsal-output"}
            ]
        if role == "notebook":
            wanted = "/mnt/jarvis-notebooks/." + prefix
            if notebook_directory != wanted:
                raise ValueError(
                    "Only the newly created directory on the verified data copy is mountable"
                )
            value["ports"] = ["127.0.0.1:8888:8888"]
            value["volumes"] = [
                {
                    "type": "bind",
                    "source": wanted,
                    "target": "/data/notebooks",
                    "bind": {"propagation": "rprivate"},
                }
            ]
        services[name] = value
    if role == "control":
        services["copy-db"] = {
            "image": PG_IMAGE,
            "restart": "no",
            "pull_policy": "never",
            "environment": {
                "POSTGRES_USER": "rehearsal",
                "POSTGRES_DB": "airflow",
                "POSTGRES_PASSWORD": password,
            },
            "networks": ["default"],
            "tmpfs": ["/var/lib/postgresql/data:rw,size=536870912,mode=0700"],
        }
    if role == "feed":
        services["copy-feed-fixture"] = {
            "image": APP_IMAGE,
            "restart": "no",
            "pull_policy": "never",
            "command": ["python", "/opt/rehearsal/feed_fixture.py"],
            "networks": ["default"],
            "volumes": [
                {
                    "type": "bind",
                    "source": FIXTURE_ROOT + "/feed_fixture.py",
                    "target": "/opt/rehearsal/feed_fixture.py",
                    "read_only": True,
                }
            ],
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "read_only": True,
        }
    result = {
        "name": prefix + "-" + role,
        "services": services,
        "networks": {"default": {"internal": True}},
    }
    validate_application(role, result, prefix, password)
    return result


def validate_application(role: str, value: dict, prefix: str, password: str) -> dict:
    """Require exact generated fixtures; no arbitrary original secrets or mounts."""
    prefix_valid(prefix)
    if role not in COMMANDS or set(value) != {"name", "services", "networks"}:
        raise ValueError("Unexpected application contract")
    if value["name"] != prefix + "-" + role or value["networks"] != {"default": {"internal": True}}:
        raise ValueError("Isolated internal rehearsal network required")
    expected = set(COMMANDS[role]) | (
        {"copy-db"} if role == "control" else {"copy-feed-fixture"} if role == "feed" else set()
    )
    if set(value["services"]) != expected:
        raise ValueError("Unexpected or missing application services")
    env = fixture_environment(prefix, password)
    for name, service in value["services"].items():
        keys = {"image", "restart", "pull_policy", "networks"}
        if name in COMMANDS[role]:
            keys |= {"command", "environment", "cap_drop", "security_opt", "init", "logging"}
            if name == "api-server" or role == "notebook":
                keys.add("ports")
            if role in {"feed", "notebook"} or name == "api-server":
                keys.add("volumes")
            if (
                service.get("cap_drop") != ["ALL"]
                or service.get("security_opt") != ["no-new-privileges:true"]
                or service.get("init") is not True
                or service.get("logging")
                != {"driver": "json-file", "options": {"max-size": "2m", "max-file": "2"}}
            ):
                raise ValueError("Exact application isolation and log bounds required")
        elif name == "copy-db":
            keys |= {"environment", "tmpfs"}
            if service.get("tmpfs") != ["/var/lib/postgresql/data:rw,size=536870912,mode=0700"]:
                raise ValueError("Only fresh bounded fixture database storage permitted")
        else:
            keys |= {"command", "volumes", "cap_drop", "security_opt", "read_only"}
            if (
                service.get("read_only") is not True
                or service.get("cap_drop") != ["ALL"]
                or service.get("security_opt") != ["no-new-privileges:true"]
            ):
                raise ValueError("Exact WebSocket fixture isolation required")
        if set(service) != keys:
            raise ValueError("Unexpected or missing container settings")
        if (
            service.get("restart") != "no"
            or service.get("pull_policy") != "never"
            or service.get("networks") != ["default"]
        ):
            raise ValueError("No restart, implicit pull or external network is permitted")
        if any(
            k in service
            for k in (
                "env_file",
                "secrets",
                "configs",
                "build",
                "privileged",
                "devices",
                "network_mode",
                "pid",
                "ipc",
                "extra_hosts",
            )
        ):
            raise ValueError("Unreviewed runtime escape or credential source")
        if name in COMMANDS[role]:
            if (
                service.get("image") != APP_IMAGE
                or service.get("command") != COMMANDS[role][name]
                or service.get("environment") != env
            ):
                raise ValueError(
                    "Fixed image, actual entrypoint and only fixture environment required"
                )
        elif name == "copy-db":
            if service.get("image") != PG_IMAGE or service.get("environment") != {
                "POSTGRES_USER": "rehearsal",
                "POSTGRES_DB": "airflow",
                "POSTGRES_PASSWORD": password,
            }:
                raise ValueError("Database must be the immutable private fixture")
        elif service.get("image") != APP_IMAGE or service.get("command") != [
            "python",
            "/opt/rehearsal/feed_fixture.py",
        ]:
            raise ValueError("Exact WebSocket fixture required")
        for port in service.get("ports", []):
            if port not in {"127.0.0.1:8080:8080", "127.0.0.1:8888:8888"}:
                raise ValueError("Only guest-loopback application ports permitted")
        expected_ports = (
            ["127.0.0.1:8080:8080"]
            if name == "api-server"
            else ["127.0.0.1:8888:8888"]
            if role == "notebook"
            else None
        )
        if service.get("ports") != expected_ports:
            raise ValueError("Exact role loopback exposure required")
        expected_mounts = None
        if name == "copy-feed-fixture":
            expected_mounts = [
                {
                    "type": "bind",
                    "source": FIXTURE_ROOT + "/feed_fixture.py",
                    "target": "/opt/rehearsal/feed_fixture.py",
                    "read_only": True,
                }
            ]
        elif name == "api-server":
            expected_mounts = [
                {
                    "type": "bind",
                    "source": FIXTURE_ROOT + "/airflow_api_bootstrap.py",
                    "target": "/opt/airflow-api-bootstrap.py",
                    "read_only": True,
                }
            ]
        elif role == "feed":
            expected_mounts = [
                {"type": "bind", "source": FIXTURE_ROOT + "/output", "target": "/rehearsal-output"}
            ]
        elif role == "notebook":
            expected_mounts = [
                {
                    "type": "bind",
                    "source": "/mnt/jarvis-notebooks/." + prefix,
                    "target": "/data/notebooks",
                    "bind": {"propagation": "rprivate"},
                }
            ]
        if service.get("volumes") != expected_mounts:
            raise ValueError("Exact newly owned role mount required")
        for mount in service.get("volumes", []):
            allowed = {
                (FIXTURE_ROOT + "/output", "/rehearsal-output"),
                (FIXTURE_ROOT + "/airflow_api_bootstrap.py", "/opt/airflow-api-bootstrap.py"),
                (FIXTURE_ROOT + "/feed_fixture.py", "/opt/rehearsal/feed_fixture.py"),
                ("/mnt/jarvis-notebooks/." + prefix, "/data/notebooks"),
            }
            if (
                mount.get("type") != "bind"
                or (mount.get("source"), mount.get("target")) not in allowed
            ):
                raise ValueError(
                    "Only new fixture directories and the verified notebook copy are permitted"
                )
    safe = copy.deepcopy(value)
    for service in safe["services"].values():
        service.pop("environment", None)
    return {
        "role": role,
        "services": sorted(expected),
        "runtime_structure_sha256": digest(safe),
        "fixture_environment_only": True,
        "network_internal": True,
        "original_configuration_used": False,
        "original_database_migration": False,
    }
