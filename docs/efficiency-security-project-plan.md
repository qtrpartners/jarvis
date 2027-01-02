# Further efficiency, speed and security delivery plan

Status: required, planned; added 2027-01-01 at the project owner's request.
Authority: P12 / ES-01–07 and P14 / SS-01–07 in the
[production plan](../PRODUCTION_PLAN.md). The
[source survey](efficiency-security-survey-2027-01-01.md) and its
[offline probes/results](evidence/research/efficiency-security-2027-01-01/results.json)
retain baseline evidence at main `3e26d6b`. Adding requirements does not implement
an optimization, fix a security finding, qualify a provider or establish a
production speedup, exploitability rating or current vulnerability count.

## Scope, ownership and integration

Deliver every ES and SS item below, including a measured decision where the
chosen optimization is unsuitable. P1 is the first engineering batch or a gate
before enabling the affected source/service; P2 follows that batch or requires a
measured design choice. These are work priorities, not vulnerability severities.
Verified exposure still follows the existing security response policy.

Platform/runtime coordinates. Data/source owners accept ordering, schema,
validation and numerical equivalence; workspace/runtime owns Hub and container
lifecycle; identity/security owns credentials, TLS, current-grant and egress
boundaries; release engineering owns scans/CI/evidence; operations owns budgets,
monitoring, recovery and rollback. Assign named implementers and technical
reviewers before each slice. Existing production enablement and release approvals
continue to apply; this documentation change deploys nothing.

Reuse P5/P8 dataset, point-in-time, lineage, publication and resource contracts,
P9 environment/run APIs, P11 current-authority integrations and P12 setup/scheduler
UX. The [P13 connector and ingestion plan](connectors-ingestion-project-plan.md)
adopts shared deadlines, bounded validation, scoped transport and SS-07 before
enabling new source families. Preserve existing PostgreSQL readers and managed
workspace/viewer controls while independently qualifying changed paths.

Integration amendment 2027-01-01: the required
[PERF-001–009 delivery plan](performance-efficiency-project-plan.md) is now included
alongside this plan and the optional [Tailscale backend plan](tailscale-access-project-plan.md).
ES-01 concretizes PERF-003's query tuning; ES-02 concretizes PERF-002 streaming;
ES-06 overlaps PERF-006 preparation/coalescing; ES-07 implements UX-011 detail.
PERF-001 owns deferred remote waits and PERF-009 supplies measurements. Preserve
PERF-008's opt-in, bounded and measured warm-capacity contract and the independent
non-Tailscale access paths. These are required delivery capabilities with explicit
enablement choices, not implemented services. Count shared work once.

## Required efficiency deliverables

All rows are required. ES-01, ES-03 and ES-04 have completed source/local qualification
slices described below; ES-02 and ES-05–07 remain planned. P12 remains the owning phase;
preserve the survey's ES identifiers so completion maps directly.

| ID / priority / dependencies | Accountable owner and deliverable | Technical acceptance |
|---|---|---|
| ES-01 / P1; existing query compiler/contracts | Data/database: specialize ordering for proven non-null keys or qualify matching physical indexes; add representative plan regression fixtures | Reproduce the synthetic temporary-sort case, then compare real SQLite and PostgreSQL plans independently; verify source-enforced nullability, ascending/descending/null/collation/tie semantics and duplicate rejection. Retain latency/read/sort observations and source-owner index/write/storage tradeoffs; runtime readers gain no DDL |
| ES-02 / P1; P5 validation, P8 research contracts | Data/runtime: precompile invariant row checks, qualify vectorized validation, exact bounded uniqueness handling and streaming consumers with byte/memory limits | Measure peak RSS/Arrow/Python state across row sizes/batch boundaries and large variable-width values; check exact duplicate/comparison/range/null handling, whole-partition completeness, checksum protocol compatibility, numerical equivalence and early-exit cleanup. Keep materialized APIs explicit and compatible; unsupported streaming algorithms retain measured limits |
| ES-03 / P1; existing data/secret/source authority | Runtime/identity: one explicit end-to-end read budget from authority/credential acquisition through connect/retry/query/fetch, with bounded cleanup | Reproduce the delayed-connect probe; test stalled credentials, DNS/TLS/connect, retries, SQL/fetch, cancellation and cleanup. Pass remaining absolute deadline to bounded SDK/driver calls; distinguish total and query-only timings. A cancelled coroutine cannot leave unbounded blocking work or silently return success after the total budget |
| ES-04 / P1; P9 Hub/workspace/dashboard authority | Workspace/runtime: move remaining blocking registry work into bounded worker operations or a qualified async adapter; batch repeated facts within one authorized operation | Create/use/close each connection in its owning thread, keep Hub ORM objects on their owning thread, avoid registry transactions spanning unrelated awaits, and retain post-await current-grant/revision checks. Test slow-authority concurrency, loop lag, queue limits, mutation order, revoke and failure recovery; permission decisions remain fresh |
| ES-05 / P2; ES-03, existing cloud secret resolution | Identity/runtime: reusable scoped SDK transports, explicit credential RPC deadlines/retries and deterministic lifecycle | Count client creations, RPCs, handshakes and retries per operation; qualify process/thread scope, rotation, revoke, fork/close and endpoint isolation. Preserve fresh secret/version checks under the existing per-scan contract; a new secret-value cache requires a separately accepted invalidation design |
| ES-06 / P2; existing result-cache/publication authority, ES-02 | Research/runtime: instrument input preparation/cache cost and provide a governed exact-version validated-input/preparation reuse path where proofs permit it | Recheck grants, source/runtime/input identity, deletion/holds and policy on every use; test changed/revoked inputs, cross-user isolation, concurrent requests, supersession and producer/waiter cancellation. Metadata-only validation requires a trusted immutable proof preserving current checks; otherwise continue rereading and record the measured limit |
| ES-07 / P2; UX-011, existing release trust boundary | Release/developer experience: conservative affected-work classification, provider/profile/architecture/lock/trust-scoped build caching and justified test deduplication | Compare feedback time/runner minutes/cache correctness, including package cache mounts versus exported layers. Required check names report explicit decisions; unsafe/unknown changes select full checks. Keep PR caches separate from trusted publication, preserve provenance/digest checks and full release/scheduled compatibility qualification; duplicate tests are removed only when environment/coverage is equivalent |

## ES-01 implementation and qualification — 2027-01-01

ES-01 is implemented with native `NULLS LAST` ordering for PostgreSQL and SQLite
3.30+, retaining the portable expression for older SQLite and custom adapters
without the capability. This chooses the matching-index qualification path; it
does not omit null ordering based on logical configuration. Physically nullable
columns, computed views and changed rows remain validated on every scan.

[Qualification and rollback](es01-ordering-qualification.md) links actual SQLite
and PostgreSQL 16/17 semantic/plan checks, bounded synthetic p50/p95/read/sort
observations, index build/storage costs and the retained partial-sort limit.
CI repeats real-database regressions and retains fresh benchmark artifacts.
This completes ES-01's source and synthetic real-engine scope, subject to the
PR's protected checks. It contributes query-specific PERF-003/009 evidence;
production index changes, workload tuning and broader PERF acceptance remain
separate owned work. No runtime reader receives DDL or broader grants.

## ES-03 implementation and qualification — 2027-01-01

ES-03 uses one absolute monotonic deadline before authority, audit and credentials,
through DNS/TLS/connect/retries, SQL/fetch and validation. Nested reads share the
outer budget. Native nonblocking PostgreSQL waits and killable SDK/DNS processes
replace the post-connect watchdog. Cleanup receives one fixed reserved budget;
unverified cleanup fails separately and retains capacity.

[Qualification, limits and rollback](es03-read-deadline-qualification.md) identifies
the supported driver/authentication contract, native stalled-stage tests, SDK
boundary tests and cross-platform process ownership checks. Existing validation,
checksums, current grants and final audit remain acceptance gates. This completes
the bounded source/local ES-03 scope, subject to protected candidate CI; live cloud
identity/endpoint qualification and production rollout retain their existing
gates. ES-05 can now build scoped SDK reuse on this deadline/lifecycle foundation;
it remains planned, including measured transport reuse and identity rotation.

## ES-04 implementation and qualification — 2027-01-01

Existing workspace/dashboard/collaboration Hub paths now submit native registry
operations to bounded authority/control/lifecycle workers, using the ES-03 native
deadlines. Connections remain in the creating worker, Hub ORM/spawners stay on
the event-loop thread, and synchronization applies batched ORM projections.
Admission covers queued/running work; cancellation retains its slot until actual
exit, and unknown cleanup quarantines capacity. No permission cache is introduced.

[Qualification, limits and rollback](es04-bounded-registry-qualification.md) records
real PostgreSQL slow/locked-authority faults, loop lag and connection ownership,
bounded queue/cancellation behavior, current-grant/revision checks after awaits,
replacement-session safety and native restore/recovery generation barriers.
Protected OS/native browser checks remain the source integration gate. This
completes the existing source/local ES-04 slice and supplies SS-05's execution
foundation; per-principal admission, ingress/body limits, new source surfaces and
production enablement remain independently qualified work.

## Required security deliverables

All rows are **required** under P14. SS-05 has the source/local qualification slice
described below; the other rows remain planned. Their acceptance must retain native
source/provider/client evidence for affected supported cells. Code-level survey
facts and local fault injection do not establish live exploitability or exposure.

| ID / priority / dependencies | Accountable owner and deliverable | Technical acceptance |
|---|---|---|
| P14.1 / SS-01 / P1; current image/SBOM/release evidence | Security/release: complete all-severity fixed/unfixed inventory, current-advisory rescans of deployed digests and explicit scan freshness/coverage | Keep the existing blocking merge policy distinct from complete inventory; bind scanner/advisory/package coverage and scan time to the exact image/service/lock. Test failed/stale/partial/missing scans, medium/unfixed tracking, secret findings, existing remediation deadlines and automatic exception expiry. Unknown coverage cannot become a clean report |
| P14.2 / SS-02 / P1; P9 Hub metadata configuration | Identity/workspace: validate authenticated Hub metadata PostgreSQL transport before startup | Require verified hostname/CA and reject downgrade/override options for remote production endpoints, or qualify an explicit authenticated local proxy/socket contract. Test absent TLS, wrong host/CA, malformed/duplicate parameters, secret rotation and redacted failures; doctor and recovery evidence identify the effective contract without credentials |
| P14.3 / SS-03 / P2; existing cloud identity, ES-05 | Identity/security: deterministic managed/workload credential selection for deployed roles, with local developer chains kept explicit | A missing approved identity fails even with unrelated environment/developer credentials present. Verify selected role/account/tenant, expiry/rotation, configured workload federation and no unintended fallback across affected GCP/AWS/Azure paths; do not remove required P13 cross-cloud federation |
| P14.4 / SS-04 / P1; existing role manifests/storage | Runtime/security: minimum container hardening/resource policy for legacy Jupyter/feed and other supported roles; current deployment-boundary documentation | Qualify non-root execution, capability drop, no-new-privileges, read-only root, explicit bounded writable mounts, CPU/memory/swap/PID limits and supported seccomp/AppArmor profiles per role. Check notebook persistence, Airflow logs, feed checkpoints, health/recovery and negative privilege/resource cases. Keep privileged Docker/host work in trusted controllers; document legacy tunnel versus managed multi-user boundaries and supported limits |
| P14.5 / SS-05 / P1; ES-04, current ingress/management handlers | Workspace/security: pre-decode byte/type checks, compatible proxy/server limits and bounded per-principal/project/service authority work | Exercise malformed/oversized/slow-body requests through the real supported proxy and authorized direct backend, including header/body/time/decompression ceilings where applicable. Test queue saturation/overload without starving revoke/stop, active-session permission revalidation or cleanup; unbounded executor queues are prohibited |
| P14.6 / SS-06 / P2; existing Docker/firewall lifecycle | Runtime/network: atomic controller-owned egress-chain replacement with deny coverage through interruption/recovery | Test failure at every command, restart/reconcile/cleanup races and an attached running fixture container on each supported Docker/firewall backend. Ownership, IPv6 policy, allowed connectivity and metadata/cross-user denials remain intact; retain rollback and prove no partially installed policy is accepted |
| P14.7 / SS-07 / P1 before source enablement; CONN-001/002/003 and relevant adapters | Integrations/security: outbound endpoint/account policy and credential isolation for SaaS/vendor/warehouse transports | Validate resolved destinations and redirect hops, strip cross-origin credentials, constrain proxies/TLS and response/decompression bytes, and test metadata/private-address denials with explicit scoped private-warehouse profiles. Qualify OAuth state/PKCE/refresh/revoke and separate mutation grants, source-reader roles, warehouse scan/compute/egress budgets, snapshot identity and staged-export cleanup. No raw token/signed URL enters logs, provenance or agent content |

## SS-05 implementation and qualification — 2027-01-02

Owned Hub/proxy/single-user listeners now enforce bounded HTTP/TLS receipt,
headers, raw/aggregate body bytes and request encodings before management decoding.
Native authority admission has bounded principal/project/service concurrency,
burst waiting, rates and identity state, with separate revalidation, control and
maintenance lanes. Login/PAM admission remains finite when a caller disappears.
No permission cache or broader grant is introduced.

[Qualification, limits and rollback](ss05-request-bounds-qualification.md) records
actual socket/proxy/HTTPS, native PostgreSQL queued-revocation and maintained
authentication tests. The native Linux Hub fixture qualifies authenticated proxy
and direct-backend receipts and recovery; existing browser/authority gates remain
required. This completes the existing source/local slice subject to protected CI;
external ingress appliances, distributed quota topology and production/provider
enablement retain their independent acceptance gates.

## Measurements, sequencing and completion

Start ES-01/03/04 and SS-01/02/04/05 as independent bounded changes. Record
baseline stage timings, p50/p95/peak observations where applicable, RSS/Arrow/
Python state, rows/bytes/sorts/RPCs, queue/loop lag, runner minutes and cost.
Bind measurements to source/runtime/input/fixture/hardware/load and cold/warm
identity. Set appropriate correctness and regression budgets before qualifying
the change; the survey's local timings are not production targets.

Then complete ES-02/05/06/07 and SS-03/06 with exact validation, credential,
native lifecycle and release checks. SS-07 is a dependency of each P13 source
enablement, not a reason to wait for every UI or warehouse adapter before starting
shared connector foundations. Dependencies reflect engineering needs, not a
prescribed user/team workflow or a requirement to serialize all phases.

Each item retains its implementation/review owner, affected capabilities and
supported matrix, before/after evidence, negative/failure checks, operating limits,
runbook changes and rollback point. Restore the prior qualified image/query/
configuration path without losing publications, checkpoints, permissions or
accounting. Preserve source licensing, point-in-time correctness, current grants
and exact checksum semantics. An optimization that does not help a workload needs
an explicit measured decision and supported alternative, not weaker validation.

Full project completion includes all ES-01–07 and SS-01–07 technical gates in
addition to P0–P13. Earlier accepted releases and synthetic results retain their
original scope; adding these work items does not retroactively qualify them.
Publish an evidence index distinguishing code inspection, local synthetic tests,
real-endpoint/provider qualification and production observations. Missing native
cells stay unsupported until independently qualified. No pilot duration is added.

No approved incremental estimate exists yet. Re-estimate after the ordering,
validator/deadline, Hub/threading, identity/transport and scan/CI design slices.
Count UX/PERF/P5/P8/P9/P13 foundations once; estimate changed-source/provider
qualification separately. Historical totals are not a current completion forecast.
