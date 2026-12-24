"""Bounded AWS host/container observations, run by a reviewed host systemd unit.

Only fixed Compose service health, /proc/meminfo and filesystem aggregates are
read. No Docker socket is exposed to an application container. Metrics are sent
through the existing host identity and private CloudWatch Logs endpoint.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import selectors
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from jobs.common.metrics import embedded_metric, event


def bounded_output(command: list[str], **kwargs) -> str:
    """Read a fixed Docker query with a two-MiB/ten-second ceiling."""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        assert process.stdout is not None
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        data = bytearray()
        deadline = time.monotonic() + 10
        try:
            while selector.get_map():
                if time.monotonic() >= deadline:
                    raise TimeoutError("bounded Docker observation timed out")
                for key, _ in selector.select(timeout=0.2):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        data.extend(chunk)
                        if len(data) > 2 * 1024 * 1024:
                            raise ValueError("bounded Docker observation exceeds data limit")
            if process.wait(timeout=2) != 0:
                raise ValueError("bounded Docker observation failed")
        finally:
            selector.close()
            if process.poll() is None:
                process.kill()
                process.wait()
    return data.decode("utf-8", errors="replace")


def unwrap_canary(line: str, *, now: float) -> dict | None:
    """Recover an actual wrapped event; never invent a timestamp/value or carry log context."""
    try:
        try:
            outer = json.loads(line)
        except json.JSONDecodeError:
            if "task.stdout" not in line:
                return None
            start = line.find('{"schema_version":')
            if start < 0:
                return None
            payload, _ = json.JSONDecoder().raw_decode(line[start:])
        else:
            if not isinstance(outer, dict) or outer.get("logger") != "task.stdout":
                return None
            payload = json.loads(outer["event"])
        if (
            not isinstance(payload, dict)
            or payload.get("metric") != "canary_result"
            or isinstance(payload.get("value"), bool)
            or payload.get("value") not in (0, 1)
        ):
            return None
        stamp = datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or not 0 <= now - stamp.timestamp() <= 180:
            return None
        expected = event("canary_result", payload["value"], **payload["dimensions"])
        expected["timestamp"] = payload["timestamp"]
        # Equality rejects extra fields, labels, credentials and forged EMF metadata.
        if payload != embedded_metric(expected):
            return None
        return payload
    except (KeyError, TypeError, ValueError):
        return None


def observation_id(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def canary_observations(
    project: str, since: float, seen: dict, *, now: float, runner=bounded_output
):
    """Read only this control's bounded scheduler tail and forward validated metric records."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", project):
        raise ValueError("invalid observer project")
    identity = runner(
        [
            "docker",
            "ps",
            "--filter",
            "label=com.docker.compose.project=" + project,
            "--filter",
            "label=com.docker.compose.service=scheduler",
            "--format",
            "{{.ID}}",
        ]
    ).strip()
    if not re.fullmatch(r"[a-f0-9]{12,64}", identity):
        raise ValueError("missing or ambiguous scheduler")
    output = runner(["docker", "logs", "--since", str(int(since)), "--tail", "2000", identity])
    result = {}
    for line in output.splitlines():
        payload = unwrap_canary(line, now=now)
        if payload is not None:
            digest = observation_id(payload)
            if digest not in seen:
                result[digest] = payload
    return list(result.values())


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
    # Relayed task events precede the current host snapshot. CloudWatch rejects
    # an unordered batch; preserve event times and order only the delivery list.
    entries.sort(key=lambda entry: entry["timestamp"])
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
    seen: dict[str, float] = {}
    cursor = time.time() - 120
    while True:
        start = time.monotonic()
        observed_at = time.time()
        try:
            records = snapshot(args.role, args.project)
            forwarded = []
            relay_ok = True
            if args.role == "control":
                try:
                    forwarded = canary_observations(
                        args.project, max(cursor, observed_at - 120), seen, now=observed_at
                    )
                except Exception:
                    relay_ok = False
                    print("AWS_CANARY_METRIC_FORWARD_UNAVAILABLE", flush=True)
            publish(
                records + forwarded,
                f"/jarvis/{env}/platform",
                args.role + "/host",
                region,
            )
            seen = {key: stamp for key, stamp in seen.items() if observed_at - stamp < 600}
            seen.update((observation_id(payload), observed_at) for payload in forwarded)
            if len(seen) > 2048:
                raise ValueError("canary observation cache exceeds its bound")
            if relay_ok:
                cursor = observed_at - 2
            good = relay_ok
        except Exception:
            print("AWS_HOST_OBSERVATION_UNAVAILABLE", flush=True)
            good = False
        if args.once:
            return 0 if good else 1
        time.sleep(max(1, 60 - (time.monotonic() - start)))


if __name__ == "__main__":
    raise SystemExit(main())
