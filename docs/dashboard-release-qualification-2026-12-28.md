# Dashboard release qualification — December 28 UTC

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


Latest source `d50690b` passes all three native CI cases, five ten-viewer batches
and 46/46 PR checks. Five repeated fixed-GCP-host batches also pass at
1.367–1.411 seconds against the unchanged two-second gate. See the
[approved deployment, public TLS reference and provider recovery record](dashboard-gcp-qualification-2026-12-28.md).
The first full-host recovery failed at 19m44s; its live retest is separately
measured. Human review and integration are complete; actual pilot days and acceptance remain open.
Earlier results below retain their original source and failing/passing scope.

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

## Confirmed unpublish correction; response gate still open

Source `5165a18195e8b1d7b521282431c097c9130ef787`, CI merge
`72cd468950bda405cb83221a37b3817c7b4fa258`, image
`sha256:2e09c97294ea883147ce47503092fcd60cf84222f5cd98ff1f4dc3ac3ebfc243`.
[Workflow 52250341510](https://github.com/qtrpartners/jarvis/actions/runs/52250341510)
passes two-viewer and actual release-transaction cases. The stronger load flow
now confirms owner HTTP unpublish stops all eight retained peers, durable retry
preserves its version, and cleanup leaves **zero containers, networks or homes**.
Group/source revocation takes **2.347 / 1.048 seconds**, preserving nine/eight peers.
Publication takes **11.616 seconds**, cancellation **0.455 seconds**, bounded hang
**120.347 seconds**, and independent registry/controller recovery **11.056 seconds**.
[Original reports and provenance](evidence/research/dash002-2026-12-28/source516-provenance.json)
retain the exact result.

The load case still fails original warm p95 at **2.556 seconds**. Visible-DOM
maximum is **2.166 seconds**, also exceeding two seconds. All ten queries complete;
maximum cold readiness is **26.854 seconds** and the eleventh admission is denied.
No threshold is relaxed and a passing functional sequence does not pass load.

Full sequential local regression: **1,189 passed, 27 skipped** in 403.75 seconds.
One minimal-dependency CI collection failure was the new test importing optional
Docker dependencies. The separate test correction verifies six checks with those
dependencies and clean collection skip without them; workspace CI still runs them.

Follow-up retains failed preparation as stopping until resource, credential and
admission cleanup completes; reconciliation retries it immediately even without
a container. Native authorization batches the same binding,
account, running/active-release and current audience/data predicates into one
fresh SQL snapshot; human identity/policy validation still executes. Registry
setup batches unchanged timeout/search-path settings and controller/RLS safety
checks. No cross-request authority cache is introduced. A new native run is
required to assess this correction and its actual response time.

## Active-unpublish correction

Source `d556b3c2526be1ed3aaa45a3826b9dcbc9beea0a`, CI merge
`ddd53e879414e0131c7669a13666e51adc889a86`, frozen image
`sha256:7d6b830893e246c782cf8884a281fa350cf7021bdaabb94e4759df14c4ff1d36`.
[Workflow 52246677444](https://github.com/qtrpartners/jarvis/actions/runs/52246677444)
passes the two-viewer and release-transaction cases. The stronger load case
preserves nine peers after group revocation in **2.082 seconds** and eight peers
after source revocation in **0.953 seconds**. Owner HTTP unpublish then returns
500: overlapping cleanup reaches Docker's removal-in-progress conflict. Cleanup
leaves two networks and two homes, so it fails independently of performance.
[Unchanged original reports and hashes](evidence/research/dash002-2026-12-28/sourced556-provenance.json)
retain the failed result.

Original warm p95 is **2.520 seconds**; corrected visible-DOM diagnostics are
2.030–2.434 seconds. Both exceed two seconds. Locator polling alone cannot
explain the miss. No threshold or measurement boundary has been relaxed.

The correction coordinates dashboard reconciliation with a native advisory lock,
skips destructive work for already terminal sessions, confirms container absence
through a bounded removal-in-progress race, and waits for actual viewer cleanup
before unpublish reports success. Ephemeral resources and projected credentials
must disappear before admission release. Interrupted firewall removal is retryable;
a missing network with a remaining firewall chain is still unresolved. Native
regressions cover overlapping reconcilers, lock failure, unpublish retry and
retained admission on cleanup failure. A new actual Linux/image/browser run is
required before crediting this correction.

## Passing native component checkpoint

Repeat qualification at `3515567` preserves the same application code but fails
the original warm gate at **2.068 seconds** before the stronger peer cases.
[Original reports and provenance](evidence/research/dash002-2026-12-28/source351-provenance.json)
retain this repeat failure; the passing `a87e7f6` result below does not erase it.
The follow-up collects independent peer/unpublish checks before applying the same
p95 assertion, so a performance miss cannot suppress functional evidence. It also
corrects the optional DOM observer to search nested elements/open shadow roots.
Local pinned-renderer markup calibration verifies that observer; the original
locator/input metric remains the qualification gate until native comparison.

Source `a87e7f6b2bf9da6cec7b7806e5491ead94b73936`, CI merge
`426624374165bd26ac041a714899c9773a3d5e9e`, frozen image
`sha256:7a58bc0b12f69313f482b484382578055ca341d2d8d01d66e060c93f12d07834`.
[Workflow 52241664887](https://github.com/qtrpartners/jarvis/actions/runs/52241664887)
passes all three actual Linux/image/browser cases in 498.54 seconds. The
[three unchanged reports and hashes](evidence/research/dash002-2026-12-28/sourcea87-provenance.json)
retain their exact fixture/image/lock/inventory scope.
All **46 PR checks pass** at this source; the CI merge/source trees match. Two
initial jobs failed fetching the same pinned public `ggstyle` dependency with
HTTP 403 before tests/build completion. Each passed its one same-source retry;
pins, access settings and authentication were unchanged. Their original job/run
identities remain in provenance.

| Gate | Actual result |
|---|---|
| Ten viewers | Ten distinct running native sessions, one simultaneous query each; eleventh shared admission denied |
| Original warm p95 | **1.98630218 seconds**, passing the unchanged two-second locator/input boundary |
| Cold readiness | Maximum **24.800 seconds** across the ten-viewer cohort |
| Post-load group/data revocation | **0.570 / 1.138 seconds** with the two retained viewers; the unaffected peer remains usable |
| Actual publication | **10.725 seconds**, authenticated notebook and deterministic governed-query readiness before activation |
| Failure/cancellation | Unhealthy candidate preserves accepted service; cancellation **0.351 seconds**; hanging candidate stopped in **120.328 seconds** |
| Release management | Owner status, peer-management denial, update, current-grant rollback, unpublish and durable retry pass |
| Independent registry/controller recovery | **11.399 seconds**; owned schema destroyed/restored, stale grants blocked, post-backup revoke reapplied, controller root replaced and exact source reproduced |
| Cleanup and charges | Zero owned containers/networks/homes/projected credentials; admission counts and charges retained |

The actual runner has four CPUs/affinity CPUs and 16,464,269,312 bytes RAM.
Trusted query intervals are 0.601–0.779 seconds; viewer CPU is 0.148–0.158
seconds with zero throttling. This is one ten-query batch, not a soak or five-day
pilot. The optional visible-DOM diagnostic is null for all ten native views and
supplies no measurement; it was not used to pass the original gate. The numeric
targets, original assertion and all prior failures are retained.

The follow-up fixture retains all ten viewers through group revocation, requires
nine peers to survive, removes the first viewer's source grant while eight load
peers survive, then requires owner HTTP unpublish to stop all eight. It uses the
same five-second revocation and original load gates. The stronger `d556b3c` run above supplies peer revocation evidence but fails active
unpublish; the `a87e7f6` report does not cover that case.

## Previous correction checkpoint

Source `13c8b19`, CI merge `4a1eb64a6e6180174e77520bbcfdd9433d3df501`, image
`sha256:e3ef464428d33273983e46aa2800400ad97d7ae029cacf9c151ee6a33eb586b0`.
[Workflow 52237881648](https://github.com/qtrpartners/jarvis/actions/runs/52237881648)
again passes release/recovery and two-viewer cases. Warm p95 improves to **2.509
seconds**, still failing the unchanged two-second gate. Widget HTTP is 0.444–0.629
seconds; ten paired governed-query intervals are 0.920–1.100 seconds; viewer CPU
is 0.191–0.203 seconds with zero throttling. All cold starts meet the target, the
eleventh admission is denied and cleanup is zero.
[Original reports/provenance](evidence/research/dash002-2026-12-28/source13-provenance.json)
retain this failure and exact scope.

The next correction combines the same role/schema/RLS/table/maintenance safety
predicates into one current SQL statement; identity, grant, policy and source
rechecks remain. The worker reuses a bounded single HTTP transport while every
query event still authenticates and checks authority. No row or permission cache
is introduced. Local regression: 360 passed, five prerequisite skips.

The next report also pairs the original locator time with a read-only visible-DOM
timestamp. The latter starts in the renderer **before** the original Python input
boundary; it is diagnostic only and cannot pass the gate. A controlled local
browser calibration observed a 1.352-second DOM change at 1.792 seconds through
the locator. Missing DOM measurements remain null. The original response gate
and all numeric budgets remain unchanged pending native comparison.

## Measured hot-path correction

Source `98da099`, CI merge `d3b83ad5274b0a173ef57c60174c10af0f2d2b63`, image
`sha256:aa1686450b896a4c968d15e2cc22a90a9e56a3cd62c0e3cb3689daf789f4a882`.
[Workflow 52233683734](https://github.com/qtrpartners/jarvis/actions/runs/52233683734)
passes two-viewer and release/recovery cases. Its unchanged load gate fails at
4.151-second warm p95. Ten sessions stay running, all cold starts are within
30.431 seconds, the eleventh is denied and cleanup is zero.
[Unchanged reports and provenance](evidence/research/dash002-2026-12-28/source98-provenance.json)
retain the complete diagnostic result:

| Boundary | Actual measurement |
|---|---|
| Runner | Four CPUs/affinity CPUs, 16,759,283,712 bytes RAM |
| Native authority | 0.0586 seconds singly; 0.1156–0.2483 for ten concurrent requests |
| Widget HTTP | 0.7252–1.0416 seconds |
| Ten paired trusted query audit intervals | 1.836–2.269 seconds; includes final event authorization |
| Viewer CPU | 0.300–0.318 CPU seconds during the measured resource interval; zero cgroup throttling |
| Viewer memory | 461,737,984–468,414,464 bytes |

Local SQL-only profiling found 22 connections per two-input governed evaluation.
The correction reuses at most eight idle, matching PostgreSQL connections inside
one evaluation, resets session state between leases and closes every physical
connection before final permission/result disclosure. It keeps every native
identity, role safety, grant, policy and source check; it retains no decision,
row or connection across evaluations. A real SQL comparison uses four connections
and produces identical metrics. Native tests also deny changed credentials,
revoked grants and newly unsafe authority roles on reused connections.

Hub native reads and scope synchronization move off its shared event loop; ORM
scope updates stay on it. Backend events check the bound account/current viewer
and write audit in one native transaction. HTTP identity/proxy preparation share
one fresh request check; new HTTP handlers and socket events/rechecks still
authorize freshly. The original p95/cold/query/revocation gates remain unchanged.
The correction needs a new exact-image native run; these SQL results establish
no passing load, provider or pilot gate.

## Diagnostic checkpoint

Source `8172a20`, CI merge `3565ad99872145cb4f2b7e17098898d71e82761e`,
[workflow 52231655379](https://github.com/qtrpartners/jarvis/actions/runs/52231655379):
two-viewer and transaction cases pass again; 45 checks pass and the diagnostic
load case fails before its widget trial. Actual runner: four CPUs/affinity CPUs,
16,760,320,000 bytes RAM. Native Hub authority takes 0.0852 seconds singly and
0.1543–0.3159 seconds for ten concurrent requests. The diagnostic used an
unsupported DockerClient context manager. `contextlib.closing` fixes this; the
exact pinned SDK's stats collection/closing was verified on the task-owned local
container before rerun. No missing widget/worker/CPU measurement is inferred.
[The unchanged reports and artifact provenance](evidence/research/dash002-2026-12-28/source817-provenance.json)
retain this fixture failure separately from the warm p95 failures below.

## Performance reassessment after three load attempts

Source `6823c0560bdbce7d5303a2999261ba4f7e0cbd02`, CI merge
`b77fe47f9235798dcc667c744c4cadaca1a53523`, image
`sha256:1a7534dee601d92c51b139fe3fac8111521e7291793b51479a441a75b2a9d615`.
[Workflow 52228324433](https://github.com/qtrpartners/jarvis/actions/runs/52228324433)
again passes two-viewer and release/recovery cases. Ten viewers remain running,
all cold starts are within 43.983 seconds and the eleventh admission is denied,
but warm p95 fails at **7.345 seconds**. Source `6823c05` has 45 passing checks
and this failed load check. The unrelated tenancy lane first failed kernel metadata
readiness, then passed its single same-source rerun with no code or budget change.
[Original reports and provenance](evidence/research/dash002-2026-12-28/source682-provenance.json)
preserve both failures and their scope. No passing load result is inferred.

The three attempts isolate a resolved cold-admission failure and two unresolved
warm-response failures. Threading the authority work alone has not established
the target. The next pass is diagnostic: record actual runner CPU/affinity/memory,
single and ten-concurrent native authorization latencies, actual widget HTTP
durations, paired trusted query-start/finish times and container CPU/throttling/
memory aggregates. No query values, tokens or raw logs enter these aggregates.
The fixed ten-query widget trial follows this declared component measurement;
its original response boundary and two-second p95 gate remain unchanged.
Use the resulting split to select a correction or a measured host/capacity decision
before another optimization. No cloud resource or larger paid runner is selected.

## Previous load checkpoint

Source `175a9f529e5faeba06cddfd679251dee991ce646`, CI merge
`523b441eeeaa1b7e939e0343d496e25e4a9bf478`, image
`sha256:cc486ba5f50a404a2b9369c2f5af82d86389db3651394ac4fcc533d54fdabe64`.
[Workflow 52226409944](https://github.com/qtrpartners/jarvis/actions/runs/52226409944)
passes two-viewer and transaction cases again. The
[original failed load report](evidence/research/dash002-2026-12-28/source175-load-failed.json)
records ten distinct running sessions, all cold starts within 31.253 seconds,
the eleventh admission denied, and warm p95 **3.981 seconds**, exceeding the
unchanged two-second target. Ten actual activity rounds prevented idle expiration;
all task-owned resources were removed. This is a failed load qualification.

The [original transaction](evidence/research/dash002-2026-12-28/source175-release-transaction.json)
records publication 9.994 seconds, cancellation 0.430 seconds, hanging-candidate
termination 120.288 seconds and independent registry/controller recovery 11.152
seconds. [Provenance](evidence/research/dash002-2026-12-28/source175-provenance.json)
binds the three unchanged reports to the exact artifact. Synchronous native session
authorization and query-audit writes shared the Hub event loop. The continuation
dispatches these to worker threads while retaining fresh native checks and keeping
Hub ORM/scope state on the event loop. It adds no permission cache or relaxed target.

## Previous checkpoint

Source `95e6633a09594ed223a64d3d3b38dffd69445df6`, CI merge
`0465b73f7312be6370bc0dd579ef47ec95278a75`, frozen core image
`sha256:46de0bd1acae21a81ed2efc81d12fc841c58aedbdc245b5ea14376490353ac8a`.
[Workflow 52222945581](https://github.com/qtrpartners/jarvis/actions/runs/52222945581)
passed both PostgreSQL joined journeys and the run-mode prototype. The managed
Linux job passed the two-viewer and release-transaction cases and failed the
ten-viewer cold-start case. That source had 45 successful checks and this one
failed check; it is not a complete green revision.

[Provenance and report hashes](evidence/research/dash002-2026-12-28/provenance.json)
identify the original controlled CI artifact. The three reports remain unchanged.

| Case | Actual result | Scope |
|---|---|---|
| [Two viewers](evidence/research/dash002-2026-12-28/source95-two-viewers.json) | Direct/group access, independent widgets, third-user/copy denial, owner HTTP status, peer-management denial and idempotent HTTP unpublish pass | Native PostgreSQL, Linux and Chromium |
| Readiness/revocation | Cold 27.425/32.336 seconds; group revoke 1.978 seconds; source-policy revoke 1.050 seconds | Exact image/browser slice |
| [Release transaction](evidence/research/dash002-2026-12-28/source95-release-transaction.json) | Initial publication 14.193 seconds; unhealthy update preserves release; update/rollback/unpublish and retry pass; cancellation 0.502 seconds; hanging candidate stopped in 120.329 seconds | Actual image, sealed source, authenticated readiness and deterministic governed query |
| Independent recovery | Destroyed owned authority schema; restored independent dump; blocked stale grants and reapplied post-backup revocation; discarded controller root and recovered exact retained source; restore/readiness 15.271 seconds | Local native registry/controller recovery, not cloud VM/managed SQL acceptance |
| Cleanup | Zero owned containers, networks, homes or projected credentials; admission counts/charges survive restore | Actual controlled fixture cleanup |
| [Ten-viewer attempt](evidence/research/dash002-2026-12-28/source95-load-failed.json) | Extra viewer slider absent after 120 seconds; first viewers left idle during cold burst; zero cleanup residue | Failed; no ten-viewer success or warm p95 inferred |

Native collaboration also passes at this source, including offline convergence
and recovery. PR #154 at `ac67ff476803ae92e5f91294a2182754878fb412` remains
the unmerged prerequisite. Its native grant/HTTP/WebSocket controls, edit-only room
and epoch/snapshot recovery were reviewed; this supplies no human approval or merge.

## Cold-admission continuation

The failed attempt combined eight cold starts with no ongoing widget activity for
earlier viewers. The continuation seals two cold slots, returns bounded busy for
excess startup and holds a native slot until a governed query finishes. Claims
share the existing project lock. Query-audit forgery remains denied.

The revised fixture admits users steadily, keeps opened viewers active through
real widget queries and then measures ten simultaneous queries. Targets remain
120-second cold readiness, two-second warm p95, 30-second query timeout and
five-second revocation. No synthetic activity marker or relaxed threshold replaces
measurement. New native evidence is still required.

## Editor pilot readiness and remaining rollout

JPR-030's LaunchAgent is registered for December 28–31 and January 4 at 10:00
America/Indiana/Indianapolis, with January 5 retirement. All six frozen runner
hashes match. A read-only cloud lookup confirmed the registered RUNNING instance
and its two disks. Its accepted digest remains
`sha256:8979eca260c7a05b4e1135331a517c4740667f1953aa44b8b5abcb30baf3e76e`.
Readiness checks and CI measurements count as no pilot days; review remains pending.

Joshua approved the separate dashboard pilot on December 28–31, 2026 and January
4, 2027, matching the editor calendar. Its observations and acceptance remain
separate. Dashboard rollout still needs the exact qualified deployment, provider
identity/ingress/storage and conservative regional cost upper
bound within the retained combined USD 25 envelope. No paid dashboard cohort,
frozen editor change, production promotion, owner acceptance or provider maturity
change occurred in this continuation.
