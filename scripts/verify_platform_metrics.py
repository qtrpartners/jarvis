"""Verify bounded Cloud Monitoring delivery without fetching market rows or changing IAM."""

from __future__ import annotations

import argparse
import itertools
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path


def verify(contract: dict, client, required: set[str], now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    project = contract["project_id"]
    environment = contract["environment"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project) or environment not in {
        "dev",
        "stage",
        "prod",
    }:
        raise ValueError("invalid metric scope")
    definitions = dict(contract["native"])
    for name, definition in contract["log_metrics"].items():
        definitions[name] = {
            "filter": f'metric.type="{definition["type"]}" AND '
            f'metric.labels.environment="{environment}"',
            "lookback_seconds": 900,
        }
    if not required or not required <= definitions.keys():
        raise ValueError("explicit required metric names must resolve to the inventory")
    rows = []
    for name, definition in definitions.items():
        lookback = definition["lookback_seconds"]
        if not 60 <= lookback <= 172800 or len(definition["filter"]) > 4096:
            raise ValueError("metric query exceeds the observation bound")
        row: dict = {"metric": name, "required": name in required, "state": "unavailable"}
        try:
            response = client.list_time_series(
                request={
                    "name": f"projects/{project}",
                    "filter": definition["filter"],
                    "interval": {"start_time": now - timedelta(seconds=lookback), "end_time": now},
                    "view": "FULL",
                    "page_size": 100,
                },
                timeout=10,
            )
            # Inspect timestamps and sample counts only; never print response/labels.
            series = list(itertools.islice(response, 501))
            if len(series) > 500:
                row["state"] = "truncated"
            else:
                stamps = [point.interval.end_time for item in series for point in item.points]
                if stamps and all(
                    now - timedelta(seconds=lookback) <= stamp <= now for stamp in stamps
                ):
                    row.update(
                        state="observed",
                        series=len(series),
                        samples=len(stamps),
                        latest_at=max(stamps).isoformat(),
                    )
        except Exception:
            row["state"] = "query_failed"
        rows.append(row)
    return {
        "schema_version": 1,
        "scope": "delivery_only_not_slo_compliance",
        "project_id": project,
        "environment": environment,
        "observed_at": now.isoformat(),
        "ok": all(row["state"] == "observed" for row in rows if row["required"]),
        "metrics": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--require", action="append", required=True)
    args = parser.parse_args()
    try:
        from google.cloud import monitoring_v3

        contract = json.loads(args.contract.read_text())
        # Accept either a dedicated output or `terraform output -json` wrapper.
        contract = contract.get("platform_metrics", contract)
        contract = contract.get("value", contract)
        result = verify(contract, monitoring_v3.MetricServiceClient(), set(args.require))
    except Exception:
        parser.exit(2, "invalid/unavailable metrics contract or observer credentials\n")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
