"""Canonical values shared by query parameters, SQLite expressions and Arrow results."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime
from typing import Any

from jobs.common.data_access.models import Column, ResultError


def normalize(value: Any, column: Column) -> Any:
    """Strict result types; never silently coerce units, naive times, or nulls."""
    if value is None:
        if not column.nullable:
            raise ResultError("null in a non-nullable column")
        return None
    kind = column.dtype
    if kind == "string" and isinstance(value, str):
        return value
    if kind == "int64" and type(value) is int and -(2**63) <= value < 2**63:
        return value
    if kind == "float64" and type(value) in {float, int} and math.isfinite(value):
        return float(value)
    if kind == "bool" and (type(value) is bool or type(value) is int and value in {0, 1}):
        return bool(value)
    if kind == "date":
        if type(value) is date:
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError:
                pass
    if kind == "timestamp":
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                raise ResultError("invalid timestamp result") from None
        if isinstance(value, datetime) and value.tzinfo and value.utcoffset() is not None:
            return value.astimezone(UTC)
    raise ResultError("result value does not match the declared dataset schema")


def wire_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(timespec="microseconds")
    if type(value) is date:
        return value.isoformat()
    return value
