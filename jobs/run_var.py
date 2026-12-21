"""Empirical one-day risk of observed historical book P&L, in one currency.

This model does not revalue the current book under historical risk-factor moves.
"""

from __future__ import annotations

import os
from datetime import timedelta

import pandas as pd

from jobs.common.derived import (
    RISK_MODEL,
    DerivedError,
    DerivedPolicy,
    DerivedRun,
    historical_risk,
    read_replay_plan,
)
from jobs.common.harness import JobContext, JobResult, entrypoint

DATASET = "var"
LOOKBACK_DAYS = 500


def run(ctx: JobContext) -> JobResult:
    policy = DerivedPolicy.from_env()
    replay = read_replay_plan()
    try:
        lookback = int(
            os.environ.get("RP_VAR_LOOKBACK_DAYS")
            or (replay["lookback_days"] if replay else LOOKBACK_DAYS)
        )
        if not 1 <= lookback <= 3660:
            raise ValueError
    except (ValueError, TypeError):
        raise DerivedError("lookback must contain 1–3660 explicit calendar partitions") from None
    evaluation = DerivedRun(ctx, policy, RISK_MODEL, lookback=lookback)
    skipped = evaluation.prepare(DATASET)
    if skipped:
        return skipped
    evaluation.require_units("daily_pnl", ("pnl",))
    history = []
    empty = 0
    for offset in range(lookback):
        day = ctx.run_date - timedelta(days=lookback - offset - 1)
        rows, _ = evaluation.partition("daily_pnl", day)
        if not rows:
            empty += 1
        if any(row["dt"] != day for row in rows):
            raise DerivedError("daily P&L rows do not match their declared partition")
        history.extend(rows)
        if len(history) > policy.max_history_rows:
            raise DerivedError("historical input exceeds its aggregate row ceiling")
    rows, observations = historical_risk(history, policy.confidence_levels, policy.min_observations)
    for row in rows:
        row.update({"dt": ctx.run_date, "lookback_days": lookback})
    frame = pd.DataFrame(rows)
    return evaluation.finish(
        frame,
        {
            "observations": observations,
            "empty_partitions": empty,
            "quantile_method": "inverted_cdf",
            "es_method": "fractional_empirical_tail",
            "horizon_observation_periods": 1,
            "valuation_cutoff": policy.cutoff(ctx.run_date).isoformat(),
        },
    )


if __name__ == "__main__":
    entrypoint("run_var", run)
