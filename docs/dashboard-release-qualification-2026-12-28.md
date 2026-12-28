# Dashboard release qualification — December 28 UTC

Status: DASH-002 has native component evidence. Ten active viewers now pass cold
readiness, but warm p95 fails. Full load, service, provider and pilot acceptance
remain open; the asynchronous authority continuation needs its own passing run.

## Latest load checkpoint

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

Dashboard rollout still needs its own approved working dates, exact qualified
deployment, provider identity/ingress/storage and conservative regional cost upper
bound within the retained combined USD 25 envelope. No paid dashboard cohort,
frozen editor change, production promotion, owner acceptance or provider maturity
change occurred in this continuation.
