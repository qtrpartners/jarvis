"""Produce an isolated synthetic database and reviewed-policy example for P5.6."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from jobs.common.analysis import AnalysisPolicy, QueryAudit
from jobs.common.data_access.contracts import publication_for_rows
from jobs.common.data_access.models import MANIFEST_TYPES, DataContract
from jobs.common.data_access.templates import dataset_mapping, manifest_mapping


def seed(directory: Path) -> Path:
    directory = directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    source, audit, policy_path = (
        directory / name
        for name in (
            "market.sqlite",
            "audit.sqlite",
            "policy.json",
        )
    )
    if any(path.exists() for path in (source, audit, policy_path)):
        raise ValueError("use an empty fixture directory")
    source.touch(mode=0o600, exist_ok=False)
    day = date(2026, 12, 20)
    ts, ingestion, published = (
        datetime(2026, 12, 20, 23, minute, tzinfo=UTC) for minute in (0, 5, 10)
    )
    datasets, contracts = {}, {}
    for name, version in (("ohlcv_hourly", 1), ("daily_pnl", 2)):
        contract = DataContract.model_validate_json(
            Path(f"config/data-contracts/{name}.v{version}.json").read_text()
        )
        contracts[name] = contract
        datasets[name] = dataset_mapping(contract, "approved_market", name)
    datasets["publications"] = manifest_mapping("approved_market", "publications")
    types = {
        "string": "TEXT",
        "int64": "INTEGER",
        "float64": "REAL",
        "timestamp": "TEXT",
        "date": "TEXT",
        "bool": "INTEGER",
    }
    with sqlite3.connect(source) as connection:
        for name, contract in contracts.items():
            connection.execute(
                f'CREATE TABLE "{name}" ('
                + ",".join(
                    f'"{col}" {types[field.dtype]}' for col, field in contract.columns.items()
                )
                + ")"
            )
        connection.execute(
            "CREATE TABLE publications ("
            + ",".join(f'"{name}" {types[kind]}' for name, kind in MANIFEST_TYPES.items())
            + ")"
        )

        def insert(table, row):
            values = [
                value.isoformat() if isinstance(value, (date, datetime)) else value
                for value in row.values()
            ]
            connection.execute(
                f'INSERT INTO "{table}" ('
                + ",".join(f'"{col}"' for col in row)
                + ") VALUES ("
                + ",".join("?" for _ in row)
                + ")",
                values,
            )

        for name, contract in contracts.items():
            rows = []
            for index, symbol in enumerate(("AAA", "BBB")):
                row = {"symbol": symbol, "ingested_at": ingestion, "snapshot_id": "fixture1"}
                if name == "ohlcv_hourly":
                    row |= {
                        "ts": ts,
                        "open": 10.0 + index,
                        "high": 12.0 + index,
                        "low": 9.0 + index,
                        "close": 11.0 + index,
                        "volume": 100,
                    }
                else:
                    row |= {"dt": day, "source_ts": ts, "pnl": 2.5 - index}
                rows.append(row)
                insert(name, row)
            insert(
                "publications",
                publication_for_rows(
                    contract,
                    name,
                    day,
                    "fixture1",
                    "synthetic_v1",
                    rows,
                    published,
                ),
            )
    policy = AnalysisPolicy.model_validate(
        {
            "policy_id": "synthetic_research_v1",
            "environment": "dev",
            "principal": "local_researcher",
            "project": "analysis_fixture",
            "data": {
                "sources": {"approved_market": {"plugin": "sqlite", "path": str(source)}},
                "datasets": datasets,
            },
            "grants": {name: {"max_rows": 10000, "timeout_seconds": 10} for name in contracts},
            "audit": {"plugin": "sqlite", "path": str(audit)},
        }
    )
    receipts = QueryAudit(policy.audit, {"RP_ENV": "dev"})
    receipts.initialize()
    receipts.close()
    policy_path.touch(mode=0o600, exist_ok=False)
    policy_path.write_text(policy.model_dump_json())
    return policy_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    print(seed(parser.parse_args().directory))
