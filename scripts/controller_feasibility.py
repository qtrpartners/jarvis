"""Report native-controller import feasibility without claiming OS support."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import platform
import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from typer.testing import CliRunner

from ctl.main import app


def report() -> dict:
    help_result = CliRunner().invoke(app, ["--help"])
    packages = {}
    for package in (
        "typer",
        "pydantic",
        "pydantic-settings",
        "fsspec",
        "numpy",
        "pandas",
        "polars",
        "tenacity",
        "pyarrow",
        "httpx",
        "psycopg",
        "nbformat",
        "jupytext",
        "nbclient",
        "jsonschema",
        "apache-airflow",
        "apache-airflow-providers-google",
        "apache-airflow-providers-amazon",
        "apache-airflow-providers-microsoft-azure",
    ):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    ).stdout.strip()
    return {
        "schema_version": 1,
        "scope": "controller import/help feasibility only",
        "source_revision": revision,
        "lock_sha256": hashlib.sha256(
            (Path(__file__).resolve().parents[1] / "uv.lock").read_bytes()
        ).hexdigest(),
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "macos": platform.mac_ver()[0] or None,
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "cli_help_exit_code": help_result.exit_code,
        "airflow_importable": importlib.util.find_spec("airflow") is not None,
        "packages": packages,
        "qualified_os_matrix": [],
        "unqualified": [
            "native Windows local UID/GID and ACL behavior",
            "PowerShell and WSL2 paths",
            "Docker Desktop mounts and architecture selection",
            "Linux arm64/x86_64 lifecycle",
            "GUI/browser workflows",
            "installation/update/rollback/removal",
        ],
    }


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["cli_help_exit_code"] == 0 else 1)
