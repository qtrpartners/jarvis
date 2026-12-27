"""Resolve sessions only from a pinned, source-owned calendar publication."""

from __future__ import annotations

from datetime import date, timedelta

import pyarrow as pa

from jobs.common.point_in_time.clock import utc, zone
from jobs.common.point_in_time.models import CalendarContract, Session, TemporalError


def sessions(calendar: str, contract: CalendarContract, table: pa.Table) -> dict[date, Session]:
    required = {
        contract.date_column,
        contract.open_column,
        contract.close_column,
        contract.is_open_column,
        contract.version_column,
    }
    if not required <= set(table.column_names):
        raise TemporalError("calendar schema does not match its approved contract")
    rows = sorted(table.to_pylist(), key=lambda x: x[contract.date_column])
    result = {}
    previous = None
    seen = set()
    previous_date = None
    for row in rows:
        day = row[contract.date_column]
        if type(day) is not date or day in seen or row[contract.version_column] != contract.version:
            raise TemporalError("calendar dates or revision differ from source policy")
        if previous_date is not None and day != previous_date + timedelta(days=1):
            raise TemporalError("source calendar has unclassified coverage gaps")
        previous_date = day
        seen.add(day)
        opened, closed, is_open = (
            row[contract.open_column],
            row[contract.close_column],
            row[contract.is_open_column],
        )
        if type(is_open) is not bool:
            raise TemporalError("calendar must explicitly classify open and closed dates")
        if not is_open:
            if opened is not None or closed is not None:
                raise TemporalError("closed dates cannot contain session bounds")
            continue
        if opened is None or closed is None:
            raise TemporalError("open sessions require both bounds")
        opened, closed = utc(opened), utc(closed)
        if (
            opened >= closed
            or closed - opened > timedelta(days=2)
            or opened.astimezone(zone(contract.timezone)).date()
            != day + timedelta(days=contract.open_day_offset)
            or closed.astimezone(zone(contract.timezone)).date()
            != day + timedelta(days=contract.close_day_offset)
        ):
            raise TemporalError("calendar session bounds or local trading-date convention differ")
        result[day] = Session(
            calendar=calendar,
            version=contract.version,
            timezone=contract.timezone,
            trade_date=day,
            opens_at=opened,
            closes_at=closed,
            previous_open_date=previous,
        )
        previous = day
    return result


def input_partition(available: dict[date, Session], run_date: date, declaration: dict) -> date:
    if "session_offset" in declaration and "day_offset" in declaration:
        raise TemporalError("choose one explicit calendar-day or trading-session offset")
    trading = "session_offset" in declaration
    offset = declaration.get("session_offset" if trading else "day_offset", 0)
    if type(offset) is not int or abs(offset) > 3660:
        raise TemporalError("session/day offsets require a bounded explicit integer")
    if not trading:
        return run_date + timedelta(days=offset)
    dates = sorted(available)
    if run_date not in available:
        raise TemporalError("decision is absent from the input source calendar")
    index = dates.index(run_date) + offset
    if not 0 <= index < len(dates):
        raise TemporalError("source calendar does not cover the requested session offset")
    return dates[index]
