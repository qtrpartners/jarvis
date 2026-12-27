from datetime import UTC, date, datetime, timedelta

import pyarrow as pa
import pytest
from pydantic import ValidationError

from jobs.common.point_in_time.actions import Action, roll_holdings
from jobs.common.point_in_time.calendar import sessions
from jobs.common.point_in_time.clock import localize, tzdata_version
from jobs.common.point_in_time.models import CalendarContract, TemporalError


def test_frozen_timezone_fold_gap_and_cross_platform_data():
    assert tzdata_version() == "2026.4"
    with pytest.raises(TemporalError, match="ambiguous"):
        localize(datetime(2026, 11, 1, 1, 30), "America/New_York")
    first = localize(datetime(2026, 11, 1, 1, 30), "America/New_York", fold=0)
    second = localize(datetime(2026, 11, 1, 1, 30), "America/New_York", fold=1)
    assert second - first == timedelta(hours=1)
    for fold in (None, 0, 1):
        with pytest.raises(TemporalError, match="nonexistent"):
            localize(datetime(2026, 3, 8, 2, 30), "America/New_York", fold=fold)
    assert localize(datetime(2026, 3, 6, 9, 30), "America/New_York").hour == 14
    assert localize(datetime(2026, 3, 9, 9, 30), "America/New_York").hour == 13
    with pytest.raises(TemporalError):
        localize(datetime(2026, 1, 1), "../UTC")


def test_declared_overnight_and_early_close_sessions_never_use_utc_date_floor():
    contract = CalendarContract(
        owner="source_owner",
        version="v1",
        timezone="America/Chicago",
        dataset="sessions",
        partition=date(2026, 11, 1),
        role="calendar",
        open_day_offset=-1,
    )
    table = pa.Table.from_pylist(
        [
            {
                "session_date": date(2026, 11, 30),
                "is_open": True,
                "opens_at": localize(datetime(2026, 11, 29, 17), "America/Chicago"),
                "closes_at": localize(datetime(2026, 11, 30, 17), "America/Chicago"),
                "calendar_version": "v1",
            }
        ]
    )
    session = sessions("XTEST", contract, table)[date(2026, 11, 30)]
    assert session.opens_at == datetime(2026, 11, 29, 23, tzinfo=UTC)
    assert session.opens_at.date() != session.trade_date
    assert session.closes_at == datetime(2026, 11, 30, 23, tzinfo=UTC)
    with pytest.raises(TemporalError, match="local trading-date"):
        sessions("XTEST", contract.model_copy(update={"open_day_offset": 0}), table)


def action(identity, kind, hour, **values):
    return Action(
        action_id=identity,
        version=1,
        instrument_id="PERM_A",
        kind=kind,
        announced_at=datetime(2026, 11, 27, 17, tzinfo=UTC),
        effective_at=datetime(2026, 11, 30, hour, tzinfo=UTC),
        **values,
    )


def test_split_dividend_symbol_and_explicit_delisting_cash_terms():
    actions = (
        action("split", "split", 14, ratio=2),
        action("symbol", "symbol_change", 15, new_symbol="NEW"),
        action("cash", "cash_dividend", 16, cash_amount=1.25, currency="USD"),
        action("delist", "cash_delisting", 20, cash_amount=30, currency="USD"),
    )
    known = datetime(2026, 11, 30, 21, tzinfo=UTC)
    result = roll_holdings(
        {"PERM_A": 10},
        actions,
        start=datetime(2026, 11, 30, 13, tzinfo=UTC),
        end=datetime(2026, 11, 30, 19, tzinfo=UTC),
        known_at=known,
    )
    assert result["holdings"] == {"PERM_A": 20} and result["cash"] == 25
    final = roll_holdings(
        {"PERM_A": 10},
        actions,
        start=datetime(2026, 11, 30, 13, tzinfo=UTC),
        end=known,
        known_at=known,
    )
    assert final["holdings"] == {} and final["cash"] == 625
    with pytest.raises(ValidationError):
        action("missing", "cash_delisting", 20)
    with pytest.raises(ValidationError):
        action("unknown", "merger", 20)
    with pytest.raises(TemporalError, match="future announcement"):
        roll_holdings(
            {"PERM_A": 10},
            (actions[0].model_copy(update={"announced_at": known + timedelta(days=1)}),),
            start=datetime(2026, 11, 30, 13, tzinfo=UTC),
            end=known,
            known_at=known,
        )
    with pytest.raises(TemporalError):
        roll_holdings(
            {"PERM_A": 10}, actions, start=known, end=known + timedelta(days=1), known_at=known
        )


def test_reverse_split_and_future_effective_event_are_not_applied_early():
    split = action("reverse", "split", 18, ratio=0.1)
    announced = datetime(2026, 11, 30, 17, tzinfo=UTC)
    result = roll_holdings(
        {"PERM_A": 100},
        (split,),
        start=datetime(2026, 11, 30, 13, tzinfo=UTC),
        end=announced,
        known_at=announced,
    )
    assert result["holdings"] == {"PERM_A": 100} and not result["actions"]
    later = datetime(2026, 11, 30, 21, tzinfo=UTC)
    result = roll_holdings({"PERM_A": 100}, (split,), start=announced, end=later, known_at=later)
    assert result["holdings"] == {"PERM_A": 10}
