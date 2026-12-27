"""Explicit split/cash/symbol semantics; no inferred payouts or future adjustments."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

import pyarrow as pa
from pydantic import Field, model_validator

from jobs.common.data_access.models import Model
from jobs.common.point_in_time.clock import utc
from jobs.common.point_in_time.models import DatasetSemantics, TemporalError


class Action(Model):
    action_id: str = Field(min_length=1, max_length=200)
    version: int = Field(ge=1, strict=True)
    instrument_id: str = Field(min_length=1, max_length=200)
    kind: Literal["split", "cash_dividend", "symbol_change", "cash_delisting"]
    announced_at: datetime
    effective_at: datetime
    ratio: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    cash_amount: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: Literal["USD"] | None = None
    new_symbol: str | None = Field(default=None, min_length=1, max_length=80)

    @model_validator(mode="after")
    def semantics(self):
        utc(self.announced_at)
        utc(self.effective_at)
        if self.kind == "split":
            valid = self.ratio is not None and all(
                x is None for x in (self.cash_amount, self.currency, self.new_symbol)
            )
        elif self.kind in {"cash_dividend", "cash_delisting"}:
            valid = (
                self.cash_amount is not None
                and self.currency == "USD"
                and all(x is None for x in (self.ratio, self.new_symbol))
            )
        else:
            valid = self.new_symbol is not None and all(
                x is None for x in (self.ratio, self.cash_amount, self.currency)
            )
        if not valid:
            raise ValueError("corporate-action payload has missing or incompatible source terms")
        return self


def read_actions(table: pa.Table, spec: DatasetSemantics, known_at: datetime) -> tuple[Action, ...]:
    fields = {
        "action_id": spec.action_id_column,
        "version": spec.action_version_column,
        "instrument_id": spec.instrument_column,
        "kind": spec.action_kind_column,
        "announced_at": spec.announced_column,
        "effective_at": spec.effective_column,
        "ratio": spec.split_ratio_column,
        "cash_amount": spec.cash_amount_column,
        "currency": spec.currency_column,
        "new_symbol": spec.new_symbol_column,
    }
    if any(name is None or name not in table.column_names for name in fields.values()):
        raise TemporalError("corporate-action schema differs from source policy")
    result = []
    identities = set()
    clocks = set()
    for row in table.to_pylist():
        try:
            action = Action.model_validate({k: row[v] for k, v in fields.items()})
        except ValueError:
            raise TemporalError("invalid or unsupported source corporate action") from None
        if action.action_id in identities:
            raise TemporalError("corporate-action versions are ambiguous within the snapshot")
        if utc(action.announced_at) > utc(known_at):
            raise TemporalError("corporate action was not announced at the knowledge cutoff")
        # No invented ordering when split/cash terms share an exact effective instant.
        clock = (action.instrument_id, utc(action.effective_at))
        if clock in clocks:
            raise TemporalError(
                "simultaneous corporate actions require an upstream combined contract"
            )
        identities.add(action.action_id)
        clocks.add(clock)
        result.append(action)
    return tuple(sorted(result, key=lambda x: (utc(x.effective_at), x.action_id)))


def split_adjusted(
    table: pa.Table,
    actions: tuple[Action, ...],
    spec: DatasetSemantics,
    price_column: str,
    *,
    through: datetime,
    known_at: datetime,
) -> pa.Table:
    through, known_at = utc(through), utc(known_at)
    if through > known_at:
        raise TemporalError("adjustment horizon exceeds known information")
    if not spec.observation_column or price_column not in table.column_names:
        raise TemporalError("adjustment needs declared observation times and a price column")
    adjusted = []
    for row in table.to_pylist():
        observed = utc(row[spec.observation_column])
        price = row[price_column]
        if type(price) not in (int, float) or not math.isfinite(price) or observed > through:
            raise TemporalError("invalid price or future adjustment observation")
        factor = 1.0
        for action in actions:
            if (
                action.instrument_id == row[spec.instrument_column]
                and action.kind == "split"
                and observed < utc(action.effective_at) <= through
            ):
                if utc(action.announced_at) > known_at:
                    raise TemporalError("future corporate action cannot adjust a historical price")
                assert action.ratio is not None
                factor /= action.ratio
        result = price * factor
        if not math.isfinite(result):
            raise TemporalError("adjusted price exceeds numeric limits")
        adjusted.append(result)
    name = price_column + "_split_adjusted"
    if name in table.column_names:
        raise TemporalError("adjusted output cannot replace an existing input column")
    return table.append_column(name, pa.array(adjusted, type=pa.float64()))


def roll_holdings(
    holdings: dict[str, float],
    actions: tuple[Action, ...],
    *,
    start: datetime,
    end: datetime,
    known_at: datetime,
) -> dict:
    start, end, known_at = utc(start), utc(end), utc(known_at)
    if (
        start >= end
        or end > known_at
        or not holdings
        or any(
            not key or type(value) not in (int, float) or not math.isfinite(value) or value < 0
            for key, value in holdings.items()
        )
    ):
        raise TemporalError("invalid holdings, interval or future action horizon")
    positions = dict(holdings)
    cash = 0.0
    applied = []
    for action in sorted(actions, key=lambda x: (utc(x.effective_at), x.action_id)):
        if not start < utc(action.effective_at) <= end or action.instrument_id not in positions:
            continue
        if utc(action.announced_at) > known_at:
            raise TemporalError("future announcement cannot affect historical holdings")
        shares = positions[action.instrument_id]
        if action.kind == "split":
            assert action.ratio is not None
            positions[action.instrument_id] *= action.ratio
        elif action.kind in {"cash_dividend", "cash_delisting"}:
            assert action.cash_amount is not None
            cash += shares * action.cash_amount
            if action.kind == "cash_delisting":
                del positions[action.instrument_id]
        # Symbol changes retain the permanent identity and the holding quantity.
        applied.append({"action_id": action.action_id, "version": action.version})
    if not math.isfinite(cash) or any(not math.isfinite(x) for x in positions.values()):
        raise TemporalError("corporate-action result exceeds numeric limits")
    return {"holdings": positions, "cash": cash, "currency": "USD", "actions": applied}
