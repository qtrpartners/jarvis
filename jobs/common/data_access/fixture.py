"""Empty sealed database publisher for infrastructure acceptance; no market data."""

from __future__ import annotations

import json
import os
import signal
import sqlite3
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path


def source_mapping(path: str) -> dict:
    event_types = {
        "sequence": "int64",
        "entity": "string",
        "revision": "int64",
        "operation": "string",
        "updated_at": "timestamp",
        "price": "float64",
    }
    frontier_types = {
        "complete_through": "int64",
        "first_sequence": "int64",
        "epoch": "string",
        "published_at": "timestamp",
    }

    def mapping(table: str, types: dict[str, str], order: str) -> dict:
        return {
            "source": "feed_database",
            "kind": "operational",
            "table": table,
            "revision": "v1",
            "order_by": [order],
            "columns": {
                name: {
                    "physical": name,
                    "dtype": kind,
                    **({"nullable": True} if name == "price" else {}),
                }
                for name, kind in types.items()
            },
        }

    return {
        "schema_version": 1,
        "sources": {"feed_database": {"plugin": "sqlite", "path": path}},
        "datasets": {
            "changes": mapping("changes", event_types, "sequence"),
            "frontier": mapping("frontier", frontier_types, "complete_through"),
        },
    }


def consumer_mapping(path: str) -> dict:
    return {
        "consumer": "infrastructure_fixture",
        "dataset": "changes",
        "frontier_dataset": "frontier",
        "state": {"plugin": "sqlite", "path": path},
        "key_columns": ["entity"],
        "initialize": True,
    }


def smoke() -> None:
    path = "/data/feed-fixture/source.sqlite"
    initialize(Path(path))
    publish(Path(path))
    os.environ["RP_DATA_ACCESS_CONFIG"] = json.dumps(source_mapping(path))
    os.environ["RP_INCREMENTAL_CONFIG"] = json.dumps(
        consumer_mapping("/data/feed-state/state.sqlite")
    )
    from jobs.feed import main as run_feed

    run_feed()


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as database:
        database.execute(
            "CREATE TABLE IF NOT EXISTS changes (sequence BIGINT PRIMARY KEY, "
            "entity TEXT, revision BIGINT, operation TEXT, updated_at TEXT, price REAL)"
        )
        database.execute(
            "CREATE TABLE IF NOT EXISTS frontier (complete_through BIGINT PRIMARY KEY, "
            "first_sequence BIGINT, epoch TEXT, published_at TEXT)"
        )
        database.execute(
            "INSERT OR IGNORE INTO frontier VALUES (0,1,'empty_fixture',?)",
            (datetime.now(UTC).isoformat(),),
        )
    path.chmod(0o600)


def publish(path: Path) -> None:
    with sqlite3.connect(path) as database:
        database.execute("UPDATE frontier SET published_at=?", (datetime.now(UTC).isoformat(),))


def main() -> None:
    path = Path(os.environ.get("RP_FIXTURE_DB", "/data/feed-fixture/source.sqlite"))
    if "--health" in sys.argv:
        try:
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as database:
                row = database.execute("SELECT published_at FROM frontier").fetchone()
            raise SystemExit(
                0
                if row and (datetime.now(UTC) - datetime.fromisoformat(row[0])).total_seconds() < 15
                else 1
            )
        except sqlite3.Error:
            raise SystemExit(1) from None
    initialize(path)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    while not stop.is_set():
        publish(path)
        stop.wait(1)


if __name__ == "__main__":
    main()
