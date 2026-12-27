# Point-in-time research safeguards

JPR-023 extends the existing approved-database publication boundary. Data readers
still use the governed SQLite/PostgreSQL adapters, complete contracted snapshots,
read-only roles and query auditing. There is no vendor, market-file or current-data
fallback. Calendar and corporate-action semantics are source-owner declarations;
test fixtures do not approve a real feed or exchange calendar.

## Version and knowledge selection

`prepare` selects the latest complete publication **published by the knowledge
cutoff**, even when its current-version flag is false. It records snapshot ID,
source revision, checksum, contract hash, mapping hash and publication timestamp.
Tied/ambiguous publications, missing snapshots, changed bytes and mismatched
revision selections fail closed. An explicit selection can retain an older
correction; revision strings are opaque identities, never sorted as versions.

```python
from jobs.common.research.api import prepare

request = prepare(
    project, trading_date,
    image_digest=accepted_digest,
    known_at=decision_instant,  # timezone-aware
    selections={"prices": {
        "snapshot_id": "approved_snapshot_id",
        "source_revision": "approved_source_revision",
    }},
)
```

The CLI exposes `--known-at`, `--mode as_known|restatement` and a bounded
`--input-versions` JSON mapping with the same two explicit identities per role.
Later corrections require an explicitly labelled restatement. An as-known request
cannot claim knowledge after its approved decision-session close or after now.
Restatement does not authorize future effective actions beyond the historical
study horizon. Reproduction must retain the original approved policy/configuration;
a changed policy hash or timezone-data version requires reconciliation.

## Source-owned calendars and time zones

Put the reviewed policy under `RP_ANALYSIS_CONFIG.temporal_policy`; the
[example](../config/point-in-time/policy.example.json) and
[JSON schema](../schemas/point-in-time-policy.v1.json) define its shape. The
existing approved mapping, catalog owner/calendar and dataset grants must agree.
The example is synthetic and requires binding to real reviewed source contracts.

Each calendar is a contracted database publication with explicit open **and closed**
dates, an immutable source version, timezone, session bounds and trading-date
convention. Missing coverage is an error, not an inferred holiday. Early closes,
overnight sessions and prior-session lookup use those rows rather than weekday
arithmetic or the UTC date of an observation. Prices require an explicit date
partition for their trading date. A source declares whether its opening occurs on
the previous local date and whether its closing occurs on the following local date.

Calendar information used by as-known research must itself have been published
before the relevant session opened. Requests pin the calendar publication and
resolved sessions; the worker independently revalidates both against the approved
policy and saved source rows. Changing a request's session or calendar cutoff
cannot bypass the checks. Research input roles and session offsets must also match
the committed project.

Timezone conversion reads the explicitly pinned `tzdata==2026.4` wheel, avoiding
host timezone-database drift. `localize` rejects nonexistent DST wall times and
requires an explicit fold for ambiguous times. Aware instants are normalized to UTC;
source timezone/local-date semantics remain recorded in the request. See Python's
[ZoneInfo contract](https://docs.python.org/3.12/library/zoneinfo.html). The synthetic
fixture includes an Eastern-time holiday/early-close pattern; the
[exchange calendar](https://www.nyse.com/trade/hours-calendars) is context, not an
assertion that the fixture is a licensed, source-approved calendar.

Projects may use `session_offset` instead of `day_offset` in an input declaration:

```toml
[[inputs]]
role = "universe"
dataset = "approved_membership"
session_offset = -1

[[inputs]]
role = "prices"
dataset = "approved_prices"
session_offset = 0
universe_role = "universe"
```

These offsets refer to source-declared open sessions, including holiday gaps.
A role cannot specify both kinds of offset. The calendar publication is added as
an explicit input pin; it cannot be replaced by a project-supplied role.

## Historical membership and corporate actions

Membership sources declare permanent instrument identities and effective
`[valid_from, valid_until)` intervals. Snapshots must be known at the associated
session's open and belong to that session or its preceding open session. Overlap,
empty/ambiguous membership, stale/current-only snapshots and observations outside
the historical population are rejected. Distinct observation sessions need distinct
universe roles; an earlier population cannot silently serve a later session.
The context exposes the explicitly selected historical population, retaining a
then-eligible instrument that was subsequently delisted. Ticker changes use the
permanent identity. Selection time, count and a canonical membership hash are saved.

Corporate-action publications bind action IDs/versions, permanent identities,
announcement/effective times and explicit source terms. Split ratios mean
**new shares per old share**. Cash terms are explicitly **USD per share at the
effective instant**. Supported events are splits/reverse splits, cash dividends,
symbol changes and cash delistings with an explicit payout, including explicit zero.
Missing terms, unsupported events/currencies, ambiguous versions and simultaneous
terms without an upstream combined contract fail closed. No payout is guessed.

`context.split_adjusted(role, price_column)` derives a new split-adjusted column
from the pinned **unadjusted** observation and explicitly designated action role.
The source must whitelist the adjustable USD price column. Future effective events
are not applied early; unknown announcements and a horizon beyond the decision
session are rejected. Vendor/current-adjusted series without a qualified upstream
audit contract are rejected. Dividends are cash entitlements, not an invented
retrospective price adjustment.

`context.roll_holdings(holdings, start=..., end=...)` applies the pinned split/cash/
symbol/delisting terms in effective-time order, preserving permanent identity and
capping the horizon at the request's decision session. Its research quantities
are unrounded and do not model settlement, taxes, fees or FX. The context records
which maintained temporal operations were used.

## Publication, compatibility and qualification

The request binds the policy hash, frozen timezone-data version, calendar snapshot
and session metadata. The run manifest adds validation evidence for membership,
corporate-action identity and maintained operations. It must match the request's
policy/timezone identity. The harness writes and verifies the same immutable
manifest/artifact boundary as existing research runs.

Existing schema-v1 UTC projects and saved manifests remain readable; their UTC
restriction remains when no temporal policy is configured. A configured temporal
policy requires the explicit new plan and cannot silently fall back to legacy
semantics. Preview, Jupyter, Marimo and detached batch invoke the same maintained
function and validation path. This is validation of declared inputs and helper
operations for trusted research code, not proof that arbitrary Python strategies
are free of causal errors or a security sandbox.

Tests use owned synthetic database publications, including corrected historical
prices, a later current-only membership snapshot, a symbol change, a split, cash
income, a future effective delisting and explicit calendar closures. They exercise
real SQLite and a read-only PostgreSQL role, both notebook formats and detached
harness publication. Negative tests reject future observations, closed/early-close
violations, wrong revisions/environment/policy, ambiguous/overlapping identities,
missing action terms and tampered sessions before the study function is imported.
Real exchange/source-owner approval and integrated provider/production acceptance
remain separate gates in REX-008/P8.8.

## Frozen pilot and subsequent rollout

The five pilot checks remain December 28–31 and January 4 at 10:00 AM Eastern on
this Mac. Its existing LaunchAgent, pinned runner files, image and review process
remain frozen. No test here counts as a pilot day or human review.

A separate hourly local watcher validates the frozen packet after the actual
observation dates. Once all five real days qualify, it queues this same conversation
to obtain Joshua Myers's exact-bundle operating/research acceptance and then finish
the already requested shared-runtime rollout. It never writes acceptance or deploys
by itself. Rollout still requires current source/CI, exact image/signature and
configuration identities, migration compatibility and normal protected staging
approval. The Mac must remain available with its existing IAP/Codex access.
