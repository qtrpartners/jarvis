# REX-008 engineering checkpoint — 2026-12-27

## Current authority — December 28, 2026

The owner [withdrew both mandatory five-day pilots](pilot-requirement-removal-2026-12-28.md).
No five-date/day-count requirement or January 4 wait remains. The observation jobs
and pilot-dependent review/handoff jobs are cancelled. Technical qualification,
normal CI/release controls, retention/cleanup and explicit owner acceptance remain.
The withdrawal is not a passing observation, acceptance or automatic rollout.

## Historical checkpoints before the withdrawal

The recorded plans, schedules, costs and pending pilot gates below describe their
pre-withdrawal checkpoint. Their mandatory calendar/duration statements are
superseded by the decision above; measured results and failures remain retained.


Latest dashboard checkpoint (December 28): source `d50690b` has 46/46 passing
checks and five repeated fixed-GCP-host warm p95 batches at 1.367–1.411 seconds.
The exact deployment, USD 11 regional cap and private hostname/TLS reference are
approved; USD 5 cleanup is preserved within USD 25.
[Provider qualification](dashboard-gcp-qualification-2026-12-28.md) retains the
first failed full-host recovery (19m44s) and corrected live retest. Human-approved #154 and #156 are
integrated in order. Five actual separate dashboard observations and explicit
acceptance remain open. The editor pilot is independent.
Historical source-specific checkpoints below are retained.

Current launch gate: all fixed-host/private-TLS load, clean-host/registry recovery,
release controls, idle/reconnect and full unaccelerated observer rehearsal pass.
Human-approved #154, #156 and the CI correction #157 are integrated; #157 passes
46/46 PR checks and changes no application runtime source. A registered local
observer requires all 46 checks on the reviewed main before any cloud command.
Fresh main `86dc672` now passes all 46 after a retained functional-timeout replay.
PR #158 review fixes and bounded privacy diagnostics are prepared; five actual
dashboard dates and explicit acceptance remain open.
[Current evidence and retained original CI failures](dashboard-gcp-qualification-2026-12-28.md)
keep engineering qualification separate from pilot and production acceptance.

## Latest native release checkpoint — December 28 UTC

Source `a87e7f6` passes all three actual Linux/image/browser dashboard cases:
ten active viewers, original warm p95 **1.986 seconds**, maximum cold **24.800
seconds**, denied eleventh admission, group/source revocation **0.570/1.138
seconds**, candidate cancellation and hanging-candidate termination, working
release preservation, update/rollback/unpublish and independent registry/controller
recovery **11.399 seconds**. All owned resource/credential cleanup is zero and
charges remain retained. The optional DOM diagnostic remains null and is not
qualification evidence. [Exact unchanged reports](dashboard-release-qualification-2026-12-28.md)
retain source, CI merge, image/lock/inventory, all prior failures and one-batch scope.
Full provider/host acceptance, five actual dashboard observations and explicit
acceptance remain open; calendar approval alone supplies none of these events.

Source `13c8b19` has 45 passing checks and a failed 2.509-second warm p95. Native
query intervals improve to 0.920–1.100 seconds and widget HTTP to 0.444–0.629
seconds; release/recovery, two-viewer access and zero cleanup residue pass again.
The next correction batches the same fresh safety predicates and reuses one HTTP
transport; 360 local checks pass, with five prerequisite skips. The original gate
remains, paired with a diagnostic DOM timestamp; see the
[latest measurements and calibration](dashboard-release-qualification-2026-12-28.md).

Source `98da099` retains passing two-viewer/release/recovery cases and a failed
4.151-second warm p95. Its new component timings show widget HTTP 0.725–1.042
seconds, trusted governed-query intervals 1.836–2.269 seconds and no viewer CPU
throttling. The [retained measurements](dashboard-release-qualification-2026-12-28.md)
guide bounded per-evaluation PostgreSQL reuse and Hub hot-path corrections;
their exact-image load run remains required.

Source `6823c05` has 45 passing checks and a failed load check: ten active viewers,
43.983-second maximum cold readiness, denied eleventh admission, warm p95 7.345
seconds. Two-viewer, publishing and registry/controller recovery pass again.
The original tenancy metadata-readiness failure is retained alongside its one
passing same-source rerun. After three load attempts, the
[performance reassessment](dashboard-release-qualification-2026-12-28.md) requires
component timing and actual runner/resource measurements before another optimization.

Source `175a9f5` reaches ten distinct running viewers, cold readiness at most
31.253 seconds and denial of an eleventh admission, but fails warm p95 at 3.981
seconds against the retained two-second target. Two-viewer and release/recovery
cases pass again; all original reports and exact artifact provenance are retained
in the [qualification record](dashboard-release-qualification-2026-12-28.md).
The current continuation moves synchronous native authorization/audit work off the
shared Hub event loop. Its new native run is required; no load acceptance is claimed.

[The native qualification record](dashboard-release-qualification-2026-12-28.md)
retains source `95e6633` and its exact CI merge/image identities. The two-viewer
owner HTTP flow and real release transaction pass, including cancellation,
hanging-candidate termination, update/rollback/unpublish and independent registry/
controller recovery with current-grant reconciliation. That revision has 45
successful checks and a failed ten-viewer cold-start trial. All three controlled
reports, including the failure, are retained unchanged.

The current continuation adds sealed two-slot cold admission and genuine browser
widget activity while admitting the ten-viewer cohort. All ten must then query
simultaneously within the unchanged warm p95 budget. Its native run, provider
rollout, regional cost bounds and final owner decisions remain required. Joshua
approved the separate dashboard pilot on December 28–31, 2026 and January 4, 2027,
matching the editor dates; the two observation and acceptance records remain separate.

## DASH-002 continuation

Dashboard publication/release management is implemented for native qualification;
see the [owner workflow and transaction contract](dashboard-release-management.md).
The append-only migration requires authenticated, deterministic, isolated candidate
readiness and cleanup before activation, with fresh authority/version checks,
durable request IDs, status/cancellation, current-grant rollback and unpublish.
Local dashboard/joined/CLI regression: 75 passed, three native-image cases skipped;
Ruff and mypy over 144 source files pass. These results do not establish native
image, ten-viewer, recovery, provider or pilot acceptance.

The fresh `dcf0ee7` collaboration run failed during the deliberate offline fault
when an auto-waiting locator raced a transient dialog. The correction snapshots
only the exact expected Dismiss buttons without waiting for the dialog to reappear;
reconnect/convergence/revocation/recovery assertions and budgets are unchanged.
The later native collaboration run at `95e6633` passes the actual corrected handler;
earlier failures remain retained with their original source scope.

The existing JPR-030 LaunchAgent was read back as registered, with zero runs and
the approved December 28–31 / January 4 observations plus January 5 retirement.
No observation or reviewer decision was invented or scheduler changed.

The first continuation revision, `56b79bd`, passed the actual Linux collaboration
and tenancy workflows, confirming the narrow transient-dialog correction. The
dashboard native lane failed both new candidate paths before publication; its
[original run](https://github.com/qtrpartners/jarvis/actions/runs/52219910970)
remains retained. Source inspection found candidate scratch `chown` requiring a
capability intentionally absent from the watchdog. The correction sets the tmpfs
UID/GID at creation and verifies it, without adding capabilities. The corrected
runtime still requires a new native result.

Reassessment after the early native failures: a separate, network-isolated local
container using the same Docker limits reproduced an engine start rejection:
the `local` log driver enables compression by default and rejects `max-file=1`
with compression enabled. Explicit `compress=false` preserves the 64 KiB/one-file
bound. The corrected container starts and proves both tmpfs ownership and a
successful child under the native UID with only SETUID/SETGID/KILL capabilities.
This is a Docker-option/watchdog check using an existing local image, not current
frozen-image dashboard acceptance. The native rerun remains required. Safe phase
and exception-kind diagnostics now distinguish controller setup from app checks.

Operations continuation adds an explicit schema-owner shared capacity record,
individual human ledger attribution, fail-closed registry recovery, ten distinct
native load identities and actual-image cancellation/hanging/update/restore tests.
Default admission caps and daily charges are preserved. Native load, p95, recovery
and final acceptance remain unmeasured until their new lanes finish.

Status: **in progress; incomplete**. No provider acceptance, dashboard pilot day,
production promotion or final owner acceptance is established by these checks.
Draft [PR #156](https://github.com/qtrpartners/jarvis/pull/156) is stacked on
[PR #154](https://github.com/qtrpartners/jarvis/pull/154); the prerequisite still
requires human review and merge.

## Approved scope

Joshua Myers owns research/security/data/operations review and approved the
synthetic design and numeric targets in [ADR 0004](adr/0004-live-dashboard-boundaries.md):
isolated viewers; approved fixture inputs and direct/group audience; ten viewers,
one query each; 30-second query, 120-second cold readiness, 2-second warm p95 and
5-second revocation limits; RPO 5 minutes/RTO 15 minutes; seven-day retention;
five one-hour observation windows. Dashboard working dates are now approved for
December 28–31, 2026 and January 4, 2027. Complete regional cost upper bounds
still require approval before launch. The combined GCP/AWS/Azure
cloud ceiling is **USD 25**, including failures and cleanup. No paid cohort has
been launched. Real market-data/model access is outside this approval.

The [verification plan](research-integrated-acceptance-plan.md) uses the production
project template's verification-loop, threat-model, telemetry and PostgreSQL
readiness guides. The [budget envelope](research-integrated-staging-budget.md)
keeps cleanup funds separate and does not treat compute-only rates as a full quote.

## Joined research journey

Generated Jupyter and Marimo notebooks and an independent worker execute against
the same native PostgreSQL synthetic input publications. The journey compares
metrics and catalog/manifest/lineage identities, interrupts the actual loopback
lineage HTTP sink and replays into the maintained PostgreSQL graph without
duplicate edges. It proves cache hit/bypass and correction invalidation,
independent report review, peer denial and legal hold. After deleting project
and output directories, retained native publications recover byte-identical
HTML/PDF and recompute the original pinned result despite a later correction.
The generated Marimo notebook now uses the maintained function without asserting
the sample fixture's exact values; those assertions remain in sample tests.

[Initial controlled evidence](evidence/research/rex008-preparation-2026-12-27/validation.json)
retains its exact original source scope. The joined journey passed native
PostgreSQL 16 and 17; local or CI database evidence does not establish cloud IAM,
MLflow linkage after provider replacement, or real source approval.

## Native dashboard implementation and proof

The implementation slice seals source/image/lock/input/audience/parameter/resource
identities in immutable native releases with independent review. It uses current
owner-controlled groups, stable authenticated Hub routes, separate viewer
containers/UIDs and distinct app-scoped read-only SQL identities. It does not
weaken the workspace registry's prohibition on shared SQL credentials. Governed
widget queries use pinned inputs and explicit cache bypass; query/use audit binds
the real viewer, app and release. The gateway denies editor, kernel execution,
source downloads, arbitrary proxy targets and forged browser query-audit events.

[Workflow 52207906917](https://github.com/qtrpartners/jarvis/actions/runs/52207906917)
passed all four integration jobs at source `1552d41`. The actual frozen-image
Hub/two-browser slice proves independent native query/widget state and direct/group
access. Cold readiness was **26.011 and 23.523 seconds**; live group removal stopped
the affected session in **1.904 seconds**, and the peer kept querying. Cleanup
left zero owned containers, networks or home images. The
[controlled receipt](evidence/research/rex008-preparation-2026-12-27/dashboard-two-user-qualified.json)
records source, CI merge, image/profile identities and the original receipt hash.
This qualifies that synthetic Linux slice, not the full service or a provider.

The pinned backend required the exact public app origin in its WebSocket origin
allowlist. The launcher now derives that one origin from trusted configuration;
foreign origins remain denied. Required health reads and the exact sealed file
selector are allowed under current session authorization. Slow Hub starts wait
for the maintained supervised spawn future within the original deadline.
Failed iterations remain retained under their original source/image identities;
the [last preceding failure](evidence/research/rex008-preparation-2026-12-27/dashboard-controls-followup-failed.json)
reached both viewers but expected 403 for a disabled generic-proxy route that is
absent (404). Registered control/source routes continue to require 403.

All four integration jobs, including the expanded actual-image Hub case, pass at `0279e03` in
[workflow 52209423797](https://github.com/qtrpartners/jarvis/actions/runs/52209423797).
A third individually registered human has neither app membership nor raw-table
SELECT and is denied the stable and copied viewer routes. Both approved viewers
query independently after Bob's personal raw-data grants are removed; the reviewed
app's distinct SQL identity supplies only its approved disclosure. Cold readiness
was **20.219 and 24.966 seconds** and group removal **0.816 seconds**, with zero
owned cleanup residue. [The controlled receipt](evidence/research/rex008-preparation-2026-12-27/dashboard-three-user-qualified.json)
retains exact source/image/CI identities. Thirty-five focused local checks also
passed. Subsequent live peer/origin/forgery/source-policy checks require a new
native run and are not inferred from this result.

## Regression and lifecycle evidence

The clean `03e76b8` local suite passed **1,125 tests, 19 skips** in
284.90 seconds; [its receipt](evidence/research/rex008-preparation-2026-12-27/local-regression-03e76b8.json)
is historical proof for that revision. Ruff and mypy over 141 source files passed
for the subsequent focused boundary changes. New source revisions require their
own applicable checks.

The later local suite at `ceb0776` passed **1,141 tests, 19 skips** in
302.16 seconds; [its controlled receipt](evidence/research/rex008-preparation-2026-12-27/local-regression-ceb0776.json)
retains the exact revision and JUnit hash. After removing report-publication
permissions from app query identities, 42 focused dashboard checks pass. Actual
pipe tests also prove that a partial worker reply cannot block beyond the total
query deadline; the parent reads bounded chunks instead of blocking on a newline.

Native concurrent cleanup now serializes through a per-session advisory lock,
retains charges and credential/bundle cleanup before terminal state, and tolerates
concurrent Hub stop/reconciliation. The
[Linux tenancy workflow](https://github.com/qtrpartners/jarvis/actions/runs/52197529115)
passes that correction and both PostgreSQL versions. Collaboration uses the
maintained debounced-save barrier; the
[Linux collaboration workflow](https://github.com/qtrpartners/jarvis/actions/runs/52199396534)
passes reconnect, snapshot, revocation and recovery with zero owned residue.
[Its controlled receipt](evidence/research/rex008-preparation-2026-12-27/collaboration-regression-5c645ff.json)
retains the exact narrower source/image scope.

The newer native tenancy regression at `0279e03` failed when a healthy peer kernel
returned 503 after revoking the other user; [its failure receipt](evidence/research/rex008-preparation-2026-12-27/tenancy-0279e03-failed.json)
retains native outcomes and zero cleanup residue. One correction now serializes
checkpoint freezing with stop, skips pause when no checkpoint is requested and
handles a fresh per-user revocation between reconciliation checks without stopping
healthy peers. Real PostgreSQL concurrency/race cases and the focused
workspace/dashboard/collaboration regression pass **84 tests, 3 Linux skips**;
Ruff and mypy pass. The corrected
[actual Linux tenancy workflow](https://github.com/qtrpartners/jarvis/actions/runs/52211339115)
at `3a5cd7a` passes along with both PostgreSQL authority versions. It proves peer
survival, recovery, restart adoption, idle/TTL and authority-loss cleanup with
retained charges and zero owned residue; [its controlled receipt](evidence/research/rex008-preparation-2026-12-27/tenancy-3a5cd7a-qualified.json)
replaces neither the original failure nor its exact scope. The current
[collaboration workflow](https://github.com/qtrpartners/jarvis/actions/runs/52211339112)
also passes all three jobs, including real reconnect/revocation/recovery in
97.797 seconds; [its receipt](evidence/research/rex008-preparation-2026-12-27/collaboration-3a5cd7a-qualified.json)
records zero owned cleanup residue.

The full local suite at that corrected revision passed **1,148 tests, 19
skips** in 308.67 seconds, with [its own JUnit hash](evidence/research/rex008-preparation-2026-12-27/local-regression-3a5cd7a.json).
The expanded actual dashboard run reached both governed viewers and third-user
denial but failed a test assumption: an unknown public Host reached Hub's canonical
302 redirect before the app gateway, rather than the expected 403/404.
[That failed receipt](evidence/research/rex008-preparation-2026-12-27/dashboard-public-host-3a5cd7a-failed.json)
is retained with zero residue. The corrected fixture checks that routing response
and separately proves positive authorized health and negative spoofed Host at the
actual managed gateway. Foreign origins and missing-origin widget POSTs still
require 403. [The corrected integration workflow](https://github.com/qtrpartners/jarvis/actions/runs/52212524979)
passes all four jobs at `4b1cd2a`. The expanded actual gateway case now proves peer
server/session, Origin/Host and forwarded-identity denial, plus browser query-audit
forgery denial. Cold readiness was **31.384 and 34.708 seconds**, group revocation
**1.893 seconds**, and native app-source-policy revocation **1.063 seconds**.
[The retained receipt](evidence/research/rex008-preparation-2026-12-27/dashboard-live-policy-4b1cd2a-qualified.json)
records zero owned containers/networks/homes and the exact source/image/profile.
This remains synthetic Linux slice proof; ten-viewer/load/recovery/provider and
full dashboard service acceptance are still false.

The same revision's separate [tenancy](evidence/research/rex008-preparation-2026-12-27/tenancy-4b1cd2a-failed.json)
and [collaboration](evidence/research/rex008-preparation-2026-12-27/collaboration-4b1cd2a-failed.json)
regressions failed at kernel readiness and the deliberately offline dialog handler.
Both retained zero owned cleanup residue. Fixture inspection found unclosed probe
kernels, metadata readiness state discarded on each two-second probe, and async
work between matching and acknowledging a transient known dialog. The next
correction closes each owned kernel, correlates delayed metadata replies by their
actual request ID, and confines one bounded acknowledgement to the exact offline
dialog and fault window. The two deliberate source/CPU lifetime probes retain their own kernel under the
original container lease and use detached children; ordinary probes remove their
kernels after completion. Browser cleanup preserves
the primary error while still attempting every owned context. Sixty focused local
checks and Ruff pass. The 45-second kernel budget and feature thresholds are
unchanged. The original failures remain retained.

The final corrected source `d122d436f6af15f21f829cde58f065933934569b` passes
**all 46 PR CI checks**. Both native PostgreSQL versions and the actual Linux
[tenancy](https://github.com/qtrpartners/jarvis/actions/runs/52214043145),
[collaboration](https://github.com/qtrpartners/jarvis/actions/runs/52214043143) and
[joined/dashboard](https://github.com/qtrpartners/jarvis/actions/runs/52214043148)
workflows pass. Controlled [tenancy](evidence/research/rex008-preparation-2026-12-27/tenancy-d122d43-qualified.json),
[collaboration](evidence/research/rex008-preparation-2026-12-27/collaboration-d122d43-qualified.json)
and [dashboard](evidence/research/rex008-preparation-2026-12-27/dashboard-d122d43-qualified.json)
receipts retain exact image/profile/source identities and zero owned runtime
residue. The final dashboard cold reads were **28.389/29.775 seconds**, group
revocation **1.744 seconds** and source-policy revocation **0.934 seconds**.
The local full-suite receipt enumerates its 19 skips, including separately
configured recovery cases; those skipped cases supply no acceptance evidence.
These source checks do not close the service/provider/pilot gates below.

The next engineering slice is authenticated candidate readiness before atomic
activation and the supported owner publication/status/update/rollback/unpublish
workflow. Preserve the prior release on an unhealthy candidate, then qualify load,
failure handling and independent registry/host recovery before scheduling a pilot.

## Blocking exit gates

| Gate | Remaining requirement |
|---|---|
| DASH-002 publication | Authenticated candidate readiness and deterministic app/query check before atomic activation; supported owner publication/status/update/rollback/unpublish workflow |
| DASH-003/004 boundary | Expanded actual third-user, peer/origin/forgery, source-policy/disabled-identity and backend/metadata/egress cases; source outage/correction/freshness and full query failure audit |
| DASH-005 operations | Ten-viewer and queue saturation, warm p95, cancellation/hang/idle/TTL/authority-loss cleanup with retained charges; unhealthy update preserving service; independent registry/host restore and current-grant rollback with measured RPO/RTO |
| DASH-006 pilot | Five actual approved working dates, controlled observations, client/provider matrix and named final research/security/data/operations acceptance |
| Expanded providers | GCP, then independent AWS/Azure joined research/tracking after replacement; CPU/high-memory/accelerators; AWS baked AMI/EFS multi-host allow/deny, alarm delivery and restore; equivalent storage operations |
| Source and release authority | Real calendar/corporate-action/model/source approvals and human prerequisite/implementation review; no fixture can supply these decisions |

REX-008 explicitly depends on REX-009 despite milestone numbering. No dashboard
pilot observations exist. The separate frozen JPR-030 editor pilot cannot supply
them. Native tests, authenticated inventories and agent-written receipts do not
supply missing measurements or owner acceptance.

## Resource state

Read-only GCP inventory and renewed AWS STS/Azure ARM access succeeded. Human CLI
authentication does not qualify runtime identities. Original AWS hosts remain
stopped; original cloud estate, grants, charges and the frozen pilot remain intact.
No new paid compute, storage, backup job or staging migration was launched.

The task-owned local `jarvis-rex008-pg16` fixture was removed after the full corrected
regression, with zero client connections. Both pre-existing PostgreSQL containers
remain running and healthy. [The final cleanup readback](evidence/research/rex008-preparation-2026-12-27/local-cleanup-final-3a5cd7a.json)
records that action; earlier cleanup receipts remain historical evidence.
