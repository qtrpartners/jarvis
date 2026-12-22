# Derived-job validation

P5.4 is implemented locally for algorithm `derived-v2`. All market rows are read
from approved database connections through the P5.3 publication contract. Object
storage holds results and replay metadata; it is not a market-data input source.
The implementation and synthetic fixtures establish the declared calculations,
not approval for a particular trading book or regulatory capital use.

## Models and numerical conventions

`build_pnl` implements `frozen_position_price_pnl`: for each instrument,
`pnl = quantity * (mark - prev_mark) * multiplier`, and signed market value is
`quantity * mark * multiplier`. The book is the previous UTC calendar partition,
known by the valuation day's configured position cutoff. Each instrument needs an
explicit positive multiplier, position units and prices in the policy currency.
The latest mark on the valuation day at or before the valuation clock must be
within the configured age bound. Missing/stale marks, duplicate positions or
marks, nonfinite numbers and incompatible units fail publication. Shorts and
negative prices are supported. There is no inferred multiplier, missing-price
fill, trade accounting, fee, FX or corporate-action adjustment. Those require a
separate approved model and versioned inputs.

`run_var` implements `historical_book_pnl_empirical`: it sums the observed book's
instrument P&L by day and defines loss as negative P&L. It does not revalue today's
book under historical risk-factor moves. For N ascending losses and confidence
alpha, VaR is loss number `ceil(alpha*N)` (one based). ES averages exactly the
worst `N*(1-alpha)` observations, weighting the boundary observation fractionally.
This handles ties without averaging every observation at the quantile. Estimates
retain their sign, including negative risk estimates for an all-gain sample.
See NumPy's [inverted-CDF convention](https://numpy.org/doc/stable/reference/generated/numpy.quantile.html)
and Acerbi and Tasche's [expected-shortfall formulation](https://arxiv.org/abs/cond-mat/0105191).

The default lookback is 500 UTC calendar partitions ending on the run date. Every
day needs a verified publication, including explicitly empty days. Empty days are
reported and excluded from the sample; they are not inferred zero P&L. Thus the
horizon is one observed P&L period, not necessarily one calendar day. The policy
requires at least 60 observed days by default and limits aggregate input rows.
Neither 60 observations nor a small effective tail count establishes statistical
adequacy: the risk owner must approve the sample, calendar, estimator and use.
There is no confidence-interval or backtesting qualification implied here.

Numerical kernels use Decimal precision 50 after canonical decimal conversion of
source values. Outputs use float64 with absolute tolerance `1e-8` or relative
`1e-12`, whichever is larger. This bounds output conversion error; it cannot
recover precision already lost in source float64 prices. Inputs outside the
model's absolute `1e100` ceiling fail. Golden fixtures cover long/short positions,
negative prices, multipliers, cancellation, tied losses and fractional tails.
Independent NumPy quantile and rational CDF-integral checks verify the estimators.

## Policy and knowledge time

The versioned example is [policy.v1.json](../config/derived-jobs/policy.v1.json).
Set `RP_DERIVED_POLICY` to its compact JSON (no credentials). Production requires
an explicit policy. Defaults are USD, valuation at `23:59:59.999999` UTC,
positions known at `00:00:00` UTC, marks at most 3600 seconds old, and confidence
levels 0.95 and 0.99. These are calendar conventions, not an exchange calendar.
Select and review a different policy before using a different market or book.

In default `RP_DERIVED_MODE=as_known`, the knowledge cutoff is the valuation
clock, or an earlier aware `RP_DERIVED_KNOWN_AT` timestamp. The position cutoff
is the earlier of that time and the configured position clock. The database
selects the latest publication no later than the cutoff and verifies its complete
retained snapshot. Publication time and maximum ingestion time must both be no
later than the cutoff; source-event bounds and calendar membership still apply.
Equal latest publication times fail as ambiguous. A future knowledge cutoff is
rejected.

This is publication-time selection, not a general bitemporal query system.
It relies on truthful publication/ingestion clocks, immutable retained rows and
source audit controls that prevent backdating. Partitions are read in separate
transactions; their pinned identities make the selected set explicit, but do not
promise a single database-wide transaction across the whole risk window.

## Outputs, corrections and exact replay

Successful runs publish Parquet, `input-plan.json`, `policy.json`,
`validation.json` and a checked `_SUCCESS` marker. The plan records algorithm,
model, policy hash, date, knowledge cutoff, mode, lookback and every input's
snapshot, content checksum, contract hash/version, revision and publication time.
The report records model assumptions, sample counts, tolerance and estimator
conventions. Runtime observations remain in the success receipt rather than the
deterministic artifact payloads.

A content-addressed copy lives under
`artifacts/<job>/<input-plan-sha256>/`. Its marker is published only after all
inputs and artifact hashes pass. Existing archive bytes must match on replay;
they are never silently replaced. Exact byte replay requires the same locked
runtime and serialization dependencies. Runtime upgrades need deliberate
qualification; changing the calculation requires a new algorithm version.

1. Preserve the original archive and its source snapshots through the required
   retention period. A normal cached run verifies its published artifact hashes.
2. For a correction, the upstream database producer publishes a new immutable
   snapshot. Set `RP_DERIVED_MODE=restatement` and an explicit aware
   `RP_DERIVED_KNOWN_AT` cutoff after that publication. Use the job's `--force`
   option to produce a reviewed restatement. A differing request cannot silently
   reuse an existing success marker. Original archives remain available.
3. To replay an original, set `RP_DERIVED_INPUT_PLAN_URI` to its archived
   `input-plan.json`, restore the matching policy and locked runtime, and run the
   same date with `--force`. The URI must be within the current
   `RP_LOCAL_ROOT`/`RP_STORAGE_URI` artifact root with the exact archive layout.
   The job rereads market rows from pinned database snapshots and verifies every
   recorded identity. Missing, changed or extra inputs fail. A strict inline
   `RP_DERIVED_INPUT_PLAN` is supported for small plans; use the URI for large
   windows to avoid deployment environment-size limits. Do not set both.
4. Review downstream consequences and rebuild affected derived database
   publications through their own producer contract. These jobs do not write
   derived market rows back into databases automatically.

`RP_VAR_LOOKBACK_DAYS` can change the explicit calendar window (1–3660 days).
Replay requires the recorded lookback and policy. Never repair plan checksums or
input identities to make a replay pass.

The scheduler must serialize writers for a given job/date. Archive staging and
latest-output replacement do not implement distributed compare-and-swap or a
cross-object transaction. Failed runs publish no new success marker; staged
objects can resume only under the [backfill recovery contract](backfills.md),
with matching complete objects and no other active writer. Durable object retention,
access controls and source snapshot recovery remain deployment requirements.

## Migration and acceptance

Use [positions.v2.json](../config/data-contracts/positions.v2.json) and
[daily_pnl.v2.json](../config/data-contracts/daily_pnl.v2.json) with reviewed mapping
revisions. V2 declares USD monetary units, position units and explicit contract
multipliers. V1 files remain unchanged. Reconcile actual currency, instrument
multipliers, position dates and publication clocks with the source owner; do not
assign a multiplier or unit merely to satisfy validation. Contract changes also
require the incremental-state migration described in the contract guide.

The former derived outputs did not carry this model's replay plan. Preserve their
artifacts and receipts in a separately identified, access-controlled legacy
archive, then move the legacy latest prefix out of the new publication path
before running v2. Forced overwrite of an unarchived legacy success is refused.
Validate totals and downstream consumers before switching schedules.

Local SQLite and real PostgreSQL tests cover as-known selection, later
corrections, restatement, retained-source replay, byte identity, unit/identity
mismatches and failure to publish invalid results. Complete source-owner and
risk-owner model review, representative-volume checks, cloud artifact retention
and restore acceptance before production promotion. P5.5 [named resource classes](resource-classes.md) is also implemented locally;
P5.6 governed analysis access and P5.7 [backfill exercises](backfills.md) are
also implemented locally; P5.8 research workflow is next.

## Local verification record — 2026-12-20

- Frozen offline dependency check: 353 packages.
- Full regression suite with disposable PostgreSQL 17: 401 passed, 2 skipped.
- Ruff lint: passed; formatting of the affected Python files: passed.
- `mypy jobs ctl`: passed (41 source files).
- Offline source distribution and wheel build: passed.

The whole-repository formatter also reports four unchanged baseline files
(`scripts/release_evidence.py`, `tests/test_architecture.py`,
`tests/test_jobs/test_staging_probe.py`, `tests/test_scripts/test_release_evidence.py`).
These were left outside this change. No release image was rebuilt or deployed,
and this record is local verification rather than production qualification.
