"""Same synthetic derived workload under each class; no vendor or market inputs.

Run inside a network-disabled, class-sized Linux container. Results are smoke
benchmarks, not representative cloud capacity, cost or performance acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobs.common.derived import historical_risk, marked_pnl
from jobs.common.resources import CATALOG_DIGEST, resource_class


def run(name: str) -> dict:
    shape = resource_class(name)
    cpu_limit = Path("/sys/fs/cgroup/cpu.max").read_text().split()
    memory_limit = int(Path("/sys/fs/cgroup/memory.max").read_text())
    assert int(cpu_limit[0]) / int(cpu_limit[1]) == shape["cpu"]
    assert memory_limit == shape["memory_gib"] * 1024**3
    started, cpu_started = time.perf_counter(), time.process_time()
    day = date(2026, 12, 20)
    cutoff = datetime(2026, 12, 20, 23, tzinfo=UTC)
    positions = [
        {
            "symbol": f"S{i:04}",
            "dt": day - timedelta(days=1),
            "quantity": float(i % 20 - 10),
            "prev_mark": 100.0,
            "multiplier": 1.0,
        }
        for i in range(2000)
    ]
    bars = [
        {"symbol": row["symbol"], "ts": cutoff - timedelta(hours=offset), "close": 101.0}
        for row in positions
        for offset in range(24)
    ]
    pnl, total = marked_pnl(positions, bars, day, cutoff, 3600)
    history = [
        {
            "symbol": f"S{symbol:04}",
            "dt": day - timedelta(days=offset),
            "pnl": float((offset * 17 + symbol) % 101 - 50),
        }
        for offset in range(500)
        for symbol in range(120)
    ]
    risk, observations = historical_risk(history, ("0.95", "0.99"), 60)
    payload = {"pnl_total": total, "pnl_rows": len(pnl), "risk": risk}
    return {
        "schema_version": 1,
        "resource_class": name,
        "catalog_digest": CATALOG_DIGEST,
        "workload": {
            "positions": 2000,
            "marks": 48000,
            "history_rows": 60000,
            "observations": observations,
        },
        "wall_seconds": round(time.perf_counter() - started, 6),
        "cpu_seconds": round(time.process_time() - cpu_started, 6),
        "process_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "cpu_limit": shape["cpu"],
        "memory_limit_bytes": memory_limit,
        "result_digest": hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
        "python": platform.python_version(),
        "architecture": platform.machine(),
        "image": os.environ.get("JARVIS_BENCHMARK_IMAGE", "unspecified"),
        "sources": {
            name: hashlib.sha256(Path(name).read_bytes()).hexdigest()
            for name in (
                "jobs/common/derived.py",
                "jobs/common/resources.py",
                "benchmark_resources.py",
            )
        },
        "completed_at": datetime.now(UTC).isoformat(),
        "qualification": "local constrained synthetic smoke; cloud acceptance pending",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource-class", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    Path(args.output).write_text(json.dumps(run(args.resource_class), indent=2) + "\n")


if __name__ == "__main__":
    main()
