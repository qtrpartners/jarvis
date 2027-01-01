"""Offline survey probes using synthetic data; no cloud or production access.

Run from the repository root with the existing Python 3.12 development runtime:
    python docs/evidence/research/efficiency-security-2027-01-01/probes.py
"""

from __future__ import annotations

import gc
import hashlib
import json
import platform
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from jobs.common.data_access import AccessConfig, DataClient, Query  # noqa: E402
from jobs.common.data_access.adapters import SQLiteAdapter  # noqa: E402
from jobs.common.data_access.client import compile_query  # noqa: E402
from jobs.common.data_access.contracts import ContractValidator  # noqa: E402
from jobs.common.data_access.models import DataContract  # noqa: E402


def source_config(path: Path) -> AccessConfig:
    return AccessConfig.model_validate(
        {
            "sources": {"local": {"plugin": "sqlite", "path": str(path)}},
            "datasets": {
                "records": {
                    "source": "local",
                    "kind": "operational",
                    "table": "records",
                    "revision": "v1",
                    "order_by": ["id"],
                    "columns": {"id": {"physical": "id", "dtype": "int64"}},
                }
            },
        }
    )


def main() -> None:
    result = {
        "baseline": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "scope": "offline synthetic probes; not production latency or speedup evidence",
    }
    with tempfile.TemporaryDirectory(prefix="jarvis-survey-") as directory:
        path = Path(directory) / "fixture.sqlite"
        with sqlite3.connect(path) as database:
            database.execute("CREATE TABLE records (id INTEGER PRIMARY KEY)")
            database.executemany("INSERT INTO records VALUES (?)", ((i,) for i in range(50000)))
            database.commit()
            config = source_config(path)
            query = Query(dataset="records", max_rows=10)
            sql, parameters, _, _ = compile_query(
                query, config.datasets["records"], SQLiteAdapter()
            )
            result["ordering"] = {
                "rows_in_fixture": 50000,
                "compiled_sql": sql,
                "compiled_plan": [
                    row[3] for row in database.execute("EXPLAIN QUERY PLAN " + sql, parameters)
                ],
                "nonnullable_control_plan": [
                    row[3]
                    for row in database.execute(
                        "EXPLAIN QUERY PLAN SELECT id FROM records ORDER BY id ASC LIMIT ?", (11,)
                    )
                ],
            }
        original = SQLiteAdapter.connect

        def slow_connect(self, source, env):
            time.sleep(0.15)
            return original(self, source, env)

        client = DataClient(config, env={"RP_ENV": "dev"})
        # Exclude first-use Arrow/import initialization from the deadline probe.
        client.read(Query(dataset="records", max_rows=1, filters=[{"column": "id", "value": 1}]))
        started = time.monotonic()
        with patch.object(SQLiteAdapter, "connect", slow_connect):
            table, metadata = client.read(
                Query(
                    dataset="records",
                    max_rows=1,
                    timeout_seconds=0.02,
                    filters=[{"column": "id", "value": 1}],
                )
            )
        result["deadline"] = {
            "requested_query_timeout_seconds": 0.02,
            "injected_connect_delay_seconds": 0.15,
            "total_elapsed_seconds": round(time.monotonic() - started, 6),
            "reported_scan_elapsed_seconds": metadata["elapsed_seconds"],
            "returned_rows": table.num_rows,
            "completed": metadata["completed"],
        }

    fixture = runpy.run_path(str(ROOT / "tests/test_data_access/test_contracts.py"))
    document = fixture["contract_document"]()
    document["max_rows"] = 100000
    contract = DataContract.model_validate(document)
    result["validator"] = []
    for count in (10000, 50000):
        gc.collect()
        tracemalloc.start()
        validator = ContractValidator(contract, Query(dataset="prices"), fixture["PUBLISHED"])
        row = fixture["rows_for"]()[0]
        started = time.monotonic()
        for index in range(count):
            validator.observe(row | {"id": index, "entity": str(index)})
        elapsed = time.monotonic() - started
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result["validator"].append(
            {
                "rows": count,
                "elapsed_seconds_with_tracemalloc": round(elapsed, 6),
                "retained_traced_bytes": current,
                "peak_traced_bytes": peak,
                "retained_unique_key_entries": sum(len(keys) for keys in validator.seen),
                "columns": len(contract.columns),
                "unique_keys": len(contract.unique_keys),
                "comparisons": len(contract.comparisons),
            }
        )
        del validator
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
