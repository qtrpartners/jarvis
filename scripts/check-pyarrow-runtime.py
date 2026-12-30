"""Check the patched Arrow wheel and normal synthetic Brotli/Parquet compatibility.

Run inside each built image. No cloud, user data, malformed streams or exploit
samples are involved; a version/compatibility check is not an image scan.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from importlib.metadata import version
from io import BytesIO

import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
from packaging.version import Version


def main() -> None:
    installed = version("pyarrow")
    if Version(installed) < Version("26.0.1"):
        raise RuntimeError("PyArrow runtime predates the patched 26.0.1 baseline")
    if not pa.Codec.is_available("brotli"):
        raise RuntimeError("Brotli codec is unavailable; compatibility was not exercised")
    table = pa.table(
        {
            "id": pa.array([1, 2, 3], type=pa.int64()),
            "label": pa.array(["alpha", None, "gamma"], type=pa.string()),
            "amount": pa.array([Decimal("1.25"), None, Decimal("-3.50")]),
            "observed": pa.array(
                [datetime(2026, 12, 30, tzinfo=UTC), None, datetime(2026, 12, 31, tzinfo=UTC)],
                type=pa.timestamp("us", tz="UTC"),
            ),
        }
    )
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink, compression="brotli")
    encoded = sink.getvalue()
    restored = pq.read_table(pa.BufferReader(encoded))
    if not table.equals(restored):
        raise RuntimeError("Brotli Parquet round trip changed the synthetic table")
    pd.testing.assert_frame_equal(pd.read_parquet(BytesIO(encoded.to_pybytes())), table.to_pandas())
    if not pl.read_parquet(BytesIO(encoded.to_pybytes())).equals(pl.from_arrow(table)):
        raise RuntimeError("Polars/Arrow Parquet compatibility changed")
    print(
        json.dumps(
            {
                "pyarrow": installed,
                "arrow_cpp": pa.cpp_version,
                "brotli_available": True,
                "synthetic_brotli_parquet_round_trip": True,
                "pandas_read_compatible": True,
                "polars_read_compatible": True,
                "rows": table.num_rows,
                "image_scan_performed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
