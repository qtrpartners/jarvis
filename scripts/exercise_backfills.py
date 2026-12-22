"""Repeatable P5.7 backfill drill against isolated synthetic SQLite/PostgreSQL.

Runs real job processes and real SIGKILL/retry scenarios. Never targets existing
source mappings, production databases, cloud artifacts or resource-budget state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from jobs.common import storage
from jobs.common.data_access import DataClient
from jobs.common.data_access.contracts import canonical_json, publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract, Dataset
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping
from jobs.common.data_access.values import normalize
from jobs.common.derived import (
    ALGORITHM_VERSION,
    PNL_MODEL,
    RISK_MODEL,
    DerivedInputPlan,
    DerivedPolicy,
)

ROOT = Path(__file__).resolve().parents[1]
END = date(2026, 12, 20)
LOOKBACK = 60
JOBS = ("pull_ohlcv", "build_pnl", "run_var")
OUTPUTS = {
    "pull_ohlcv": ("raw", "ohlcv_hourly"),
    "build_pnl": ("derived", "daily_pnl"),
    "run_var": ("derived", "var"),
}


class Producer:
    """Test-only upstream producer. Consumers never publish back from Parquet."""

    def __init__(self, directory: Path, days: int, symbols: int, port: int | None):
        self.days, self.symbols, self.postgres = days, symbols, port is not None
        self.start = END - timedelta(days=days - 1)
        self.namespace = "bf_" + uuid.uuid4().hex[:12]
        self.created = False
        if port:
            import psycopg

            self.connection = psycopg.connect(
                host="127.0.0.1",
                port=port,
                dbname="jarvis_test",
                user="postgres",
                password="jarvis-test-only",
            )
            self.execute(f'CREATE SCHEMA "{self.namespace}"')
            self.created = True
            self.execute(f'SET search_path TO "{self.namespace}"')
            self.profile = {
                "plugin": "postgresql",
                "host": "127.0.0.1",
                "port": port,
                "database": "jarvis_test",
                "user": "postgres",
                "sslmode": "disable",
                "credential_env": "JARVIS_BACKFILL_TEST_AUTH",
            }
        else:
            path = directory / "source.sqlite"
            path.touch(mode=0o600, exist_ok=False)
            self.connection = sqlite3.connect(path)
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.profile = {"plugin": "sqlite", "path": str(path)}
        self.contracts, datasets = {}, {}
        types = {
            "string": "TEXT",
            "int64": "BIGINT",
            "float64": "DOUBLE PRECISION",
            "date": "DATE" if self.postgres else "TEXT",
            "timestamp": "TIMESTAMPTZ" if self.postgres else "TEXT",
            "bool": "BOOLEAN" if self.postgres else "INTEGER",
        }
        for name, version in (("ohlcv_hourly", 1), ("positions", 2), ("daily_pnl", 2)):
            contract = DataContract.model_validate_json(
                (ROOT / f"config/data-contracts/{name}.v{version}.json").read_text()
            )
            self.contracts[name] = contract
            mapping = dataset_mapping(contract, "fixture", name)
            if self.postgres:
                mapping["namespace"] = self.namespace
            datasets[name] = mapping
            self.execute(
                f'CREATE TABLE "{name}" ('
                + ",".join(
                    f'"{col}" {types[field.dtype]}' for col, field in contract.columns.items()
                )
                + ', UNIQUE ("snapshot_id",'
                + ",".join(f'"{col}"' for col in contract.unique_keys[0])
                + "))"
            )
        self.execute(
            "CREATE TABLE publications ("
            + ",".join(f'"{col}" {types[kind]}' for col, kind in MANIFEST_TYPES.items())
            + ", PRIMARY KEY(dataset,partition,snapshot_id))"
        )
        datasets["publications"] = manifest_mapping("fixture", "publications")
        if self.postgres:
            datasets["publications"]["namespace"] = self.namespace
        self.config = {"sources": {"fixture": self.profile}, "datasets": datasets}
        self.connection.commit()
        for offset in range(LOOKBACK + days - 1):
            day = self.start - timedelta(days=LOOKBACK - 1) + timedelta(days=offset)
            self.publish_pnl(day)
        for offset in range(days):
            day = self.start + timedelta(days=offset)
            self.publish_positions(day - timedelta(days=1))
            self.publish_bars(day)

    def execute(self, sql: str, values: tuple = ()) -> Any:
        return self.connection.execute(sql.replace("?", "%s") if self.postgres else sql, values)

    @staticmethod
    def stamp(day: date, hour: int, minute: int = 0) -> datetime:
        return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)

    def pnl(self, day: date, index: int, correction: bool = False) -> float:
        value = ((day.toordinal() * 17 + index * 3) % 41 - 20) * 0.25
        return value - 100.0 if correction and index == 0 else value

    def insert(self, table: str, row: dict) -> None:
        values = tuple(
            value.isoformat() if isinstance(value, (date, datetime)) else value
            for value in row.values()
        )
        self.execute(
            f'INSERT INTO "{table}" ('
            + ",".join(f'"{key}"' for key in row)
            + ") VALUES ("
            + ",".join("?" for _ in row)
            + ")",
            values,
        )

    def publish(
        self, name: str, day: date, rows: list[dict], snapshot: str, published: datetime
    ) -> None:
        contract = self.contracts[name]
        mapping = Dataset.model_validate(self.config["datasets"][name])
        rows = [
            {key: normalize(value, mapping.columns[key]) for key, value in row.items()}
            for row in rows
        ]
        self.execute(
            "UPDATE publications SET is_current=? WHERE dataset=? AND partition=?",
            (False, name, day.isoformat()),
        )
        for row in rows:
            self.insert(name, row)
        manifest = publication_for_rows(
            contract, name, day, snapshot, "synthetic_" + snapshot, rows, published
        )
        self.insert("publications", manifest)
        self.connection.commit()

    def publish_positions(self, day: date) -> None:
        snapshot = "positions_" + day.strftime("%Y%m%d")
        rows = [
            {
                "symbol": f"S{i:04}",
                "dt": day,
                "quantity": -1.0 if i % 3 == 0 else 1.0,
                "prev_mark": 100.0,
                "multiplier": 1.0,
                "source_ts": self.stamp(day, 12),
                "ingested_at": self.stamp(day, 22),
                "snapshot_id": snapshot,
            }
            for i in range(self.symbols)
        ]
        self.publish("positions", day, rows, snapshot, self.stamp(day, 23))

    def publish_bars(self, day: date, correction: bool = False) -> None:
        snapshot = "bars_" + day.strftime("%Y%m%d") + ("_v2" if correction else "_v1")
        rows = []
        for i in range(self.symbols):
            quantity = -1.0 if i % 3 == 0 else 1.0
            close = 100.0 + self.pnl(day, i, correction) / quantity
            for hour in range(24):
                rows.append(
                    {
                        "symbol": f"S{i:04}",
                        "ts": self.stamp(day, hour),
                        "open": close,
                        "high": close + 1,
                        "low": close - 1,
                        "close": close,
                        "volume": 100,
                        "ingested_at": self.stamp(END + timedelta(days=1), 0)
                        if correction
                        else self.stamp(day, 23, 5),
                        "snapshot_id": snapshot,
                    }
                )
        rows.sort(key=lambda row: (row["symbol"], row["ts"]))
        self.publish(
            "ohlcv_hourly",
            day,
            rows,
            snapshot,
            self.stamp(END + timedelta(days=1), 0, 1) if correction else self.stamp(day, 23, 10),
        )

    def publish_pnl(
        self, day: date, correction: bool = False, values: dict[str, float] | None = None
    ) -> None:
        snapshot = "pnl_" + day.strftime("%Y%m%d") + ("_v2" if correction else "_v1")
        rows = [
            {
                "symbol": f"S{i:04}",
                "dt": day,
                "pnl": values[f"S{i:04}"] if values is not None else self.pnl(day, i, correction),
                "source_ts": self.stamp(day, 23),
                "ingested_at": self.stamp(END + timedelta(days=1), 0, 5)
                if correction
                else self.stamp(day, 23, 10),
                "snapshot_id": snapshot,
            }
            for i in range(self.symbols)
        ]
        self.publish(
            "daily_pnl",
            day,
            rows,
            snapshot,
            self.stamp(END + timedelta(days=1), 0, 10) if correction else self.stamp(day, 23, 30),
        )

    def counts(self) -> dict[str, int]:
        return {
            name: self.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            for name in (*self.contracts, "publications")
        }

    def close(self) -> None:
        if self.postgres and self.created:
            self.connection.rollback()
            self.execute("SET search_path TO public")
            self.execute(f'DROP SCHEMA "{self.namespace}" CASCADE')
            self.connection.commit()
        self.connection.close()


def write_record(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".pending")
    with temporary.open("w") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def worker(job: str, day: date, fault: str, ready: Path) -> int:
    if os.environ.get("RP_ENV") != "dev" or not os.environ.get("RP_LOCAL_ROOT"):
        raise RuntimeError("drill workers require isolated local development outputs")
    from jobs import build_pnl, pull_ohlcv, run_var
    from jobs.common.harness import main

    def pause(path: str, payload: bytes) -> None:
        fs, _ = storage._fs_and_path(path)
        temporary = path + ".tmp-" + uuid.uuid4().hex
        with fs.open(temporary, "wb") as handle:
            handle.write(payload[: max(1, len(payload) // 2)])
        write_record(ready, {"fault": fault, "temporary": temporary})
        while True:
            signal.pause()

    if fault == "temporary":
        original = storage._atomic_write

        def interrupted(fs, path, payload):
            if path.endswith("/input-plan.json"):
                pause(path, payload)
            original(fs, path, payload)

        storage._atomic_write = interrupted
    elif fault == "archive":
        original_copy = storage.copy_artifacts

        def interrupted_archive(source, destination):
            entries = storage.artifact_manifest(source)
            first = entries[0]["path"]
            destination_path = Path(destination)
            destination_path.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(source) / first, destination_path / first)
            pause(str(destination_path / entries[1]["path"]), b"incomplete-archive")
            original_copy(source, destination)

        storage.copy_artifacts = interrupted_archive
    return main(
        job,
        {"build_pnl": build_pnl.run, "pull_ohlcv": pull_ohlcv.run, "run_var": run_var.run}[job],
        ["--date", day.isoformat()]
        + (["--force"] if os.environ.get("JARVIS_BACKFILL_FORCE") == "1" else []),
    )


class Exercise:
    def __init__(self, directory: Path, producer: Producer):
        self.directory, self.producer = directory, producer
        self.output = directory / "outputs"
        self.output.mkdir()
        self.policy = DerivedPolicy()
        self.env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
        self.env |= {
            "PYTHONPATH": str(ROOT),
            "PYTHONUNBUFFERED": "1",
            "RP_ENV": "dev",
            "RP_CLOUD": "local",
            "RP_LOCAL_ROOT": str(self.output),
            "RP_DATA_ACCESS_CONFIG": json.dumps(producer.config),
            "JARVIS_BACKFILL_TEST_AUTH": '{"password":"jarvis-test-only"}',
            "RP_DERIVED_POLICY": self.policy.model_dump_json(),
            "RP_VAR_LOOKBACK_DAYS": str(LOOKBACK),
            "RP_DATA_QUARANTINE_CONFIG": json.dumps(
                {
                    "state": {"plugin": "sqlite", "path": str(directory / "quarantine.sqlite")},
                    "initialize": True,
                }
            ),
        }
        self.client = DataClient.from_env(self.env)
        self.events: list[dict] = []
        self.plans: dict[tuple[str, date], dict] = {}

    def prefix(self, job: str, day: date) -> Path:
        kind, dataset = OUTPUTS[job]
        return self.output / kind / ("database/" if kind == "raw" else "") / dataset / f"dt={day}"

    def plan(self, job: str, day: date, restatement: bool = False) -> dict:
        cutoff = (
            self.producer.stamp(END + timedelta(days=1), 0, 30)
            if restatement
            else self.policy.cutoff(day)
        )
        partitions = (
            [("positions", day - timedelta(days=1)), ("ohlcv_hourly", day)]
            if job == "build_pnl"
            else [
                ("daily_pnl", day - timedelta(days=offset))
                for offset in range(LOOKBACK - 1, -1, -1)
            ]
        )
        pins = []
        for dataset, partition in partitions:
            selected = (
                min(cutoff, self.policy.cutoff(day, positions=True))
                if dataset == "positions" and not restatement
                else cutoff
            )
            _, evidence = self.client.read_partition(dataset, partition, as_of=selected)
            publication = evidence["contract_validation"]["publication"]
            pins.append(
                {
                    "dataset": dataset,
                    "partition": partition.isoformat(),
                    **{
                        key: publication[key]
                        for key in (
                            "snapshot_id",
                            "checksum",
                            "contract_hash",
                            "contract_id",
                            "contract_version",
                            "source_revision",
                            "published_at",
                        )
                    },
                }
            )
        return DerivedInputPlan.model_validate(
            {
                "schema_version": 1,
                "algorithm_version": ALGORITHM_VERSION,
                "model": PNL_MODEL if job == "build_pnl" else RISK_MODEL,
                "run_date": day,
                "mode": "restatement" if restatement else "as_known",
                "knowledge_cutoff": cutoff,
                "policy_hash": hashlib.sha256(
                    canonical_json(self.policy.model_dump(mode="json"))
                ).hexdigest(),
                "lookback_days": LOOKBACK if job == "run_var" else None,
                "inputs": sorted(pins, key=lambda row: (row["dataset"], row["partition"])),
            }
        ).model_dump(mode="json")

    def attempt(
        self,
        job: str,
        day: date,
        *,
        fault: str = "none",
        force: bool = False,
        plan: dict | None = None,
        expected: int = 0,
    ) -> dict | None:
        event = {
            "job": job,
            "date": day.isoformat(),
            "fault": fault,
            "force": force,
            "attempt": len(self.events) + 1,
            "status": "running",
        }
        self.events.append(event)
        write_record(self.directory / "journal.json", {"schema_version": 1, "events": self.events})
        ready = self.directory / f"ready-{event['attempt']}.json"
        environment = self.env | {"JARVIS_BACKFILL_FORCE": "1" if force else "0"}
        if job != "pull_ohlcv":
            environment["RP_DERIVED_INPUT_PLAN"] = json.dumps(plan or self.plans[(job, day)])
        with (self.directory / f"attempt-{event['attempt']}.log").open("w") as log:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "scripts.exercise_backfills",
                    "_worker",
                    "--job",
                    job,
                    "--date",
                    day.isoformat(),
                    "--fault",
                    fault,
                    "--ready",
                    str(ready),
                ],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                if fault != "none":
                    deadline = time.monotonic() + 30
                    while (
                        not ready.exists()
                        and process.poll() is None
                        and time.monotonic() < deadline
                    ):
                        time.sleep(0.02)
                    if not ready.exists():
                        raise RuntimeError("worker failed to reach interruption boundary")
                    os.killpg(process.pid, signal.SIGKILL)
                    code = process.wait(timeout=10)
                    if code != -signal.SIGKILL:
                        raise RuntimeError("worker interruption did not use SIGKILL")
                else:
                    code = process.wait(timeout=60)
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
        event.update(
            status="interrupted" if fault != "none" else "complete" if code == 0 else "failed",
            returncode=code,
        )
        write_record(self.directory / "journal.json", {"schema_version": 1, "events": self.events})
        prefix = self.prefix(job, day)
        if fault != "none" or expected != 0:
            if (prefix / "_SUCCESS").exists():
                raise RuntimeError("failed/interrupted attempt exposed a success marker")
            if fault == "none" and code != expected:
                raise RuntimeError("unexpected failure status")
            return None
        if code:
            raise RuntimeError(f"job failed; inspect attempt-{event['attempt']}.log")
        marker = json.loads((prefix / "_SUCCESS").read_text())
        actual = self.manifest(prefix)
        if actual != marker["artifacts"]:
            raise RuntimeError("published artifacts differ from receipt")
        expected_paths = (
            {"part-000.parquet"}
            if job == "pull_ohlcv"
            else {"part-000.parquet", "input-plan.json", "policy.json", "validation.json"}
        )
        if {entry["path"] for entry in actual} != expected_paths:
            raise RuntimeError("duplicate or extra backfill artifacts")
        if marker["rows"] != (
            self.producer.symbols * 24
            if job == "pull_ohlcv"
            else self.producer.symbols
            if job == "build_pnl"
            else 2
        ):
            raise RuntimeError("unexpected backfill output row count")
        if job != "pull_ohlcv":
            archive = Path(marker["archive_prefix"])
            if not (archive / "_SUCCESS").exists() or self.manifest(archive) != actual:
                raise RuntimeError("derived archive is incomplete")
        return marker

    @staticmethod
    def manifest(prefix: Path) -> list[dict]:
        return [
            {
                "path": str(path.relative_to(prefix)),
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in sorted(prefix.rglob("*"))
            if path.is_file() and path.name != "_SUCCESS"
        ]

    def run(self) -> dict:
        dates = [self.producer.start + timedelta(days=i) for i in range(self.producer.days)]
        counts = self.producer.counts()
        for day in dates:
            for job in JOBS[1:]:
                self.plans[(job, day)] = self.plan(job, day)
        plans_path = self.directory / "input-plans.json"
        write_record(
            plans_path,
            {f"{job}/{day.isoformat()}": plan for (job, day), plan in self.plans.items()},
        )
        first = dates[0]
        for job in JOBS:
            self.attempt(job, first)
        first_receipts = {job: (self.prefix(job, first) / "_SUCCESS").read_bytes() for job in JOBS}
        interrupted = dates[1]
        self.attempt("pull_ohlcv", interrupted)
        self.attempt("build_pnl", interrupted, fault="temporary")
        if not list(self.prefix("build_pnl", interrupted).glob("*.tmp-*")):
            raise RuntimeError("interruption did not leave an unfinished write")
        # Reload durable coordinator state and resubmit in new worker processes.
        self.events = json.loads((self.directory / "journal.json").read_text())["events"]
        self.plans = {
            (
                key.split("/")[0],
                date.fromisoformat(key.split("/")[1]),
            ): DerivedInputPlan.model_validate(value).model_dump(mode="json")
            for key, value in json.loads(plans_path.read_text()).items()
        }
        for day in dates:
            for job in JOBS:
                self.attempt(job, day)
        if any(
            (self.prefix(job, first) / "_SUCCESS").read_bytes() != first_receipts[job]
            for job in JOBS
        ):
            raise RuntimeError("restart rewrote a completed day")
        original = {
            job: json.loads((self.prefix(job, END) / "_SUCCESS").read_text()) for job in JOBS
        }
        for job in JOBS:
            marker = self.attempt(job, END, force=True)
            if marker["artifacts"] != original[job]["artifacts"]:
                raise RuntimeError("forced rerun changed identical-input bytes")
        # Archive crash on a fresh deterministic restatement identity, before publication.
        last = END
        before_correction = self.producer.counts()
        self.producer.publish_bars(last, correction=True)
        if counts != before_correction:
            raise RuntimeError("consumer backfill modified source tables")
        restated = self.plan("build_pnl", last, restatement=True)
        self.attempt("build_pnl", last, fault="archive", force=True, plan=restated)
        ready = json.loads((self.directory / f"ready-{len(self.events)}.json").read_text())
        archive = Path(ready["temporary"]).parent
        existing = next(path for path in archive.iterdir() if ".tmp-" not in path.name)
        prior_stat = existing.stat().st_mtime_ns
        marker = self.attempt("build_pnl", last, force=True, plan=restated)
        if existing.stat().st_mtime_ns != prior_stat:
            raise RuntimeError("archive retry overwrote a completed object")
        if marker["total_pnl"] != original["build_pnl"]["total_pnl"] - 100:
            raise RuntimeError("correction delta differs from the test producer")
        # The isolated upstream publisher derives the corrected database rows
        # from verified database inputs, never from the output Parquet artifact.
        from jobs.common.derived import marked_pnl

        known_at = self.producer.stamp(END + timedelta(days=1), 0, 30)
        positions, _ = self.client.read_partition(
            "positions", last - timedelta(days=1), as_of=known_at
        )
        bars, _ = self.client.read_partition("ohlcv_hourly", last, as_of=known_at)
        frame, _ = marked_pnl(
            positions.to_pylist(),
            bars.to_pylist(),
            last,
            self.policy.cutoff(last),
            self.policy.max_mark_age_seconds,
        )
        self.producer.publish_pnl(
            last, correction=True, values=dict(zip(frame["symbol"], frame["pnl"], strict=True))
        )
        corrected_counts = self.producer.counts()
        corrected_risk_plan = self.plan("run_var", last, restatement=True)
        risk = self.attempt("run_var", last, force=True, plan=corrected_risk_plan)
        if risk["input_plan_digest"] == original["run_var"]["input_plan_digest"]:
            raise RuntimeError("downstream rebuild reused old input identities")
        # Explicit replay pins original retained DB snapshots, despite current revisions.
        for job in JOBS[1:]:
            replay = self.attempt(job, last, force=True)
            if replay["artifacts"] != original[job]["artifacts"]:
                raise RuntimeError("original snapshot replay changed output bytes")
        # Unknown committed objects are not temporary debris and must never be deleted.
        target = self.prefix("run_var", last)
        extra = target / "part-001.parquet"
        shutil.copyfile(target / "part-000.parquet", extra)
        self.attempt("run_var", last, force=True, expected=1)
        if not extra.exists():
            raise RuntimeError("unexpected output was silently removed")
        extra.unlink()  # Explicit drill-operator remediation of our injected duplicate.
        self.attempt("run_var", last, force=True)
        if self.producer.counts() != corrected_counts:
            raise RuntimeError("replay or retry modified source rows/publications")
        for day in dates:
            for job in JOBS:
                # All final partitions remain readable and contain exactly their declared files.
                prefix = self.prefix(job, day)
                marker = json.loads((prefix / "_SUCCESS").read_text())
                if self.manifest(prefix) != marker["artifacts"]:
                    raise RuntimeError("final partition integrity check failed")
        return {
            "schema_version": 1,
            "result": "pass",
            "engine": "postgresql" if self.producer.postgres else "sqlite",
            "window": {
                "start": dates[0].isoformat(),
                "end_inclusive": END.isoformat(),
                "days": len(dates),
                "symbols": self.producer.symbols,
                "risk_observations": LOOKBACK,
            },
            "source_rows_before": counts,
            "source_rows_after_correction": corrected_counts,
            "attempts": len(self.events),
            "checks": {
                "multi_day": True,
                "sigkill_temporary_retry": True,
                "completed_days_unchanged": True,
                "forced_rerun_byte_identity": True,
                "partial_archive_resume": True,
                "existing_archive_objects_preserved": True,
                "correction_pnl_delta": -100,
                "downstream_database_rebuild": True,
                "original_snapshot_replay": True,
                "duplicate_object_rejected": True,
                "consumer_source_writes": 0,
                "final_partitions": len(dates) * len(JOBS),
            },
            "sources": {
                name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                for name in (
                    "scripts/exercise_backfills.py",
                    "jobs/common/harness.py",
                    "jobs/common/storage.py",
                    "jobs/common/derived.py",
                    "jobs/pull_ohlcv.py",
                    "jobs/build_pnl.py",
                    "jobs/run_var.py",
                    "uv.lock",
                )
            },
            "final_artifact_digests": {
                f"{job}/{day.isoformat()}": hashlib.sha256(
                    canonical_json(self.manifest(self.prefix(job, day)))
                ).hexdigest()
                for day in dates
                for job in JOBS
            },
            "python": sys.version.split()[0],
            "completed_at": datetime.now(UTC).isoformat(),
            "qualification": (
                "synthetic local process/database drill; cloud and live-source acceptance pending"
            ),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "_worker"])
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--postgres-port", type=int)
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument("--symbols", type=int, default=200)
    parser.add_argument("--job", choices=JOBS)
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--fault", choices=["none", "temporary", "archive"], default="none")
    parser.add_argument("--ready", type=Path)
    args = parser.parse_args()
    if args.action == "_worker":
        if not (args.job and args.date and args.ready):
            parser.error("worker arguments are required")
        return worker(args.job, args.date, args.fault, args.ready)
    if os.environ.get("RP_ENV") == "prod" or os.environ.get("RP_ANALYSIS_MODE") == "governed":
        parser.error("drill is restricted to non-production development contexts")
    if not args.directory or not 2 <= args.days <= 10 or not 2 <= args.symbols <= 1000:
        parser.error("choose an empty directory, 2–10 days and 2–1000 synthetic instruments")
    directory = args.directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(directory.iterdir()):
        parser.error("exercise directory must be empty")
    producer = None
    try:
        producer = Producer(directory, args.days, args.symbols, args.postgres_port)
        report = Exercise(directory, producer).run()
        write_record(directory / "report.json", report)
        print(json.dumps(report, sort_keys=True))
        return 0
    except Exception as error:
        write_record(
            directory / "failure.json", {"result": "fail", "error_type": type(error).__name__}
        )
        print("backfill drill failed; inspect the private attempt logs", file=sys.stderr)
        return 1
    finally:
        if producer:
            producer.close()


if __name__ == "__main__":
    raise SystemExit(main())
