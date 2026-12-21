"""Create a new, synthetic OHLCV database and its explicit publication metadata."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from jobs.common.data_access.contracts import publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping
from jobs.common.data_access.values import wire_value


def create(database: Path, contract: DataContract, day: date, *, connection_path: str) -> dict:
    expected = {
        "symbol",
        "ts",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "ingested_at",
        "snapshot_id",
    }
    if set(contract.columns) != expected or contract.contract_id != "ohlcv_hourly":
        raise ValueError("demo requires the example OHLCV contract")
    database.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    source = datetime.combine(day, time(12), tzinfo=UTC)
    snapshot = "synthetic_" + day.strftime("%Y%m%d")
    row = {
        "symbol": "AAA",
        "ts": source,
        "open": 10.0,
        "high": 12.0,
        "low": 9.0,
        "close": 11.0,
        "volume": 100,
        "ingested_at": source + timedelta(hours=1),
        "snapshot_id": snapshot,
    }
    publication = publication_for_rows(
        contract, "ohlcv_hourly", day, snapshot, "synthetic_v1", [row], source + timedelta(hours=2)
    )
    types = {
        "string": "TEXT",
        "int64": "INTEGER",
        "float64": "REAL",
        "bool": "INTEGER",
        "date": "TEXT",
        "timestamp": "TEXT",
    }
    with closing(sqlite3.connect(database)) as connection, connection:
        for table, fields in (
            ("ohlcv_hourly", {n: f.dtype for n, f in contract.columns.items()}),
            ("dataset_publications", MANIFEST_TYPES),
        ):
            connection.execute(
                f'CREATE TABLE "{table}" ('
                + ",".join(f'"{name}" {types[kind]}' for name, kind in fields.items())
                + ")"
            )
        for table, values in (("ohlcv_hourly", row), ("dataset_publications", publication)):
            connection.execute(
                f'INSERT INTO "{table}" ('
                + ",".join(f'"{n}"' for n in values)
                + ") VALUES ("
                + ",".join("?" for _ in values)
                + ")",
                tuple(wire_value(value) for value in values.values()),
            )
    return {
        "schema_version": 1,
        "sources": {"market": {"plugin": "sqlite", "path": connection_path}},
        "datasets": {
            "ohlcv_hourly": dataset_mapping(
                contract, "market", "ohlcv_hourly", symbol_column="symbol"
            ),
            "publications": manifest_mapping("market"),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--contract", required=True, type=Path)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--connection-path", help="Database path as seen by the consuming process.")
    args = parser.parse_args()
    contract = DataContract.model_validate_json(args.contract.read_text())
    config = create(
        args.database,
        contract,
        args.date,
        connection_path=args.connection_path or str(args.database.resolve()),
    )
    descriptor = os.open(args.config, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(config, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
