"""Host-local idle measurements survive an operator tunnel interruption."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path


def inspect() -> dict:
    return json.loads(
        subprocess.check_output(
            ["docker", "inspect", "jarvis-notebook-marimo-1"], text=True, timeout=15
        )
    )[0]


def collect(destination: Path, expected_image: str, expected_configuration: str) -> None:
    os.umask(0o077)
    destination.mkdir(mode=0o700)
    initial = inspect()
    runtime = dict(item.split("=", 1) for item in initial["Config"]["Env"])
    if (
        not initial["Config"]["Image"].endswith("@" + expected_image)
        or runtime.get("RP_CONFIG_FINGERPRINT") != expected_configuration
        or initial["HostConfig"]["NanoCpus"] != 2_000_000_000
        or initial["HostConfig"]["Memory"] != 4096 * 1024 * 1024
    ):
        raise ValueError("idle collector release or resource identity differs")
    status = {"started_at": datetime.now(UTC).isoformat(), "complete": False}
    (destination / "status.json").write_text(json.dumps(status) + "\n")
    with (destination / "samples.jsonl").open("x") as stream:
        started = time.monotonic()
        for index in range(31):
            time.sleep(max(0, started + index * 60 - time.monotonic()))
            current = inspect()
            if current["Id"] != initial["Id"] or not current["State"]["Running"]:
                raise ValueError("container changed during the idle window")
            pid = current["State"]["Pid"]
            relative = Path(f"/proc/{pid}/cgroup").read_text().strip().split("::", 1)[1]
            cgroup = Path("/sys/fs/cgroup") / relative.lstrip("/")
            rss = 0
            for process in (cgroup / "cgroup.procs").read_text().split():
                try:
                    for line in Path(f"/proc/{process}/status").read_text().splitlines():
                        if line.startswith("VmRSS:"):
                            rss += int(line.split()[1])
                except FileNotFoundError:
                    continue
            timestamp = time.monotonic()
            if index == 0:
                started = timestamp
            stream.write(
                json.dumps(
                    {
                        "elapsed_seconds": timestamp - started,
                        "rss_mib": rss / 1024,
                        "observed_at": datetime.now(UTC).isoformat(),
                    }
                )
                + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())
    status.update({"complete": True, "completed_at": datetime.now(UTC).isoformat()})
    (destination / "status.json").write_text(json.dumps(status) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("image_digest")
    parser.add_argument("configuration")
    args = parser.parse_args()
    collect(args.destination, args.image_digest, args.configuration)


if __name__ == "__main__":
    main()
