"""Hand-calculated P&L/risk fixtures plus independent numerical oracles."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import getcontext
from pathlib import Path

import numpy as np
import pytest

from jobs.common.derived import (
    ABS_TOLERANCE,
    REL_TOLERANCE,
    DerivedError,
    DerivedPolicy,
    historical_risk,
    marked_pnl,
)

FIXTURES = json.loads(Path("tests/fixtures/derived/golden.json").read_text())
DAY = date(2026, 12, 20)
CUTOFF = datetime(2026, 12, 20, 23, 59, 59, 999999, tzinfo=UTC)
MARK = datetime(2026, 12, 20, 23, tzinfo=UTC)


def pnl_inputs():
    fixture = FIXTURES["pnl"]
    positions = [row | {"dt": DAY - timedelta(days=1)} for row in fixture["positions"]]
    bars = [
        {"symbol": symbol, "ts": MARK, "close": price} for symbol, price in fixture["marks"].items()
    ]
    return positions, bars


def history(losses):
    return [
        {"dt": DAY - timedelta(days=len(losses) - i - 1), "symbol": "BOOK", "pnl": -loss}
        for i, loss in enumerate(losses)
    ]


def test_long_short_and_contract_multiplier_golden():
    positions, bars = pnl_inputs()
    frame, total = marked_pnl(positions, bars, DAY, CUTOFF, 3600)
    assert total == FIXTURES["pnl"]["total_pnl"]
    assert frame["symbol"].tolist() == ["FUT", "LONG", "SHORT"]
    for row in frame.to_dict("records"):
        for name, expected in FIXTURES["pnl"]["expected"][row["symbol"]].items():
            assert row[name] == pytest.approx(expected, abs=ABS_TOLERANCE, rel=REL_TOLERANCE)


@pytest.mark.parametrize("fixture", FIXTURES["risk"])
def test_empirical_risk_golden_and_numpy_quantile(fixture):
    rows, count = historical_risk(history(fixture["losses"]), [fixture["confidence"]], 2)
    result = rows[0]
    assert count == len(fixture["losses"])
    assert result["var"] == fixture["var"]
    assert result["expected_shortfall"] == pytest.approx(
        fixture["es"], abs=ABS_TOLERANCE, rel=REL_TOLERANCE
    )
    assert result["effective_tail_observations"] == fixture["tail_mass"]
    assert result["var"] == float(
        np.quantile(fixture["losses"], float(fixture["confidence"]), method="inverted_cdf")
    )


def test_decimal_cancellation_and_input_order_are_stable():
    rows = [
        {"dt": DAY, "symbol": "A", "pnl": 1e16},
        {"dt": DAY, "symbol": "B", "pnl": 1},
        {"dt": DAY, "symbol": "C", "pnl": -1e16},
        {"dt": DAY - timedelta(days=1), "symbol": "A", "pnl": -2},
    ]
    result, _ = historical_risk(rows, ["0.5"], 2)
    reversed_result, _ = historical_risk(list(reversed(rows)), ["0.5"], 2)
    assert result == reversed_result
    assert result[0]["var"] == -1 and result[0]["expected_shortfall"] == 2


def test_decimal_global_context_does_not_change_kernels():
    precision = getcontext().prec
    try:
        getcontext().prec = 6
        positions, bars = pnl_inputs()
        assert marked_pnl(positions, bars, DAY, CUTOFF, 3600)[1] == 111
        assert historical_risk(history([0, 10, 20, 100]), ["0.625"], 2)[0][0][
            "expected_shortfall"
        ] == pytest.approx(220 / 3)
    finally:
        getcontext().prec = precision


@pytest.mark.parametrize(
    "problem", ["missing", "stale", "future", "duplicate", "nan", "multiplier", "position_day"]
)
def test_invalid_pnl_inputs_fail(problem):
    positions, bars = pnl_inputs()
    if problem == "missing":
        bars.pop()
    if problem == "stale":
        bars[-1]["ts"] = MARK - timedelta(hours=2)
    if problem == "future":
        bars[-1]["ts"] = CUTOFF + timedelta(seconds=1)
    if problem == "duplicate":
        bars.append(bars[0])
    if problem == "nan":
        positions[0]["quantity"] = float("nan")
    if problem == "multiplier":
        positions[0]["multiplier"] = 0
    if problem == "position_day":
        positions[0]["dt"] = DAY
    with pytest.raises(DerivedError):
        marked_pnl(positions, bars, DAY, CUTOFF, 3600)


@pytest.mark.parametrize("problem", ["few", "duplicate", "nan", "invalid_level"])
def test_invalid_risk_inputs_fail(problem):
    rows = history([1, 2, 3, 4])
    levels, minimum = ["0.95"], 2
    if problem == "few":
        minimum = 5
    if problem == "duplicate":
        rows.append(rows[0])
    if problem == "nan":
        rows[0]["pnl"] = float("inf")
    if problem == "invalid_level":
        levels = ["1"]
    with pytest.raises(DerivedError):
        historical_risk(rows, levels, minimum)


def test_policy_confidence_and_clocks_validate():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        DerivedPolicy(confidence_levels=("0.99", "0.95"))
    with pytest.raises(ValidationError):
        DerivedPolicy(valuation_time_utc="12:00:00+01:00")


def test_empirical_es_against_independent_fractional_cdf_integral():
    from fractions import Fraction

    for size in (2, 3, 7, 60, 100):
        losses = sorted((i * 7) % 19 - 8 for i in range(size))
        for label in ("0.5", "0.625", "0.95", "0.99"):
            alpha = Fraction(label)
            numerator = Fraction(0)
            for index, loss in enumerate(losses, 1):
                left, right = Fraction(index - 1, size), Fraction(index, size)
                width = max(Fraction(0), right - max(left, alpha))
                numerator += loss * width
            expected = numerator / (1 - alpha)
            observed = historical_risk(history(losses), [label], 2)[0][0]
            assert observed["expected_shortfall"] == pytest.approx(
                float(expected), abs=ABS_TOLERANCE, rel=REL_TOLERANCE
            )
            assert observed["expected_shortfall"] >= observed["var"]


@pytest.mark.parametrize(
    "uri",
    [
        "/other/artifacts/build_pnl/" + "a" * 64 + "/input-plan.json",
        "/approved/artifacts/../build_pnl/" + "a" * 64 + "/input-plan.json",
        "/approved/artifacts/build_pnl/not-a-digest/input-plan.json",
        "https://example.invalid/input-plan.json",
    ],
)
def test_replay_uri_outside_archive_layout_is_rejected_before_io(uri, monkeypatch):
    from jobs.common import storage
    from jobs.common.data_access import ConfigurationError
    from jobs.common.derived import read_replay_plan

    def forbidden(*args):
        pytest.fail("unapproved replay URI reached storage")

    monkeypatch.setattr(storage, "read_bounded_json", forbidden)
    with pytest.raises(ConfigurationError):
        read_replay_plan({"RP_LOCAL_ROOT": "/approved", "RP_DERIVED_INPUT_PLAN_URI": uri})


def test_conflicting_replay_sources_fail():
    from jobs.common.data_access import ConfigurationError
    from jobs.common.derived import read_replay_plan

    with pytest.raises(ConfigurationError, match="choose one"):
        read_replay_plan({"RP_DERIVED_INPUT_PLAN": "{}", "RP_DERIVED_INPUT_PLAN_URI": "x"})
