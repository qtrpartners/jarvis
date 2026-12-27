"""Synthetic example using the same approved database read in both editors."""

from datetime import date

from jobs.common.analysis import client


def summarize() -> dict[str, float]:
    table, _ = client().read_partition("prices", date(2026, 12, 20))
    prices = table.column("close").to_pylist()
    return {"mean_close": sum(prices) / len(prices), "instrument_count": float(len(prices))}
