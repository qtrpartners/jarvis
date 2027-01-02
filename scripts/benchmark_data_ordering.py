"""Bounded synthetic ES-01 plan/latency evidence; never targets a deployed source.

PostgreSQL uses the existing disposable loopback jarvis_test fixture and only a
session-local temporary table. SQLite lives in a temporary directory. Readers
gain no DDL; index construction here belongs to the synthetic fixture owner.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sqlite3
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from jobs.common.data_access import Query
from jobs.common.data_access.adapters import CAPABILITIES, PostgreSQLAdapter, SQLiteAdapter
from jobs.common.data_access.client import compile_query
from jobs.common.data_access.models import Dataset


def measure(engine: str, rows: int, repeats: int) -> dict:
    if not 1000 <= rows <= 100000 or not 5 <= repeats <= 30:
        raise ValueError("bounded fixture requires 1,000–100,000 rows and 5–30 repeats")
    postgres = engine == "postgresql"
    with tempfile.TemporaryDirectory(prefix="jarvis-es01-") as temporary:
        if postgres:
            import psycopg

            port = int(os.environ["JARVIS_TEST_POSTGRES_PORT"])
            database = psycopg.connect(
                host="127.0.0.1",
                port=port,
                dbname="jarvis_test",
                user="postgres",
                password="jarvis-test-only",
                connect_timeout=5,
                options="-c statement_timeout=10000 -c lock_timeout=1000",
            )
            adapter = PostgreSQLAdapter()
        elif engine == "sqlite":
            database = sqlite3.connect(Path(temporary) / "synthetic.sqlite")
            adapter = SQLiteAdapter()
        else:
            raise ValueError("only SQLite and disposable PostgreSQL are supported")
        try:
            return run(database, adapter, postgres, rows, repeats)
        finally:
            database.close()  # PostgreSQL's temporary fixture disappears here.


def run(database, adapter, postgres: bool, rows: int, repeats: int) -> dict:
    def execute(sql, parameters=()):
        return database.execute(sql.replace("?", "%s") if postgres else sql, parameters)

    execute(
        "CREATE TEMP TABLE es01_perf (id BIGINT NOT NULL, score DOUBLE PRECISION)"
        if postgres
        else "CREATE TABLE es01_perf (id BIGINT NOT NULL, score DOUBLE PRECISION)"
    )
    started = time.perf_counter()
    cursor = database.cursor()
    try:
        parameters = "%s,%s" if postgres else "?,?"
        cursor.executemany(
            f"INSERT INTO es01_perf VALUES ({parameters})",
            ((i, None if i % 17 == 0 else float(i // 3)) for i in range(rows)),
        )
    finally:
        cursor.close()
    database.commit()
    load_ms = (time.perf_counter() - started) * 1000
    dataset = Dataset.model_validate(
        {
            "source": "fixture",
            "table": "es01_perf",
            "revision": "synthetic_v1",
            "order_by": ["id"],
            "columns": {
                "id": {"physical": "id", "dtype": "int64"},
                "score": {"physical": "score", "dtype": "float64", "nullable": True},
            },
        }
    )
    legacy = type("ConservativeAdapter", (type(adapter),), {"capabilities": CAPABILITIES})()
    cases = []
    for keys in [("id",), ("score", "id")]:
        for descending in [False, True]:
            direction = "DESC" if descending else "ASC"
            suffix = " NULLS LAST" if postgres else ""
            terms = ",".join(f"{key} {direction}{suffix}" for key in keys)
            before_pages = execute("PRAGMA page_count").fetchone()[0] if not postgres else 0
            started = time.perf_counter()
            execute(f"CREATE INDEX es01_perf_index ON es01_perf ({terms})")
            database.commit()
            build_ms = (time.perf_counter() - started) * 1000
            if postgres:
                index_bytes = execute("SELECT pg_relation_size('es01_perf_index')").fetchone()[0]
            else:
                index_bytes = (execute("PRAGMA page_count").fetchone()[0] - before_pages) * execute(
                    "PRAGMA page_size"
                ).fetchone()[0]
            execute("ANALYZE es01_perf")
            query = Query(dataset="fixture", order_by=keys, descending=descending, max_rows=1000)
            variants = {}
            outputs = {}
            for name, plugin in [("conservative", legacy), ("native", adapter)]:
                sql, parameters, _, _ = compile_query(query, dataset, plugin)
                started = time.perf_counter()
                outputs[name] = execute(sql, parameters).fetchall()
                first_ms = (time.perf_counter() - started) * 1000
                explain = (
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
                    if postgres
                    else "EXPLAIN QUERY PLAN "
                )
                plan = execute(explain + sql, parameters).fetchall()
                variants[name] = {
                    "sql": sql,
                    "parameters": parameters,
                    "plan": plan,
                    "first_observation_ms": first_ms,
                    "warm_ms": [],
                }
            if outputs["conservative"] != outputs["native"]:
                raise AssertionError("ordering changed; candidate rejected")
            for iteration in range(repeats):
                names = ["conservative", "native"]
                if iteration % 2:
                    names.reverse()
                for name in names:
                    value = variants[name]
                    started = time.perf_counter()
                    result = execute(value["sql"], value["parameters"]).fetchall()
                    value["warm_ms"].append((time.perf_counter() - started) * 1000)
                    if result != outputs[name]:
                        raise AssertionError("synthetic fixture changed")
            for value in variants.values():
                samples = value.pop("warm_ms")
                value["warm_p50_ms"] = statistics.median(samples)
                value["warm_p95_ms"] = sorted(samples)[math.ceil(0.95 * len(samples)) - 1]
                if not postgres:
                    steps = [0]

                    def tick(steps=steps):
                        steps[0] += 100
                        return 0

                    database.set_progress_handler(tick, 100)
                    try:
                        execute(value["sql"], value["parameters"]).fetchall()
                    finally:
                        database.set_progress_handler(None, 0)
                    value["vm_steps_rounded_down_100"] = steps[0]
            encoded = json.dumps(outputs["native"], separators=(",", ":")).encode()
            cases.append(
                {
                    "keys": keys,
                    "descending": descending,
                    "index_build_ms": build_ms,
                    "index_bytes": index_bytes,
                    "index_bytes_basis": (
                        "pg_relation_size" if postgres else "page_count_growth_without_free_pages"
                    ),
                    "returned_rows": len(outputs["native"]),
                    "returned_json_bytes": len(encoded),
                    "rows_equal": True,
                    "result_sha256": hashlib.sha256(encoded).hexdigest(),
                    "variants": variants,
                }
            )
            execute("DROP INDEX es01_perf_index")
            database.commit()
            if not postgres:
                # Reclaim the prior index before measuring allocation growth;
                # otherwise freelist reuse can falsely report a zero-byte index.
                execute("VACUUM")
    version = execute("SHOW server_version").fetchone()[0] if postgres else sqlite3.sqlite_version
    repository = Path(__file__).resolve().parents[1]
    return {
        "schema_version": 1,
        "engine": "postgresql" if postgres else "sqlite",
        "database_version": version,
        "source": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=repository,
            text=True,
        ).strip(),
        "lock_sha256": hashlib.sha256((repository / "uv.lock").read_bytes()).hexdigest(),
        "compiler_sha256": hashlib.sha256(
            (repository / "jobs/common/data_access/client.py").read_bytes()
        ).hexdigest(),
        "adapters_sha256": hashlib.sha256(
            (repository / "jobs/common/data_access/adapters.py").read_bytes()
        ).hexdigest(),
        "benchmark_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "fixture_rows": rows,
        "warm_repeats": repeats,
        "load_ms_without_index": load_ms,
        "scope": (
            "synthetic compiler/database stage; excludes auth/Arrow/validation; "
            "first read is not cold-cache proof"
        ),
        "cases": cases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["sqlite", "postgresql"], required=True)
    parser.add_argument("--rows", type=int, default=50000)
    parser.add_argument("--repeats", type=int, default=15)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = measure(args.engine, args.rows, args.repeats)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
