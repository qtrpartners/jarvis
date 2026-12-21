"""Explicit numerical kernels and point-in-time run plans for derived jobs."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from typing import Any, Literal

import pandas as pd
from pydantic import Field, ValidationError, field_validator, model_validator

from jobs.common import storage
from jobs.common.data_access import ConfigurationError, DataAccessError, DataClient
from jobs.common.data_access.contracts import Identity, canonical_json
from jobs.common.data_access.models import Model, Name
from jobs.common.harness import JobContext, JobResult, skip_if_complete

ALGORITHM_VERSION = "derived-v2"
PNL_MODEL = "frozen_position_price_pnl"
RISK_MODEL = "historical_book_pnl_empirical"
ABS_TOLERANCE = 1e-8
REL_TOLERANCE = 1e-12
DERIVED_ARTIFACTS = ("part-000.parquet", "input-plan.json", "policy.json", "validation.json")


class DerivedError(DataAccessError):
    pass


class DerivedPolicy(Model):
    schema_version: Literal[1] = 1
    policy_id: Name = "calendar_usd_v1"
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    valuation_time_utc: str = "23:59:59.999999"
    positions_cutoff_utc: str = "00:00:00"
    max_mark_age_seconds: int = Field(default=3600, ge=0, le=86400)
    min_observations: int = Field(default=60, ge=2, le=3660)
    max_history_rows: int = Field(default=1_000_000, ge=1, le=10_000_000)
    confidence_levels: tuple[str, ...] = ("0.95", "0.99")

    @field_validator("valuation_time_utc", "positions_cutoff_utc")
    @classmethod
    def clock(cls, value: str) -> str:
        try:
            parsed = time.fromisoformat(value)
            if parsed.tzinfo is not None:
                raise ValueError
        except ValueError:
            raise ValueError("policy clocks must be timezone-free UTC times") from None
        return parsed.isoformat()

    @field_validator("confidence_levels")
    @classmethod
    def confidences(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if not values or len(values) > 10:
            raise ValueError("policy requires 1–10 confidence levels")
        try:
            numbers = [decimal(value) for value in values]
        except DerivedError:
            raise ValueError("confidence levels must be finite decimals") from None
        if any(
            not 0 < value < 1 or int(value.as_tuple().exponent) < -12 for value in numbers
        ) or numbers != sorted(set(numbers)):
            raise ValueError("confidence levels must be unique and increasing inside (0,1)")
        return tuple(str(value) for value in numbers)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DerivedPolicy:
        environment = os.environ if env is None else env
        raw = environment.get("RP_DERIVED_POLICY", "")
        try:
            if not raw and environment.get("RP_ENV") != "prod":
                return cls()
            if not raw or len(raw) > 65536:
                raise ValueError
            return cls.model_validate_json(raw)
        except (ValueError, ValidationError, DerivedError):
            raise ConfigurationError("invalid or missing RP_DERIVED_POLICY") from None

    def cutoff(self, day: date, *, positions: bool = False) -> datetime:
        return datetime.combine(
            day,
            time.fromisoformat(self.positions_cutoff_utc if positions else self.valuation_time_utc),
            tzinfo=UTC,
        )


def decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise DerivedError("numeric input is not a supported real value")
    try:
        result = Decimal(str(value))
    except Exception:
        raise DerivedError("invalid numeric input") from None
    if not result.is_finite() or result.copy_abs() > Decimal("1e100"):
        raise DerivedError("numeric input is nonfinite or outside the model ceiling")
    return result


def floating(value: Decimal) -> float:
    result = float(value)
    with localcontext() as context:
        context.prec = 50
        allowed = max(Decimal(str(ABS_TOLERANCE)), Decimal(str(REL_TOLERANCE)) * abs(value))
        if not math.isfinite(result) or abs(Decimal(str(result)) - value) > allowed:
            raise DerivedError("result exceeds the declared float64 error tolerance")
    return 0.0 if result == 0 else result


def marked_pnl(
    positions: Sequence[dict[str, Any]],
    bars: Sequence[dict[str, Any]],
    day: date,
    cutoff: datetime,
    max_age_seconds: int,
) -> tuple[pd.DataFrame, float]:
    if not positions:
        raise DerivedError("positions must explicitly identify a nonempty frozen book")
    if (
        cutoff.tzinfo is None
        or cutoff.utcoffset() is None
        or cutoff.astimezone(UTC).date() != day
        or max_age_seconds < 0
    ):
        raise DerivedError("valuation cutoff must be an aware timestamp on the logical date")
    if any(
        not {"symbol", "dt", "quantity", "prev_mark", "multiplier"} <= row.keys()
        or not isinstance(row["symbol"], str)
        or not row["symbol"]
        for row in positions
    ):
        raise DerivedError("position schema is invalid")
    if any(not {"symbol", "ts", "close"} <= row.keys() for row in bars):
        raise DerivedError("mark schema is invalid")
    marks: dict[str, tuple[datetime, Decimal]] = {}
    seen_bars = set()
    for bar in bars:
        timestamp, symbol = bar["ts"], bar["symbol"]
        if (
            not isinstance(timestamp, datetime)
            or timestamp.tzinfo is None
            or timestamp.utcoffset() is None
            or timestamp.astimezone(UTC).date() != day
            or timestamp > cutoff
            or not isinstance(symbol, str)
            or not symbol
        ):
            raise DerivedError("invalid mark identity or valuation timestamp")
        key = (symbol, timestamp)
        if key in seen_bars:
            raise DerivedError("duplicate mark timestamp")
        seen_bars.add(key)
        price = decimal(bar["close"])
        if symbol not in marks or marks[symbol][0] < timestamp:
            marks[symbol] = (timestamp, price)
    rows, seen_positions = [], set()
    with localcontext() as context:
        context.prec = 50
        total = Decimal(0)
        for position in sorted(positions, key=lambda row: row["symbol"]):
            symbol = position["symbol"]
            if not isinstance(symbol, str) or not symbol or symbol in seen_positions:
                raise DerivedError("duplicate or invalid position identity")
            seen_positions.add(symbol)
            if position["dt"] != day - timedelta(days=1):
                raise DerivedError("positions must be the prior calendar partition")
            if symbol not in marks or (cutoff - marks[symbol][0]).total_seconds() > max_age_seconds:
                raise DerivedError("held instrument lacks a fresh eligible mark")
            quantity, prior = decimal(position["quantity"]), decimal(position["prev_mark"])
            multiplier = decimal(position["multiplier"])
            if multiplier <= 0:
                raise DerivedError("contract multiplier must be strictly positive")
            timestamp, mark = marks[symbol]
            pnl = quantity * (mark - prior) * multiplier
            value = quantity * mark * multiplier
            total += pnl
            rows.append(
                {
                    "symbol": symbol,
                    "quantity": floating(quantity),
                    "prev_mark": floating(prior),
                    "multiplier": floating(multiplier),
                    "mark": floating(mark),
                    "mark_ts": timestamp,
                    "market_value": floating(value),
                    "pnl": floating(pnl),
                    "dt": day,
                }
            )
    return pd.DataFrame(rows), floating(total)


def historical_risk(
    history: Sequence[dict[str, Any]], levels: Sequence[str], minimum: int
) -> tuple[list[dict[str, Any]], int]:
    if minimum < 2 or not levels:
        raise DerivedError("risk requires at least two samples and explicit confidence levels")
    daily: dict[date, list[Decimal]] = {}
    seen = set()
    for row in history:
        key = (row["dt"], row["symbol"])
        if (
            key in seen
            or type(row["dt"]) is not date
            or not isinstance(row["symbol"], str)
            or not row["symbol"]
        ):
            raise DerivedError("history has duplicate instrument/day keys or invalid dates")
        seen.add(key)
        daily.setdefault(row["dt"], []).append(decimal(row["pnl"]))
    if len(daily) < minimum:
        raise DerivedError("insufficient explicitly observed daily P&L samples")
    with localcontext() as context:
        context.prec = 50
        losses = sorted([-sum(sorted(daily[day]), Decimal(0)) for day in sorted(daily)])
        size = len(losses)
        results = []
        for level in levels:
            confidence = decimal(level)
            if not 0 < confidence < 1 or int(confidence.as_tuple().exponent) < -12:
                raise DerivedError("confidence must be inside (0,1) with at most 12 decimal places")
            rank = int((confidence * size).to_integral_value(rounding=ROUND_CEILING)) - 1
            tail_mass = Decimal(size) * (1 - confidence)
            whole = int(tail_mass.to_integral_value(rounding=ROUND_FLOOR))
            fraction = tail_mass - whole
            worst = list(reversed(losses))
            numerator = sum(worst[:whole], Decimal(0))
            if fraction:
                numerator += fraction * worst[whole]
            results.append(
                {
                    "confidence": float(confidence),
                    "var": floating(losses[rank]),
                    "expected_shortfall": floating(numerator / tail_mass),
                    "observations": size,
                    "effective_tail_observations": floating(tail_mass),
                }
            )
    return results, size


class PinnedInput(Model):
    dataset: Name
    partition: date
    snapshot_id: Identity
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    contract_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    contract_id: Name
    contract_version: int = Field(ge=1)
    source_revision: Identity
    published_at: datetime

    @field_validator("published_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("publication cutoff must be timezone aware")
        return value.astimezone(UTC)


class DerivedInputPlan(Model):
    schema_version: Literal[1]
    algorithm_version: Literal["derived-v2"]
    model: Literal["frozen_position_price_pnl", "historical_book_pnl_empirical"]
    run_date: date
    mode: Literal["as_known", "restatement"]
    knowledge_cutoff: datetime
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    lookback_days: int | None = Field(ge=1, le=3660)
    inputs: tuple[PinnedInput, ...] = Field(min_length=1, max_length=3662)

    @field_validator("knowledge_cutoff")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        return PinnedInput.aware(value)

    @model_validator(mode="after")
    def unique_inputs(self) -> DerivedInputPlan:
        keys = [(item.dataset, item.partition) for item in self.inputs]
        if len(set(keys)) != len(keys):
            raise ValueError("replay input partitions must be unique")
        return self


def read_replay_plan(env: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    environment = os.environ if env is None else env
    raw = environment.get("RP_DERIVED_INPUT_PLAN", "")
    uri = environment.get("RP_DERIVED_INPUT_PLAN_URI", "")
    if raw and uri:
        raise ConfigurationError("choose one replay plan source")
    if not raw and not uri:
        return None
    try:
        if uri:
            root = (
                environment.get("RP_LOCAL_ROOT") or environment.get("RP_STORAGE_URI", "")
            ).rstrip("/")
            if (
                not root
                or not uri.startswith(root + "/")
                or not re.fullmatch(
                    r"artifacts/[A-Za-z0-9_.-]+/[0-9a-f]{64}/input-plan\.json", uri[len(root) + 1 :]
                )
            ):
                raise ValueError
            raw = json.dumps(storage.read_bounded_json(uri))
        if len(raw) > 4_000_000:
            raise ValueError
        parsed = DerivedInputPlan.model_validate_json(raw)
        result = parsed.model_dump(mode="json")
        result["knowledge_cutoff"] = parsed.knowledge_cutoff.isoformat()
        return result
    except Exception:
        raise ConfigurationError("invalid or unavailable derived input plan") from None


class DerivedRun:
    def __init__(
        self, ctx: JobContext, policy: DerivedPolicy, model: str, *, lookback: int | None = None
    ) -> None:
        self.ctx, self.policy, self.model = ctx, policy, model
        self.replay = read_replay_plan()
        self.mode = os.environ.get("RP_DERIVED_MODE") or (
            self.replay["mode"] if self.replay else "as_known"
        )
        if self.mode not in {"as_known", "restatement"}:
            raise ConfigurationError("derived mode must be as_known or restatement")
        raw_cutoff = os.environ.get("RP_DERIVED_KNOWN_AT")
        if self.replay:
            raw_cutoff = raw_cutoff or self.replay.get("knowledge_cutoff")
        if self.mode == "restatement" and not raw_cutoff:
            raise ConfigurationError("restatement requires an explicit knowledge cutoff")
        try:
            self.cutoff = (
                datetime.fromisoformat(raw_cutoff) if raw_cutoff else policy.cutoff(ctx.run_date)
            )
            if self.cutoff.tzinfo is None or self.cutoff.utcoffset() is None:
                raise ValueError
            self.cutoff = self.cutoff.astimezone(UTC)
            if self.mode == "as_known" and self.cutoff > policy.cutoff(ctx.run_date):
                raise ValueError
            if self.cutoff > datetime.now(UTC):
                raise ValueError
        except ValueError:
            raise ConfigurationError("invalid or future derived knowledge cutoff") from None
        self.policy_hash = hashlib.sha256(
            canonical_json(policy.model_dump(mode="json"))
        ).hexdigest()
        self.request = {
            "schema_version": 1,
            "algorithm_version": ALGORITHM_VERSION,
            "model": model,
            "run_date": ctx.run_date.isoformat(),
            "mode": self.mode,
            "knowledge_cutoff": self.cutoff.isoformat(),
            "policy_hash": self.policy_hash,
            "lookback_days": lookback,
        }
        if self.replay and any(
            self.replay.get(key) != value for key, value in self.request.items()
        ):
            raise DerivedError("replay plan does not match the model, policy or run request")
        self.inputs: list[dict[str, Any]] = []
        self.used: set[tuple[str, str]] = set()
        self.client = DataClient.from_env()

    def prepare(self, dataset: str) -> JobResult | None:
        prefix = storage.derived_prefix(dataset, self.ctx.run_date)
        signature = hashlib.sha256(
            canonical_json(self.request | {"replay": self.replay})
        ).hexdigest()
        self.request_signature = signature
        self.prefix = prefix
        if storage.is_complete(prefix):
            previous = storage.read_json(prefix + "/_SUCCESS")
            if not self.ctx.force and previous.get("request_signature") != signature:
                raise DerivedError(
                    "published output has a different request; use a reviewed forced replay"
                )
            if self.ctx.force and not previous.get("archive_prefix"):
                raise DerivedError("archive legacy results before migrating their numerical model")
        if skip_if_complete(self.ctx, prefix):
            return JobResult(prefix, 0, {"skipped": True}, expected_artifacts=DERIVED_ARTIFACTS)
        return None

    def partition(
        self, dataset: str, day: date, *, positions: bool = False
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        key = (dataset, day.isoformat())
        if key in self.used:
            raise DerivedError("duplicate input partition in a derived run")
        cutoff = self.cutoff
        if positions and self.mode == "as_known":
            cutoff = min(cutoff, self.policy.cutoff(self.ctx.run_date, positions=True))
        selected = None
        if self.replay:
            matches = [
                item
                for item in self.replay["inputs"]
                if (item.get("dataset"), item.get("partition")) == key
            ]
            if len(matches) != 1:
                raise DerivedError("replay plan must identify every required input exactly once")
            selected = matches[0]
        table, evidence = self.client.read_partition(
            dataset, day, snapshot=selected["snapshot_id"] if selected else None, as_of=cutoff
        )
        publication = evidence["contract_validation"]["publication"]
        identity = {
            "dataset": dataset,
            "partition": day.isoformat(),
            **{
                name: publication[name]
                for name in (
                    "snapshot_id",
                    "checksum",
                    "contract_hash",
                    "contract_id",
                    "contract_version",
                    "source_revision",
                    "published_at",
                )
            },
        }
        if selected is not None and selected != identity:
            raise DerivedError("replay snapshot identity or content differs from the recorded plan")
        self.inputs.append(identity)
        self.used.add(key)
        return table.to_pylist(), evidence

    def require_units(
        self, dataset: str, columns: Sequence[str], *, unit: str | None = None
    ) -> None:
        mapping = self.client.describe(dataset)
        if any(
            name not in mapping.columns
            or mapping.columns[name].unit != (unit or self.policy.currency)
            for name in columns
        ):
            raise DerivedError(
                "monetary input columns do not match the declared valuation currency"
            )

    def finish(self, frame: pd.DataFrame, report: dict[str, Any]) -> JobResult:
        if self.replay and len(self.inputs) != len(self.replay["inputs"]):
            raise DerivedError("replay plan contains unused inputs")
        plan = self.request | {
            "inputs": sorted(self.inputs, key=lambda row: (row["dataset"], row["partition"]))
        }
        digest = hashlib.sha256(canonical_json(plan)).hexdigest()
        archive = storage.artifact_prefix(self.ctx.name, digest)
        report = {
            "schema_version": 1,
            "algorithm_version": ALGORITHM_VERSION,
            "model": self.model,
            "input_plan_digest": digest,
            "currency": self.policy.currency,
            "absolute_tolerance": ABS_TOLERANCE,
            "relative_tolerance": REL_TOLERANCE,
            **report,
        }
        storage.write_parquet(frame, self.prefix)
        storage.write_json(self.prefix + "/input-plan.json", plan)
        storage.write_json(self.prefix + "/policy.json", self.policy.model_dump(mode="json"))
        storage.write_json(self.prefix + "/validation.json", report)
        storage.require_artifacts(storage.artifact_manifest(self.prefix), DERIVED_ARTIFACTS)
        storage.copy_artifacts(self.prefix, archive)
        return JobResult(
            self.prefix,
            len(frame),
            {
                "request_signature": self.request_signature,
                "input_plan_digest": digest,
                "archive_prefix": archive,
                "model": self.model,
                **report,
            },
            archive_prefix=archive,
            expected_artifacts=DERIVED_ARTIFACTS,
        )
