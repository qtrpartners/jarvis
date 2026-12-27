"""Stdlib-only container counters and an isolated allocation qualification meter."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any


def cgroup_sample(root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any]:
    """Container-wide kernel counters; never infer hidden cgroup values."""
    try:
        if (root / "cpu.stat").is_file():
            counters = dict(line.split() for line in (root / "cpu.stat").read_text().splitlines())
            quota, period = (root / "cpu.max").read_text().split()
            memory = (root / "memory.max").read_text().strip()
            peak_file = root / "memory.peak"
            return {
                "source": "cgroup_v2",
                "cpu_seconds": int(counters["usage_usec"]) / 1e6,
                "cpu_quota": None if quota == "max" else int(quota) / int(period),
                "memory_limit_bytes": None if memory == "max" else int(memory),
                "peak_memory_bytes": int(peak_file.read_text()) if peak_file.is_file() else None,
            }
        v1_quota = int((root / "cpu/cpu.cfs_quota_us").read_text())
        v1_period = int((root / "cpu/cpu.cfs_period_us").read_text())
        memory_limit = int((root / "memory/memory.limit_in_bytes").read_text())
        return {
            "source": "cgroup_v1",
            "cpu_seconds": int((root / "cpuacct/cpuacct.usage").read_text()) / 1e9,
            "cpu_quota": None if v1_quota < 0 else v1_quota / v1_period,
            "memory_limit_bytes": None if memory_limit >= 1 << 60 else memory_limit,
            "peak_memory_bytes": int((root / "memory/memory.max_usage_in_bytes").read_text()),
        }
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        return {
            "source": "unavailable",
            "cpu_seconds": None,
            "cpu_quota": None,
            "memory_limit_bytes": None,
            "peak_memory_bytes": None,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=1)
    parser.add_argument("--busy", action="store_true")
    args = parser.parse_args()
    if not 0 < args.seconds <= 300:
        parser.error("meter duration must be between 0 and 300 seconds")
    before = cgroup_sample()
    start = time.monotonic()
    while time.monotonic() - start < args.seconds:
        if args.busy:
            sum(i * i for i in range(10000))
        else:
            time.sleep(min(0.1, args.seconds))
    elapsed = time.monotonic() - start
    after = cgroup_sample()
    cpu = (
        after["cpu_seconds"] - before["cpu_seconds"]
        if before["cpu_seconds"] is not None
        and after["cpu_seconds"] is not None
        and before["source"] == after["source"]
        else None
    )
    print(
        json.dumps(
            {"schema_version": 1, "elapsed_seconds": elapsed, **after, "cpu_seconds": cpu},
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
