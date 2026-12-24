"""Bounded AWS host/container observations, run by a reviewed host systemd unit.

Only fixed Compose service health, /proc/meminfo and filesystem aggregates are
read. No Docker socket is exposed to an application container. Metrics are sent
through the existing host identity and private CloudWatch Logs endpoint.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from jobs.common.metrics import embedded_metric, event

SERVICES = {
    "control": ["scheduler", "api-server", "dag-processor", "metrics"],
    "feed": ["feed"],
    "notebook": ["jupyter"],
}


def snapshot(role: str, project: str, *, runner=subprocess.check_output) -> list[dict]:
    if role not in SERVICES or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", project):
        raise ValueError("invalid host observer scope")
    observations = []
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, value = line.split(":", 1)
        if name in {"MemTotal", "MemAvailable"}:
            memory[name] = int(value.split()[0])
    if memory["MemTotal"] > 0 and 0 <= memory["MemAvailable"] <= memory["MemTotal"]:
        observations.append(
            event(
                "host_memory_used_percent",
                100 * (1 - memory["MemAvailable"] / memory["MemTotal"]),
                role=role,
            )
        )
    disk = os.statvfs("/")
    observations.append(
        event("host_disk_used_percent", 100 * (1 - disk.f_bavail / disk.f_blocks), role=role)
    )
    for service in SERVICES[role]:
        try:
            identity = runner(
                [
                    "docker",
                    "ps",
                    "--all",
                    "--filter",
                    "label=com.docker.compose.project=" + project,
                    "--filter",
                    "label=com.docker.compose.service=" + service,
                    "--format",
                    "{{.ID}}",
                ],
                text=True,
                timeout=10,
            ).strip()
            if not re.fullmatch(r"[a-f0-9]{12,64}", identity):
                raise ValueError("missing or ambiguous owned service")
            raw = runner(
                [
                    "docker",
                    "inspect",
                    "--format",
                    '{"running":{{.State.Running}},"health":"'
                    '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"}',
                    identity,
                ],
                text=True,
                timeout=10,
            )
            value = json.loads(raw)
            good = value["running"] is True and value["health"] in {"healthy", "none"}
        except Exception:
            good = False
        observations.append(event("container_up", int(good), role=role, service=service))
    role_up = all(row["value"] == 1 for row in observations if row["metric"] == "container_up")
    observations.append(event("host_role_up", int(role_up), role=role))
    return observations


def publish(records: list[dict], group: str, stream: str, region: str) -> None:
    command = ["aws", "logs", "--region", region]
    subprocess.run(
        [*command, "create-log-stream", "--log-group-name", group, "--log-stream-name", stream],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=20,
    )
    entries = [
        {"timestamp": record["_aws"]["Timestamp"], "message": json.dumps(record)}
        for record in map(embedded_metric, records)
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as file:
        json.dump(entries, file)
        file.flush()
        subprocess.run(
            [
                *command,
                "put-log-events",
                "--log-group-name",
                group,
                "--log-stream-name",
                stream,
                "--log-events",
                "file://" + file.name,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=SERVICES, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    env = os.environ["RP_ENV"]
    region = os.environ["RP_REGION"]
    if env not in {"dev", "stage", "prod"} or not re.fullmatch(
        r"[a-z]{2}(?:-[a-z]+)+-[0-9]", region
    ):
        raise ValueError("invalid observer environment/region")
    os.environ["RP_CLOUD"] = "aws"
    while True:
        start = time.monotonic()
        try:
            publish(
                snapshot(args.role, args.project),
                f"/jarvis/{env}/platform",
                args.role + "/host",
                region,
            )
            good = True
        except Exception:
            print("AWS_HOST_OBSERVATION_UNAVAILABLE", flush=True)
            good = False
        if args.once:
            return 0 if good else 1
        time.sleep(max(1, 60 - (time.monotonic() - start)))


if __name__ == "__main__":
    raise SystemExit(main())
