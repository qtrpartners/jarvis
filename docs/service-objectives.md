# Service objectives and error budgets

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P6.1 defines the initial operating policy. These are engineering targets for the
GCP production service, not a claim that the new database/research paths have
already met them. The versioned source is
[`service-objectives.v1.json`](../config/operations/service-objectives.v1.json).
AWS/Azure and development/staging use the same definitions for qualification;
their observations never count as production evidence.

The policy follows the production template's
[observability guidance](https://github.com/joshuamyers22/production-project-template/blob/main/docs/OBSERVABILITY_AND_IMPROVEMENT.md):
start with user outcomes, retain query identity and coverage limitations, and
choose reliability work from measured impact. P6.2 exports the missing signals;
P6.3 implements dashboards and alert delivery. P6.2's
[metric-export implementation](platform-metrics.md) is now available locally;
host/image rollout and cloud delivery qualification remain pending. This policy
does not imply live metric coverage or alert delivery.

## Measurement contract

Use a rolling **30 × 24-hour UTC window**, start-inclusive/end-exclusive. Evaluate
each dataset, DAG, consumer and service stream independently; a healthy high-volume
stream cannot dilute a low-volume failure. Use event/source/publication timestamps
for freshness and monotonic elapsed time inside a process. Across processes,
record UTC clock uncertainty; an untrusted clock or missing source timestamp makes
the observation unknown. Never clamp a negative clock delta into a healthy result.

The denominator comes from the declared timetable or expected minute slots,
not from successful log messages. A missed dispatch, paused DAG, rejected
admission, timeout, unavailable dependency or missing result still counts.
Retries are attempts of one scheduled obligation, and cannot add denominator
entries or reset the deadline. Corrected/restated versions retain the original
miss; subsequent successful repair is separate recovery evidence.

All scheduled and minute observations must be accounted for as good, bad or
unknown. Unknown evidence consumes budget conservatively and blocks an affirmative
health statement. Zero incident/drill events mean `no_events`, not evidence of
working detection/recovery. In-flight episodes that have already crossed a
deadline count as bad before they finish. Episodes unresolved at window start
remain eligible, so long-running incidents cannot disappear from the report.

Planned maintenance, upstream database failures, release migrations and quota
exhaustion count against user-facing objectives. Classify causes separately to
assign remediation. There is no retroactive maintenance exclusion. A stream can
be decommissioned only by a reviewed policy change before the affected window;
preserve reports under the earlier version. Backfills, ad hoc research runs and
synthetic checks have separate identities and cannot inflate scheduled success.

## Scheduled data and job completion

Production uses `RP_TIMEZONE=UTC`. A timezone, cadence, scope or calendar change
requires a policy review alongside the DAG/configuration change. The timetable
release is Airflow's **`data_interval_end`**, not the date string `{{ ds }}`.
This matters for `nightly_risk`: a Monday release can process the preceding
Friday logical date. Do not pretend its deadline was Saturday morning.

| Dataset / DAG | Timetable release (UTC) | Valid publication deadline | Freshness target |
| --- | --- | --- | --- |
| `ohlcv_hourly` / `hourly_ohlcv` | Daily 01:30 | Release + 1 hour (02:30) | 99% of expected partitions |
| `daily_pnl` / `daily_pnl` | Daily 03:00 | Release + 1 hour (04:00) | 99% of expected partitions |
| `var` / `nightly_risk` | Monday–Friday 05:00 | Release + 2 hours (07:00) | 99% of expected partitions |

An obligation belongs to the reporting window containing its timetable release.
If its deadline lies beyond the window close, wait for the deadline before
classifying it; report it as unknown while pending. Generate a finalized report
within one day of window close. Source publication needs to exist early enough
for these end-to-end deadlines; the data owner must approve that upstream
dependency contract before activation.

A good publication has the correct logical partition, approved database input
snapshots, contract/model validation, complete expected artifact inventory and
valid `_SUCCESS`/lineage checks. The release deadline includes dependency waiting,
queueing, admission, retries, computation, publication and downstream verification.
An old marker from another request or a rejected/quarantined candidate is not good.
Raw and derived market inputs always come from approved database connections;
vendor or market-file fallback cannot repair an SLO miss.

The independent **scheduled completion objective is 99% within six hours of
release**, per DAG. Good completion requires a terminal successful workflow and
verified publication for that obligation; a late-but-correct result may pass
completion while still failing freshness. The six-hour bound is an outcome
deadline, not a change to the approved worker execution limits. An incorrect or
missing completion marker behind any success claim violates the **100%
publication-integrity guardrail**, including manual and research jobs. Audit
Airflow success claims and worker/publication receipts against each other.

## Database consumer and control plane

| Objective | Good observation and clock | Target |
| --- | --- | --- |
| Feed freshness | Every eligible minute has a verified recent source frontier and a completed consumer poll; committed publications are applied within 120 seconds of their database availability | 99% of minute slots per approved consumer |
| Feed detection | Independently observed disconnect, stale source frontier, stuck checkpoint, unresolved sequence gap or sustained lag produces an incident signal within 120 seconds of onset | 100% of incident/drill episodes |
| Gap recovery | The durable checkpoint and expected entity state reconcile to the declared source frontier within 1,800 seconds of accumulated source-available time after gap detection | 99% of gap episodes |
| Control availability | In each minute, a private probe completes within 5 seconds; the Airflow API responds, metadata SQL check succeeds and scheduler heartbeat is no more than 60 seconds old | 99.5% of 43,200 minute slots |

Consumer `primary` is the initial logical scope in the policy. Map it to exactly
one approved deployed consumer in the operating record. Every additional enabled
consumer needs a separate policy stream before activation, with the same per-stream
targets. An infrastructure-only empty fixture is not market-consumer evidence.

Freshness is about the source's publication frontier and the applied checkpoint,
not simply the age of the last trade. A healthy idle source with a recent verified
frontier and a caught-up checkpoint can be good. An old event is not a failure
merely because the market is idle; an unreachable or stale frontier is not healthy
merely because there are no rows. The existing `event_lag_seconds` and consumer
health command alone are insufficient to establish this SLI. P6.2 must retain
publication-to-commit timing, last successful poll, frontier age and independent
checkpoint/gap observations without logging market rows.

Gap recovery's conditional clock pauses only for independently evidenced source
unavailability; it includes consumer admission/queueing and processing while the
approved database is available. Retain both conditional and total wall time plus
pause intervals. Source outages still fail end-to-end feed freshness, detection
and affected scheduled-data objectives. A gap that cannot be reconciled within
retained source history is a failed recovery; stop the consumer and follow the
checkpoint restore/replay runbook. Never silently skip sequences to regain green.

Control probes run continuously, including maintenance. An API response alone
does not establish a functioning scheduler. Missing private probes are unknown
and consume budget; an on-demand notebook host being stopped does not affect the
control-plane denominator. P6.4 synthetic canaries remain a separate acceptance
item and cannot replace the user-facing measurements above.

## Recovery and zero-budget guardrails

| Concern | Target and measurement boundary | Owner role / procedure |
| --- | --- | --- |
| Airflow metadata RPO | ≤ 300 seconds of acknowledged metadata loss, established from the recovered durable point and the failure reference time | Recovery operator / [Cloud SQL](cloud-sql.md) |
| Airflow metadata RTO | ≤ 7,200 seconds from observed service loss to validated metadata, control-plane cutover and functioning scheduling | Recovery operator / [recovery drills](recovery-drills.md) |
| Published-data recovery | ≤ 7,200 seconds from detected loss/corruption to restored inventory, validated manifests and successful required reads; **zero acknowledged published partitions/artifacts lost** | Recovery operator and data owner / [recovery drills](recovery-drills.md), [backfills](backfills.md) |
| Compatible rollback | ≤ 900 seconds from authorized rollback request to the previous compatible digest with health, metadata compatibility and output checks passing | Release owner / [transactional deployment](transactional-deployments.md) |
| Critical-page acknowledgement | ≤ 600 seconds from first critical signal to an explicit operator acknowledgement and incident ownership | Platform on-call / escalation below |
| Research provenance | Every designated successful published result has resolvable code/image/lock/parameters/seeds, immutable database input identities and validated output references | Research owner / [research workflow](research-workflow.md) |
| Research cost attribution | Every remote notebook/research allocation has reviewed actor, project, environment and named-class attribution before admission | Research owner / [resource classes](resource-classes.md) |

Each listed event-based target has zero error allowance: one miss fails its
guardrail and requires incident review. These engineering recovery/latency bounds
are not assertions that every miss implies corrupted data. Retain each individual
incident and drill result; an average recovery duration cannot hide a failed one.
Recovery intervals span multiple reporting windows if necessary. A drill with an
unfinished recovery at its deadline is already a failure.

The existing PITR benchmark times **clone request through SQL/Airflow validation**.
That remains useful component evidence. It does not independently prove the
broader incident-to-cutover RTO defined here. Similarly, fixture canaries do not
prove recovery of a real retained research result. Track acknowledgement age,
durable recoverability and user-facing restoration separately. Upstream market
databases need separately approved retention/RPO/RTO contracts from their owners;
Airflow metadata PITR says nothing about market-data durability.

## Error budgets and release decisions

For each stream, `allowed_bad = eligible × (1 − target)` and
`spent = bad + unknown`. Preserve fractional event allowances and do not round
them up. For a daily stream with 30 releases, 99% permits **0.3 misses**: a single
miss exhausts the budget. Risk weekdays usually produce only 20–22 obligations,
so one miss also exhausts that stream's budget. Control availability permits
**216 bad/unknown minutes** over 30 days; feed freshness permits **432 minutes**.
Budgets never transfer between streams, services, environments or windows.

| State | Required operating decision |
| --- | --- |
| Under 50% spent, complete current evidence | Normal release review; retain all existing CI, staging and approval gates |
| 50% or more spent | Reliability-only changes for the affected dependency path; name an owner and remedial action by the next business day |
| Fully spent, negative remaining budget, or any zero-budget guardrail miss | Pause discretionary releases to the affected path; incident owner prioritizes repair, rollback or capacity/source-contract work |
| Unknown coverage or report older than 7 days | Treat health as unknown and restrict discretionary releases until evidence is restored |

A budget restriction does not prevent an incident fix or emergency security patch;
use the [release policy](release-policy.md), smallest reviewed scope, rollback plan
and post-change verification. An exception must record the incident/change ticket,
affected objective, impact, reason, expiry and approving release owner plus
platform/data owner. It cannot relabel a miss, waive a data-integrity check or
approve database bypass. Do not relax targets after an incident to erase debt.

Resume discretionary changes only after remediation is verified, unknown coverage
is resolved, the service is healthy for at least 24 hours, and the release and
service owners approve a documented recovery/exception plan. A still-exhausted
rolling budget requires an explicit time-bounded exception until old misses age
out. A new green report alone does not lift an existing incident freeze.

Critical integrity/recovery/deadline failures page the responsible role immediately;
the target acknowledgement is 10 minutes, with escalation to the platform owner
and backup responder at that limit. At 50% consumption create tracked reliability
work by the next business day. Live multi-window burn-rate alerts and their routing
belong to P6.3; until deployed the operations owner must review the scorecard daily
and after incidents/releases, with a weekly recorded reliability/cost review.

Role aliases are accountability assignments, not fictitious named people or tested
notification routes. Before production activation, the platform owner must map
platform on-call/backup, data product owner, recovery operator, release owner and
research owner to actual responders and verify delivery/acknowledgement. An
unassigned role is an incomplete operational gate.

## Operating review cadence

Use [P6.7 operating cadence](operating-cadence.md) for daily inspection, weekly
health/cost decisions, monthly dependency/access reviews, quarterly recovery and
annual threat/capacity review. The [private record](operating-review-record.md)
preserves current per-stream evidence and the exact 30-day acceptance window.
The seven-day policy review interval does not replace daily inspection or
incident/release review. No completed live review or alert receipt is prefilled.

## Offline review and evidence

The offline reviewer accepts reviewed aggregate counts and evidence references;
it does not scrape logs, export metrics, query a market source or change a release:

```sh
python -m jobs.common.service_objectives \
  --policy config/operations/service-objectives.v1.json \
  --measurements /path/to/reviewed-operational-measurements.json
```

Input shape (the empty list deliberately reports unknown for every stream):

```json
{
  "schema_version": 1,
  "policy_id": "service-objectives-v1",
  "environment": "prod",
  "window_start": "2026-11-21T00:00:00Z",
  "window_end": "2026-12-21T00:00:00Z",
  "generated_at": "2026-12-21T00:00:00Z",
  "observations": []
}
```

Each observation names `objective`, `stream`, integer `eligible`, `good` and
`unknown` counts, and a non-secret `evidence_reference` to the retained query or
incident/drill record. Known bad is `eligible − good − unknown`. No field is
inferred from missing observations. The tool checks complete scheduled/minute
denominators, duplicate/undeclared streams, timezone/window/future/staleness
constraints, exact fractional budgets and zero-tolerance breaches. It emits
per-stream state and `release_guidance`; restricted/unknown reviews exit 2.
Invalid contracts also exit 2 without exposing source values. Exit 0 means normal
review guidance, **never production authorization**. Non-production reports are
explicitly marked as exercises.

Aggregates require independent operator review of the source queries: the tool
cannot prove that a supplied good count corresponds to real users. Retain the
policy Git revision, report/window, environment, query versions, expected-schedule
inventory, cause classifications, incident IDs, actions/owners and exceptions in
the environment's approved operational evidence store for at least 90 days.
Include no credentials, market rows, proprietary notebook contents or unbounded
query/exception payloads. Corrected reports retain the earlier version and reason.

Activation requires the P5 source/model/network/identity gates plus P6.2 metrics,
P6.3 dashboards and tested alert routing, P6.4 canaries and the Phase 6 30-day
operating review. No live objective compliance is claimed by defining the policy
or passing synthetic budget tests.

Local verification: **32 focused policy tests** and **489 full-suite tests passed,
3 skipped**, with a disposable PostgreSQL service. Repository lint and the pinned
CI type-check set passed. The tests cover per-stream fractional budgets, exact
freeze/exhaustion boundaries, missing/unknown evidence, zero-budget violations,
complete timetable denominators, weekday risk releases and CLI failure behavior.
These are synthetic contract checks, not measured production SLO compliance.
