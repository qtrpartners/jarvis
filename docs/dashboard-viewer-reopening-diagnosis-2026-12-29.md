# Updated dashboard viewer reopening: confirmed cause and correction

December29 latest follow-up: all50 PR checks pass. The owner-approved instrumented
run stops on an old-route request timeout before reopening; the earlier POST500
remains unresolved. Confirmed harness timing/authorization-contract corrections
pass59 focused checks/two subtests but have not replayed on GCP. Cleanup/stop/
restoration pass; aggregate use is3719/4800s after the explicitly approved time
extension. That one-start approval is consumed. Native macOS Chrome's local
normal-TLS prerequisite now passes; its private-GCP journey remains open.
See the [current qualification and merge disposition](dashboard-candidate-qualification-2026-12-29.md).
Earlier results and pending statements below describe their original checkpoints.

The private-GCP Firefox failure is a stale Hub readiness decision after release
activation. The original managed GET reaches the Hub, which sees its old spawner
as ready and returns302. Native authority already rejects that session as no
longer the current release/version, so the viewer returns403. No Open form or POST
occurs on that original reopening. The browser waits for a slider until the
unchanged120-second deadline. This is a confirmed controller defect.

The [controlled trace](evidence/research/dash006-reopen-diagnosis-2026-12-29/)
retains the original failure, boolean-only Hub observations, source bindings and
cleanup receipts. The test-only observer calls the original handlers unchanged;
it exports no session IDs, usernames, URLs, cookies, query data or SQL records.
The browser report binds source `d50690b81d07510b22980cb3d6c93a938ac43031` and
the retained core image `sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.

## Evidence that distinguishes the cause

| Observation | Result |
|---|---|
| Original updated-viewer managed GET | Hub302, then viewer403 in0.289s |
| Hub state before and after that GET | ready=true; pending=false; native session current=false |
| Original form/POST | No Open button and no POST; slider absent at120.027s |
| Public status | Incorrectly running before reopening; stopped after reconciliation |
| Fresh login after reconciliation | Updated viewer and default governed result ready in28.248s |
| Simultaneous same-account comparison | Other POST receives409 while startup is pending; diagnostic only |
| Paced real widget targets |0.893s and1.789s; both intermediate governed results observed |

The concurrent comparison is not independent-viewer qualification and does not
erase the original failure. Initial two viewers, normal TLS, individual/group
independent state, third/copy-route denial and reconnect pass in this focused run.
Rollback and live revocation qualification are not reached.

## Correction and verification boundary

`jobs/common/dashboard/hub.py` now checks fresh native session authority before
treating a Hub spawner as a ready current viewer. GET renders the existing POST
form for a stale session and performs no stop/start. An authorized POST waits
for the old viewer's supervised cleanup before spawning the current release.
Cleanup and startup share the original cold-readiness deadline. Status reads
also report stale viewers as stopped. Authority outages return503 without
destroying a viewer, concurrent replacement returns409, and grants are checked
again after cleanup and startup.

Local dashboard tests pass112 cases, with45 SQL/native fixtures skipped on this
macOS host. The focused Hub/reopening subset passes18 cases. Ruff passes and
`mypy jobs ctl` passes146 source files. The native Chromium, actual Chrome and
Firefox fixture now includes owner HTTP update and rollback, old-route denial,
and reopening both viewers with their default governed result. Those browser
checks require fresh CI execution; local unit results do not qualify them.

The first candidate `7a6f5b3` passes49 checks, including the complete native
Chrome and Chromium suites. Firefox reopens both updated viewers in27.758s and
31.546s, then its rollback test expects403 from an old route that returns503
during cleanup. Its load, release-transaction and cleanup checks pass. This
test assertion failure remains retained, not rerun without a correction.

The revised test independently proves each session is authorized200 before
deployment and forbidden403 afterward, then checks the old route is unavailable
(403 or503). Both authority and route checks retain one five-second deadline;
503 never substitutes for native authorization denial. Nine unit cases cover
all native/route combinations. Local dashboard validation now passes121 cases
with45 fixture skips; Ruff and production type checks still pass. The controller
bytes are unchanged by this test correction. A fresh candidate CI run remains
required. [First failure and correction bindings](
evidence/research/dash006-reopen-diagnosis-2026-12-29/CI-ASSERTION-CORRECTION.md)
preserve that distinction.

The unchanged Firefox replay at `d1e8cf0` passes login but reaches a new409 on
the managed GET during update cleanup. Native denial and both old-route checks
pass. The original and replay failures remain separate. This confirms a cleanup
race in the first correction's readiness observation, not a repeated login
failure. No further unchanged retry is requested.

The third correction renders the GET form when a readiness snapshot changes.
Authorized POST waits for an in-progress stop within the same cold-readiness
deadline, rechecks grants, and continues to reject concurrent starts. Shared Hub
reconciliation claims its stop before yielding to proxy deletion, preventing
another request from beginning a conflicting stop/spawn. Three race regressions
fail against the prior controller and pass with the correction; additional
tests cover waiting for cleanup, timeout, revocation and releasing a failed
stop claim. Combined local dashboard/workspace/collaboration validation passes190
cases with65 fixture skips; Ruff and production type checks pass. Fresh native
CI is required before GCP qualification. [Race correction and custody](
evidence/research/dash006-reopen-diagnosis-2026-12-29/CLEANUP-RACE-CORRECTION.md)
bind both changed controller modules and preserve earlier manifests unchanged.

The third pass's minimal centralized environment exposes two new tests importing
the optional Workspace Hub without DockerSpawner installed. Reassessment confirms
an optional-test dependency error, not a controller failure. Those two tests now
declare that optional dependency, matching existing workspace tests; both new
regression files are explicitly included in the PostgreSQL16/17 lanes that install
workspace dependencies. All27 focused cases run and pass with the dependency;
the controlled minimal check skips exactly the two optional cases. Runtime bytes
are unchanged. [CI dependency reassessment](
evidence/research/dash006-reopen-diagnosis-2026-12-29/CI-DEPENDENCY-REASSESSMENT.md)
retains the failed minimal check and the precise coverage boundary.

All three native suites on the corrected controller `fb8ee1f` now pass: nine
native cases across Chromium145.0.7632.6, Chrome159.0.8154.112 and Firefox146.0.1.
Firefox reopens both viewers after update in31.447/29.841s and rollback in
29.791/31.466s. Exact native denial and zero-resource cleanup pass for every
browser. The [verified reports and controller hashes](
evidence/research/dash006-reopen-diagnosis-2026-12-29/ci-native-controller-clearance.json)
remain distinct from final-head CI and private-GCP acceptance. The following
CI-only dependency correction preserves those controller bytes. A macos-26 host
job is separately cancelled before any step runs because no hosted runner is
acquired; its capacity annotation does not count as a passing check.

The correction changes the Hub controller source. It is a new candidate, not a
passing claim for the frozen controller. Full private-GCP qualification remains
paused until candidate CI/review is complete and a new exact-subject run is
prepared. Windows remains held; Safari automation remains owner-confirmed
Disabled. Full DASH-006 and explicit owner acceptance remain open.

## Bounded execution and cleanup

One additional start of the same retained VM is used. A Compute API timeout
interrupts setup and its first stop attempt. Setup resumes inside that same
lease without another start or a changed deadline. The original timeout receipt
is retained; the recovered receipt inherits its error fields, which describe
that transport failure, not the later browser cause.

The conservative execution window is755 seconds, making2095 seconds across
four starts against the existing3600-second envelope;1505 seconds remain.
The USD2 incremental cap, original1800-second provider STOP policy and disabled
automatic restart are unchanged. No new VM, firewall, role or billing change is
created. Invoice cost is not measured.

Final readback verifies VM TERMINATED, observer override removed, service
unpublished, zero live registry sessions and zero owned viewer/client containers,
networks and viewer home images. Task images and operation directory are removed.
The retained backup is not downloaded or parsed. January retention and prior
fixed-host load/physical recovery evidence are unchanged.
