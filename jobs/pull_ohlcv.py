"""Export a logical day of database-backed OHLCV into a durable artifact.

All inputs come through the data-access plugin; this job never contacts a vendor.
The artifact is not an alternate market-data input for downstream jobs.
"""

from __future__ import annotations

from jobs.common import storage
from jobs.common.data_access import DataClient
from jobs.common.harness import JobContext, JobResult, entrypoint, skip_if_complete

SOURCE = "database"
DATASET = "ohlcv_hourly"
COLUMNS = ("symbol", "ts", "open", "high", "low", "close", "volume")


def run(ctx: JobContext) -> JobResult:
    prefix = storage.raw_prefix(SOURCE, DATASET, ctx.run_date)
    if skip_if_complete(ctx, prefix):
        return JobResult(
            output_prefix=prefix,
            rows=0,
            metadata={"skipped": True},
            expected_artifacts=("part-000.parquet",),
        )
    table, provenance = DataClient.from_env().read_partition(DATASET, ctx.run_date, columns=COLUMNS)
    if not table.num_rows:
        raise RuntimeError("database returned no OHLCV bars for the logical day")
    storage.write_parquet(table.to_pandas(), prefix)
    return JobResult(
        output_prefix=prefix,
        rows=table.num_rows,
        metadata={"source": SOURCE, "data_access": provenance},
        expected_artifacts=("part-000.parquet",),
    )


if __name__ == "__main__":
    entrypoint("pull_ohlcv", run)
