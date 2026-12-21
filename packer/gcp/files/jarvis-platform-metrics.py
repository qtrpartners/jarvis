#!/usr/bin/env python3
"""Observe configured Compose roles without exporting commands, env or container IDs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/jarvis")
from metrics import bounded, emit  # noqa: E402


def observe(root: Path = Path("/opt/research")) -> None:
    for role in ("control", "feed", "notebook"):
        runtime = root / role / "runtime.env"
        if not runtime.is_file():
            continue  # No deployment exists here; do not invent observations.
        os.environ.update(RP_ENV="unknown", RP_CLOUD="gcp")
        try:
            if runtime.stat().st_size > 1_000_000:
                raise ValueError("runtime configuration is too large")
            # Read only these non-secret identity fields; no shell evaluation.
            values = {}
            for line in runtime.read_text().splitlines():
                key, _, value = line.partition("=")
                if key in {"RP_ENV", "RP_CLOUD"}:
                    values[key] = value.strip().strip("\"'")
            if values.get("RP_ENV") not in {"dev", "stage", "prod"}:
                raise ValueError("host environment identity is missing")
            os.environ["RP_ENV"] = values["RP_ENV"]
            result = subprocess.run(
                ["/usr/local/sbin/jarvis-compose", "health", role],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if len(result.stdout) > 65536:
                raise ValueError("host health response exceeds bound")
            status = json.loads(result.stdout)
            if status.get("role") != role or not isinstance(status.get("healthy"), bool):
                raise ValueError("host health identity is invalid")
            emit("host_role_up", int(status["healthy"] and result.returncode == 0), role=role)
            for service in status["services"]:
                labels = {"role": role, "service": bounded("service", service["name"])}
                emit("container_running", int(service["state"] == "running"), **labels)
                available = service["health"] in {"healthy", "unhealthy", "starting"}
                emit("container_health_available", int(available), **labels)
                if available:
                    emit("container_up", int(service["healthy"] is True), **labels)
            emit("collector_up", 1, component="host")
        except Exception:
            emit("collector_up", 0, component="host")
            emit("host_role_up", 0, role=role)


if __name__ == "__main__":
    observe()
