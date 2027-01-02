# Measured research performance and efficiency

Status: required, planned; added 2027-01-01. Baseline: main `293f4e3`.
PERF-001–009 extend P12 / UX-009/010/011 and the existing research, Airflow,
runtime/admission and publication contracts. The [production plan](../PRODUCTION_PLAN.md)
owns completion; the [usability plan](usability-efficiency-project-plan.md) supplies
the broader workflow. This addition does not implement an optimization, establish
a benchmark result or promise a numerical speedup.

Integration amendment 2027-01-01: the required
[P13 connector/ingestion plan](connectors-ingestion-project-plan.md) supersedes the
earlier database-only target boundary with independently qualified direct vendor
and warehouse ingestion. PERF work uses its approved dataset/source/publication
contracts; current database-only implementation and historical evidence retain
their original scope. The required [ES/SS delivery plan](efficiency-security-project-plan.md)
adds concrete query/validation/deadline/Hub/SDK/cache/CI and security gates. Credit
overlapping foundations once and preserve each plan's explicit acceptance checks.

## Outcome, existing foundations and constraints

Reduce measured time to a useful result, peak memory, repeated work and idle
capacity while preserving exact source/input/runtime identities, current grants,
point-in-time correctness, durable results and explicit resource/cost bounds.
Users can adopt features independently; no team research process, minimum
participant count, methodology gate or new pilot duration is introduced.

Reuse what already exists: the data client has filtered/projected SQL, bounded
batch scans and PostgreSQL server-side cursors; managed query workers have scoped
connection reuse; incremental consumers have correction/checkpoint controls;
resource execution sets some native thread limits; and immutable result caching
and approved CPU/GPU profiles already have contracts. PERF work extends these
capabilities rather than duplicating them or adding a new platform by default.

Source evidence: [data client](../jobs/common/data_access/client.py),
[database adapters](../jobs/common/data_access/adapters.py),
[scoped connections](../jobs/common/data_access/connection_scope.py),
[incremental consumption](../jobs/common/data_access/incremental.py),
[resource controls](../jobs/common/resources.py),
[result cache](../jobs/common/research/result_cache.py) and
[current Airflow dispatch](../dags/_providers.py).

Platform/runtime coordinates. Research/data owns numerical/data equivalence and
query/derived-dataset semantics; developer experience/product owns sweep and
interactive result presentation; operations/release owns capacity, measurements,
native qualification and rollback; identity/security accepts changed boundaries.
Assign named implementers/reviewers before each implementation slice.

## Deliverables and technical qualification

All rows are required planned work. Establish the baseline and implement changes
justified by it. Where a technique is unsuitable for a declared workload, retain
the measured decision and supported limits rather than fabricate a gain or weaken
correctness. Existing implementation/evidence counts once.

| ID / dependencies | Accountable owner and deliverable | Required technical evidence |
|---|---|---|
| PERF-001 / PERF-009, existing Airflow dispatch/output verification and AF-002/006 | Runtime/scheduler: non-blocking remote job waiting with a qualified provider adapter and trigger/monitor lifecycle | Measure scheduler worker-slot occupancy, scheduler load and job latency against synchronous waiting. Preserve native job/attempt identity, timeout, retry, cancel, current authority and verified outputs through trigger/monitor failure or restart. Remote quotas/admission stay enforced; a released scheduler slot is not extra compute permission. |
| PERF-002 / PERF-009, current data/contract and research APIs | Research/data: end-to-end bounded streaming for eligible large-data consumers | Extend existing scans beyond convenience paths that collect all batches. Verify bounded memory/backpressure, cursor close/cancel, complete contract validation, exact snapshots and numerical equivalence over varied batch boundaries. Keep existing table APIs compatible and provide explicit limits for algorithms that still need materialization. |
| PERF-003 / PERF-009, source-owner native grants and query contracts | Data/database owner: representative query-plan regression fixtures and measured index/partition recommendations | Compare rows/bytes read and latency for date/symbol/snapshot workloads. Preserve SQL filters/projections, repeatable-read/source identity and row/column grants. Only owners apply reviewed physical/schema changes; runtime readers gain no DDL. Measure write/storage/maintenance tradeoffs and retain rollback. |
| PERF-004 / PERF-009, existing incremental/replay, lineage and publication contracts | Research/data + runtime: reusable versioned intermediate datasets and dependency-aware recomputation | Publish expensive eligible joins/transforms once under approved dataset/publication contracts, then rebuild only affected partitions/dependents. Verify corrected, late, deleted, missing and out-of-order inputs, lineage/freshness, interruption and incremental-vs-full results. Retained versions remain reproducible; P13's qualified ingestion paths preserve current entitlements and governed inputs, with no silent source or file/artifact fallback. |
| PERF-005 / PERF-009, IDE-002/UX-004, REX-003 resource/admission | Research/runtime + product: bounded parameter/seed sweeps with one comparison view | Version the sweep schema, shared source/runtime/input context and independent child requests/results. Qualify resume, partial failure, per-child cancellation, explicit retry and exact comparison provenance. Share only eligible preparation; every child retains its declared parameters/seed and native admission/accounting. Bound fan-out and aggregate resource/cost exposure. |
| PERF-006 / PERF-009, approved cache identities, UX-004/005 and native authority | Runtime/product: duplicate-work coalescing and interactive preview debounce/supersession | Coalesce only compatible authorized requests under explicit policy; preserve producer/waiter identities and operation histories. Explicit reproduction/cache-bypass runs remain independent. Cancellation cannot silently stop a shared producer; stale preview completion cannot replace newer state. Test revoke, changed input/runtime/source, lost response and concurrent requests without caching permissions or dropping durable work. |
| PERF-007 / PERF-009, current approved profiles/provider targets and resource controls | Runtime/operations + data: data-aware placement, measured sizing advice and thread-budget tuning | Compare approved placements and CPU/memory/library-thread profiles with actual native allocation, wall time, memory, transfer and cost observations. Respect region/licensing/data-egress rules and per-user/project quotas. No silent cross-provider/account move, unapproved data copy, quota expansion or automatic GPU choice; qualify hardware-sensitive numerical tolerances. |
| PERF-008 / PERF-009, UX-009, workspace/admission and native isolation | Runtime/workspace + operations: opt-in bounded warm execution capacity for latency-sensitive work | Compare cold and warm latency including idle capacity cost, memory and saturation. Bind leases to exact approved image/profile and current identity/policy; clear/recreate private process state, credentials, files and connections between leases. Test revoke, expiry, failed cleanup and overload. No shared live user kernel or unlimited standing capacity. |
| PERF-009 / UX-009/010/011, existing timing/observability and XPL/provider matrix | Performance/release owner + research/data: stage-level baselines, explicit budgets and regression gates | Measure setup/reconnect, auth/transport, queue/provisioning, DB/validation, compute, publication and render stages plus peak memory, bytes read, duplicate/cache state and native allocation. Record fixture/hardware/source/runtime identities and cold/warm distributions. Set budgets before qualification; keep affected PR tests focused and heavier native benchmarks scheduled/release-gated. Missing timings/cells stay unknown. |

ES-01 now supplies the bounded ordering/index slice of PERF-003/009:
[real-engine fixtures, measurements and limits](es01-ordering-qualification.md).
The broader date/symbol/snapshot tuning, production index decisions and
end-to-end performance matrix remain open; shared evidence is counted once.

## Scheduler and bounded parallel research

GCP and AWS dispatch currently use synchronous waiting. PERF-001 must qualify
the chosen locked provider's deferrable/event-wait interface and any required
triggerer/monitor service; merely flipping an operator flag is not delivery.
Reattach the same native job after control-plane restart and reconcile ambiguous
submissions rather than launching duplicates. A completed remote API call still
needs the existing output/manifest verification. Preserve a qualified synchronous
path where the deferred adapter is unavailable.

For sweeps, expose parameter/seed lists and resource/concurrency bounds through
the same project/run APIs used by terminal and console. Keep scheduling optional.
Validate the expansion and show requested work before mutation; enforce actual
aggregate limits at submission/admission, not only in the UI. Each child result
links to the sweep, native attempt, source, inputs and declared parameters.
Failed or missing children remain explicit in comparisons. Do not infer missing
evaluation metadata, labels, splits or probabilities for a benchmark or sweep.

## Data reuse, request coalescing and result integrity

Streaming must preserve complete required validation even when a consumer stops
early; do not publish an incompletely validated result as successful. Maintain
the approved query limits and native cursor/transaction lifecycle. Profile SQL,
Python conversion, copies and algorithm memory separately before choosing an
implementation. Existing projection may intentionally fetch fields needed by
contracts; optimize only with equivalent authorized validation.

Reusable intermediate inputs need explicit owner, schema, classification,
source/version pins, freshness/correction and retention/lineage contracts. Keep
market-data inputs behind approved database mappings/native grants, including
materialized intermediates. Incremental invalidation follows versioned dependency
edges and declared correction semantics; it must not rewrite historical results.

Start duplicate-work reuse within the same authorized principal/project/environment
and approved disclosure scope. Key it on every result-affecting source, input,
parameter/seed, runtime and policy identity. Recheck authorization before result
disclosure; changed/revoked access is not a reusable cache decision. Record that
a waiter reused another execution rather than pretending a new independent run
occurred. Deliberate replication, reproduction and bypass remain available.

Debounce and latest-generation rendering apply to previews/widgets, not to
silently dropping accepted scheduled/manual durable runs. Retain explicit producer
cancellation semantics and the existing immutable charge/admission contract.

## Placement, sizing and warm-capacity limits

Prefer execution near the selected approved database/storage endpoints where
measurement and policy support it. Clients can request permitted bounded results
without moving entire datasets to laptops. Treat source-region, license and
network restrictions as constraints, not optimization suggestions. Sizing advice
uses approved targets; apply changes through existing reviewed configuration.

Extend existing OMP/OpenBLAS controls only where measurements justify coverage
of other present libraries and total worker concurrency. Use actual allocated
CPU/memory/hardware, not apparent host capacity. Measure oversubscription,
throughput and tail latency; do not assume larger machines or accelerators win.

Warm capacity is opt-in, with an explicit owned pool/idle budget, TTL, admission
and cleanup policy. Pre-pulled images and neutral runtime preparation are distinct
from retaining a user's live interpreter. Never lease private process memory,
credentials or mutable source from one user/job to another. Include idle cost and
resource occupancy in the claimed benefit, with native revoke/cleanup checks.

## Measurements, sequencing and operations

Start PERF-009, then PERF-001/003/002: measure first, release scheduler capacity,
identify query-plan improvements and carry eligible workloads through streaming.
PERF-004–008 can proceed against their contracts as measured workloads justify
them; avoid a serial dependency on completing the hub or every cloud first.

Use owned synthetic fixtures and explicitly authorized representative workloads.
Record source/lock/image/profile, hardware, parameters/seed, exact inputs, run/phase
IDs, load/concurrency and cold/warm state. Report latency distributions and peak
memory/bytes/resource observations, with predeclared numerical tolerances and
comparisons to the baseline. Label provider create-to-start timing honestly when
it includes provisioning rather than claiming a pure scheduler-queue measurement.

Set stage and regression budgets before claiming support; no fixed speedup,
throughput or cost reduction is established by this plan. Explain tradeoffs and
keep missing native observations unknown. Telemetry contains safe IDs/codes and
timings, not credentials, raw data, prompts or unrestricted notebook output.
Keep performance instrumentation and benchmark fixtures within existing approved
classification, retention and explicitly authorized evaluation-metadata workflows.

Each implementation slice records invariants, blocking technical rubric, fixture
identity, iteration/time/compute limit and rollback point. Reassess after three
evidence-changing correction passes or one engineering day. Stop on disclosure,
privilege expansion, source/result loss or unresolved cleanup. Roll back to the
prior qualified runtime/query/scheduler/configuration path without losing durable
manifests, current grants or accounting history. Do not weaken a check to pass.

No additional distributed execution, feature-store or workflow platform is required
by default. Demonstrate an existing-interface limitation before proposing one.
Native supported provider/client cells need their own evidence; unsupported GPU
or OS paths are not inferred from a successful CPU/Linux run. Preserve the full
affected security/runtime and release qualification required by UX-011.

The production-project-template guidance at
`c5b331b82355a6dca150f0b1730e9f0cd6133361` informs the outcome/constraints,
small slices, authority boundaries, bounded verification and release readiness.
Re-estimate incremental implementation/qualification after PERF-009's baselines
and the adapter/data/identity decisions. Existing REX/IDE/XPL/UX/AF foundations
count once; these unpriced additions are not a refreshed remaining-project total.
No paid resource provisioning or production configuration change is authorized
by adding this plan.
