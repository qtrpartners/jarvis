# Dashboard release qualification — December 28 UTC

Status: DASH-002 has native component evidence. Ten active viewers now pass cold
readiness, but warm p95 fails. Full load, service, provider and pilot acceptance
remain open; component timing and measured host/resource diagnostics are next.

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
