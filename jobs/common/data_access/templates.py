"""Small builders for reviewed logical contracts and publication table mappings."""

from __future__ import annotations

from jobs.common.data_access.models import MANIFEST_NULLABLE, MANIFEST_TYPES, DataContract


def dataset_mapping(
    contract: DataContract, source: str, table: str, *, symbol_column: str | None = None
) -> dict:
    return {
        "source": source,
        "table": table,
        "revision": "v1",
        "kind": contract.kind,
        "time_column": contract.partition_column,
        "symbol_column": symbol_column,
        "contract": contract.model_dump(mode="json"),
        "order_by": list(contract.order_by),
        "columns": {
            name: {
                "physical": name,
                "dtype": field.dtype,
                "nullable": field.nullable,
                "unit": field.unit,
            }
            for name, field in contract.columns.items()
        },
    }


def manifest_mapping(source: str, table: str = "dataset_publications") -> dict:
    return {
        "source": source,
        "table": table,
        "revision": "v1",
        "kind": "operational",
        "order_by": ["dataset", "partition", "snapshot_id"],
        "columns": {
            name: {"physical": name, "dtype": kind, "nullable": name in MANIFEST_NULLABLE}
            for name, kind in MANIFEST_TYPES.items()
        },
    }
