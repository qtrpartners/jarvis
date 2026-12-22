"""Point-in-time frozen-position, single-currency linear price P&L."""

from __future__ import annotations

from datetime import timedelta

from jobs.common.derived import PNL_MODEL, DerivedPolicy, DerivedRun, marked_pnl
from jobs.common.harness import JobContext, JobResult, entrypoint

DATASET = "daily_pnl"
BARS_DATASET = "ohlcv_hourly"
POSITIONS_DATASET = "positions"


def run(ctx: JobContext) -> JobResult:
    policy = DerivedPolicy.from_env()
    evaluation = DerivedRun(ctx, policy, PNL_MODEL)
    skipped = evaluation.prepare(DATASET)
    if skipped:
        return skipped
    evaluation.require_units(BARS_DATASET, ("close",))
    evaluation.require_units(POSITIONS_DATASET, ("prev_mark",))
    evaluation.require_units(POSITIONS_DATASET, ("quantity",), unit="position_units")
    evaluation.require_units(POSITIONS_DATASET, ("multiplier",), unit="dimensionless")
    positions, _ = evaluation.partition(
        POSITIONS_DATASET, ctx.run_date - timedelta(days=1), positions=True
    )
    bars, _ = evaluation.partition(BARS_DATASET, ctx.run_date)
    result, total = marked_pnl(
        positions, bars, ctx.run_date, policy.cutoff(ctx.run_date), policy.max_mark_age_seconds
    )
    return evaluation.finish(
        result,
        {
            "total_pnl": total,
            "positions": len(result),
            "valuation_cutoff": policy.cutoff(ctx.run_date).isoformat(),
            "mark_selection": "last_eligible_observation_with_age_bound",
        },
    )


if __name__ == "__main__":
    entrypoint("build_pnl", run)
