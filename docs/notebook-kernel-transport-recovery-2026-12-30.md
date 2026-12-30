# Bounded recovery of a stalled qualification connection

The [PR160 native notebook failure](https://github.com/qtrpartners/jarvis/actions/runs/52839366384/job/163568797612)
at c25574c occurred before quota code execution. One WebSocket received three
IOPub status messages but no matching shell reply after22 metadata probes in
45seconds. The actual kernel remained idle and responded to fresh authenticated
Hub/direct-backend connections in0.045/0.078seconds. Its captured memory/PID
events show no exhaustion; owned containers, networks and home images were removed.

## Diagnosis and reproduction

The fixture assumed that its initial connection could establish readiness. It
kept probing that one connection until the entire budget expired, despite the
same kernel being reachable through a fresh connection. This is a client
recovery defect. The underlying Jupyter/ZMQ trigger is not attributed to a
particular upstream bug, resource exhaustion or dashboard authorization change.

An authenticated standalone Jupyter reproduction in an isolated cached Linux
ARM64 container produced the identical signature without a Hub or proxy: one of
299 connections failed at45.16seconds; a fresh metadata connection to that kernel
replied in0.042seconds. The five transport packages match the lock exactly.
The cached image is used only for component transport diagnosis and is not the
patched application image or an architecture/provider acceptance claim. A
macOS loopback run of90 connections did not reproduce the failure.

## Fixture correction and controls

After five seconds without complete readiness, replace the metadata-only
connection once, using a new connection identity and the same kernel and token.
The replacement uses only the remaining original45second readiness budget.
It must receive a matching shell reply and actual IOPub traffic before any user
code is sent. Reset readiness observations across connections. Preserve
authentication/origin and direct task routing. Count replacements and successful
readiness recovery in the controlled qualification record.

Execution is still sent once and requires its matching reply/completion marker.
There is no connection replacement or execution replay after code has been sent.
Persistent failure keeps the required failure and active diagnostics; sockets
and kernels retain their existing cleanup. No production module, dependency,
resource quota, lease or execution timeout changes.

The original helper fails the deterministic regression control. All22 focused
readiness/diagnostic/transport tests pass with the correction, including
persistent failure, incomplete/unrelated replies, rejection of late readiness,
failure observation before close and no execution replay. In the same Linux
reproduction, all300 post-fix connections pass. Three naturally stalled
connections recover in5.76/5.718/5.167seconds, before execution, within the original
budget. Both task servers/kernels and their isolated containers are removed.

[Natural failure](evidence/research/dash006-kernel-transport-fix-2026-12-30/LINUX-BEFORE.json),
[post-fix recovery](evidence/research/dash006-kernel-transport-fix-2026-12-30/LINUX-AFTER.json),
[controls and boundaries](evidence/research/dash006-kernel-transport-fix-2026-12-30/VALIDATION.json).

Fresh exact-head CI remains required before source-only merge approval. These
local results do not qualify Safari/private-GCP clients, production capacity,
physical recovery, production deployment or full DASH-006 acceptance.

## Subsequent CI boundary

At8ce5cf2, the actual native notebook job passes its full lifecycle, quota,
revocation, retained-kernel restart and recovery checks with complete cleanup.
Its transport counters are zero: this particular CI attempt did not need a
replacement. The three natural recoveries above were observed in the Linux
component reproduction. [Actual notebook result](evidence/research/dash006-kernel-transport-fix-2026-12-30/CI-NOTEBOOK-PASS-8ce5cf2.json).

The same CI set has a separate collaboration restore409 before invoking the
kernel helper. Its exact cause is not established; no restore behavior change or
retry bypass is proposed. A test-only Hub wrapper preserves the original
decorated handler and exception, and records only a whitelisted stage, exception
category and SQLSTATE on409. A failure-only scoped metadata query records the
document epoch/state and session-status counts, without notebook/backup contents
or arbitrary exception text. Three diagnostic controls pass; combined focused
validation is25 tests. The next full CI run is instrumented for this separate
failure; a passing repeat would not prove its cause was fixed.
[Retained collaboration failure](evidence/research/dash006-kernel-transport-fix-2026-12-30/CI-COLLABORATION-BLOCK-8ce5cf2.json).
