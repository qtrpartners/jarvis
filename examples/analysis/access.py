"""The same governed database workflow can run in a notebook or research script."""

from datetime import date

from jobs.common.analysis import client


def summarize(day: date) -> dict:
    approved = client()
    raw, raw_evidence = approved.read_partition("ohlcv_hourly", day)
    derived, derived_evidence = approved.read_partition("daily_pnl", day)
    return {
        "raw_rows": len(raw),
        "derived_rows": len(derived),
        "close_mean": sum(raw.column("close").to_pylist()) / len(raw),
        "total_pnl": sum(derived.column("pnl").to_pylist()),
        "inputs": [raw_evidence, derived_evidence],
    }
