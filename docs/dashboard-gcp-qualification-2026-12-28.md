# DASH-005 fixed GCP qualification — December 28, 2026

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


Status: fixed-host component and private-TLS ten-viewer load pass at source
`d50690b81d07510b22980cb3d6c93a938ac43031`. Corrected live clean-host recovery
passes five-minute RPO and fifteen-minute RTO. Human-approved #154 then #156 are
merged and main exactly matches the qualified tree. Idle cleanup, reconnect and
release controls and the complete observer rehearsal pass. Post-merge CI
correction #157 is now explicitly approved and integrated with all 46 PR checks
passing. All 46 fresh-main checks pass after the retained one-time functional debug replay;
the observer still rechecks the actual reviewed main before every launch. Five actual dashboard observations and explicit final
acceptance remain open. Earlier failing results remain retained.

## Approved deployment and identities

The [regional approval and complete quote](dashboard-pilot-cost-readiness-2026-12-28.md)
reserve USD 11, preserve USD 5 cleanup and leave USD 9 uncommitted within USD 25.
The modeled bound is USD 10.9595 including ten percent contingency; it is not
measured invoice cost. Nine aggregate node-hours include preparation, failure,
recovery and all five one-hour pilot windows. Existing resources/editor are unchanged.

Project `qtr-jarvis-stage`, zone `us-central1-a`, task `dash005-20261228`,
`e2-standard-16` (16 vCPU/64 GiB), static internal `10.253.120.10`, private
`dash005.jarvis.internal` plus wildcard viewer origins, IAP-only access, private
registry and independent retained SQL/Hub/object assets. The task TLS version is
`projects/793552056690/secrets/dash005-20261228-tls/versions/1`; its public
[certificate/CA/SPKI reference](evidence/research/dash005-gcp-2026-12-28/tls-reference.json)
is scoped to clients, with no global trust change. Certificate SHA-256 is
`1a1719f65ff5ce2ca158d5813ea5217375397b4a64b34445534bc56bca315059`.

Tracked source tree `778908cd7de6292b919e88f0177ae0cb703ca707`, archive SHA-256
`d7bcdaba97d7f2b70d7329e9add66abfa6e0b7c7e1bf335a7ba969ed2632c8a4`, bootstrap
image ID `465107010870868871`. Frozen runtime:
`us-central1-docker.pkg.dev/qtr-jarvis-stage/dash005-20261228/core@sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
[Build manifest](evidence/research/dash005-gcp-2026-12-28/build-manifest.json) records
profile/lock/inventory identity. The CI image ID is a separate build; do not
substitute it for the Artifact Registry manifest digest.

## Repeatable fixed-host component performance

All three native Linux/browser cases passed in **717.14 seconds** on instance
`5560068375853391398`, boot `fa7b4ba1-b971-44e9-843d-2cafa18fb6e9`. Ten distinct
viewers each issue one in-flight query; all five batches use the unchanged
input-to-visible-locator boundary and **two-second p95** gate:
**1.366678 / 1.411396 / 1.391970 / 1.388474 / 1.382038 seconds**.
No threshold, percentile or concurrency was relaxed. Full original
[load](evidence/research/dash005-gcp-2026-12-28/dashboard-native-load.json),
[two-viewer](evidence/research/dash005-gcp-2026-12-28/dashboard-native-slice.json),
[release transaction](evidence/research/dash005-gcp-2026-12-28/dashboard-release-transaction.json),
[JUnit](evidence/research/dash005-gcp-2026-12-28/native-linux-tests.xml) and
[host proof](evidence/research/dash005-gcp-2026-12-28/provider-load-proof.json)
retain cold/capacity, current grants, candidate failure/cancellation/hang, release
management, cleanup, audit and phase timing evidence. This first fixed-host run
uses loopback native ingress; private TLS/provider readiness is separately recorded.
It is preparation, not a dated pilot observation or provider/client matrix acceptance.

## Provider host and registry recovery

The first physical replacement began **13:50:46.994440 UTC**. Fresh host restore
recovered SQL, blocked stale grants, replayed the post-backup revocation, retained
charges and obtained a fresh native operations review/readiness before activation.
Authenticated Alice widget readiness with Bob denied completed **14:10:31.024143**:
**1184.029703 seconds (19m44s), FAIL against 900 seconds**. Earlier failures in
bounded archive-link handling, offline package acquisition, restored key ownership
and required reactivation are preserved. The original disk was unavailable during
restore; it was attached read-only only afterward for evidence and then removed.

The corrected live retest shares the same one-hour recovery reservation, with
an absolute **14:51:21 UTC STOP**; it adds no node-hours or pilot reservation.
Before fault, real individually authenticated viewers had independent widgets
and a continuing verified activity heartbeat. A fresh immutable SQL/Hub snapshot
was committed, then Bob's membership was revoked in a separately retained desired
state journal. Replacement began **14:28:25.021128 UTC** with snapshot age
**31.189020 seconds**, within the **300-second RPO**. New instance
`6932748118452587709` has only a clean `dash005-20261228-validation` boot disk;
the previous recovery disk stays detached throughout restoration. The RTO clock
continues through provisioning, restore, current-authority reconciliation, fresh
candidate readiness, HTTPS and authenticated metric reproduction.

Authenticated readiness completed **14:34:20.607204 UTC**: full measured RTO
**355.586076 seconds (5m55.59s), PASS against 900 seconds**. Conservative client
receipt elapsed **485.889996 seconds**, also below 900; the replacement host
reports synchronized NTP. The same reviewed metric hash is reproduced, Alice is
allowed, Bob is denied, pre-reconciliation grants are blocked and historical
admission counts/charges remain retained. Fresh native review and actual
candidate readiness precede reactivation.
[Measured result](evidence/research/dash005-gcp-2026-12-28/live-recovery-result.json),
[registry proof](evidence/research/dash005-gcp-2026-12-28/live-restoration-proof.json),
[authenticated readiness](evidence/research/dash005-gcp-2026-12-28/live-restored-readiness.json)
and [pre-restore disk inventory](evidence/research/dash005-gcp-2026-12-28/live-replacement-before-restore.json)
retain the separate evidence. The old disk was not attached to obtain service.
## Private-TLS load, idle and release controls

The first attempts timed out before full cohort readiness. Diagnosis identified
late real Hub OAuth consent, the existing-session redirect and current widget
state. Harness corrections complete actual consent and observe current state;
authorization, runtime image, concurrency, percentile and two-second gate are
unchanged. [First timeout](evidence/research/dash005-gcp-2026-12-28/https-readiness-first-failed.log),
[retest timeout](evidence/research/dash005-gcp-2026-12-28/https-readiness-retest-failed.log)
and the historical [open-gate record](evidence/research/dash005-gcp-2026-12-28/private-tls-readiness-open.json)
remain retained. Raw private Hub and worker diagnostics stay outside Git.

A separately reserved 30-minute validation starts **15:10:49.738 UTC** on instance
`6192284370663884062`, boot `933cd87c-1c7c-48d7-aa48-186aa35f1d37`. The real
private-TLS cohort completes **15:17:57.189994 UTC**. Its five ten-viewer warm
p95 batches are **1.363647 / 1.357348 / 1.350535 / 1.349002 / 1.383608 seconds**,
all below two seconds. Fifty worker queries match completion audits and fifty
proxy timing records. Browser contexts retain HTTPS verification with the scoped
approved SPKI pin; HTTPX independently verifies the task CA and full hostname.
No authorization, readiness or metric is mocked.
[Original load report](evidence/research/dash005-gcp-2026-12-28/validation-private-tls-load.json)
and [readiness/host identity](evidence/research/dash005-gcp-2026-12-28/validation-load-readiness.json)
retain these measurements.

The same fifty correlated queries retain phase timings across widget requests,
Hub authorization, worker execution and visible result delivery:

| Measured boundary | Minimum–maximum seconds |
|---|---:|
| Widget HTTP request | 0.3128–0.4959 |
| Ten concurrent Hub authority requests | 0.0720–0.1972 |
| Frontend dispatch | 0.324075–0.507979 |
| Worker start authority | 0.144166–0.264991 |
| Evaluation | 0.221171–0.251112 |
| Worker finish authority | 0.119227–0.257408 |
| Worker total | 0.505565–0.695817 |
| Result delivery and DOM observation | 0.006264–0.012107 |

All fifty phase records match trusted audit completion; all ten worker CPU
throttling deltas are zero. These boundaries overlap and are not summed into an
invented latency decomposition. The authoritative capacity result remains the
unchanged input-to-visible-locator p95 on each of five real batches.

Natural **120-second idle expiry** leaves zero live sessions, containers,
networks and home images while publication remains active. Fresh individual
logins reconnect to independent widget states and the same metric hash with
cold readiness **30.762 / 29.879 seconds**.
[Idle proof](evidence/research/dash005-gcp-2026-12-28/idle-cleanup-proof.json) and
[reconnect proof](evidence/research/dash005-gcp-2026-12-28/post-idle-reconnect-proof.json)
record actual elapsed behavior, without accelerating clocks.

Release-control preflight completes **15:35:22.829642 UTC**: a real unhealthy
candidate fails in **18.566 seconds**, preserving the accepted release/version;
actual cancellation takes **1.132 seconds**; successful update and current-grant
rollback pass. [Original operations report](evidence/research/dash005-gcp-2026-12-28/pilot-preflight-operations.json)
is engineering rehearsal, with `pilot_observation: false` and `accepted: false`.
Owner unpublish/durable retry leaves zero owned resources; final backup is
retained and the VM stops **15:39:39.333 UTC**, before its hard deadline.
[Validation cleanup](evidence/research/dash005-gcp-2026-12-28/validation-provider-cleanup-proof.json)
and [stopped VM](evidence/research/dash005-gcp-2026-12-28/validation-stopped-instance.json)
retain the end state. The separate full observer rehearsal uses the reserved
**16:12:01.141–16:42:01.141 UTC** host lease, without consuming a dated pilot slot.

## Full observer rehearsal

The [complete original result](evidence/research/dash005-gcp-2026-12-28/pilot-preflight-full.json)
passes **16:15:19.507994–16:39:24.706518 UTC**. It is engineering rehearsal:
`pilot_observation: false`, `accepted: false`, human review pending. All five
executed harness source hashes match the captured source snapshots.

Actual loss/replacement of the owned SQL registry on the same provider host
passes **RPO 1.181415 seconds / full service RTO 68.217911 seconds**, including
drain, backup, current-authority reconciliation, fresh review/reactivation and
authenticated readiness. Stale grants are blocked, the post-backup revocation is
replayed, reviewed metrics reproduce and historical charges remain retained.
This is distinct from the separately qualified physical host replacement.
[Registry result](evidence/research/dash005-gcp-2026-12-28/registry-pilot-recovery.json)
retains that scope.

Five further private-TLS ten-viewer p95 batches pass at
**1.350198 / 1.354000 / 1.357636 / 1.362347 / 1.365552 seconds**.
The complete ten-viewer phase including admission lasts **331.594 seconds**,
below the approved 900-second maximum. Real third-user and copied-route denial,
group/source revocation preserving nine/eight live peers, actual widget responses
and owner HTTP unpublish/durable retry all pass. The original
[load and operations evidence](evidence/research/dash005-gcp-2026-12-28/observer-private-tls-load.json)
retains all fifty query/audit/proxy correlations and observed operations.

Two fresh viewers then remain active through their original **900-second leases**,
with **75 widget rounds** and no clock acceleration. Both reach terminal `ttl`,
cleanup lag is **1.856622 / 2.281640 seconds**, and expired session tokens are denied.
[Absolute-expiry proof](evidence/research/dash005-gcp-2026-12-28/absolute-lease-proof.json)
records actual behavior. Final
[cleanup](evidence/research/dash005-gcp-2026-12-28/observer-cleanup-proof.json)
leaves zero containers, networks, home images and live registry sessions; 49
historical admissions and resource charges remain retained. A final independent
[backup](evidence/research/dash005-gcp-2026-12-28/observer-final-backup.json)
is committed, with SQL dump 8,549,671 bytes below its 50,000,000-byte cap.

The local stop-command wait times out, retained in the original
[collection result](evidence/research/dash005-gcp-2026-12-28/observer-rehearsal-collection.json).
Subsequent GCP [readback](evidence/research/dash005-gcp-2026-12-28/observer-rehearsal-stopped-instance.json)
confirms TERMINATED and no external IP; provider last-stop timestamp is
**16:40:40.205 UTC**, before the hard deadline. The
[separate verification](evidence/research/dash005-gcp-2026-12-28/observer-stop-verification.json)
preserves this distinction. All five dated pilot lease slots remain unused.

The operator Mac separately verifies the approved hostname and chain with an
explicit task CA through a loopback-bound IAP SSH forward: HTTP 200 and SSL verify
result zero, with no public ingress or global trust change.
[Operator TLS proof](evidence/research/dash005-gcp-2026-12-28/operator-tls-proof.json)
supplies this narrower result. Two-minute immutable backup cadence was active
during the service attempt and retained a final snapshot.

## Physical recovery lease cleanup

Owner unpublish and its durable retry completed **14:48:58.416113 UTC**.
[Cleanup proof](evidence/research/dash005-gcp-2026-12-28/provider-cleanup-proof.json)
records zero owned viewer containers, networks, home images and live registry
sessions, while retaining 13 admission attempts and their CPU/memory charges.
A [final immutable backup](evidence/research/dash005-gcp-2026-12-28/final-backup-reference.json)
was committed after unpublish. The extra detached recovery disk was removed
**14:44:06.537797 UTC**, after read-only evidence retention; only the validation
boot/data disk remains. Aggregate replacement-disk overlap is below one hour.

The VM was stopped **14:50:32.856 UTC**, before the absolute lease deadline.
[Readback](evidence/research/dash005-gcp-2026-12-28/stopped-instance.json) confirms
TERMINATED, one retained task disk and no external NAT IP. All five pilot lease
slots remain unused. Retained storage/registry/DNS still accrue modeled charges;
invoice costs remain delayed, and the USD 5 cleanup reserve remains separate.


## Retention and cleanup schedule

The earlier [resource inventory](evidence/research/dash005-gcp-2026-12-28/final-resource-inventory.json)
measures 17 live backup objects totaling **1,198,674,539 bytes**, within the then-reserved two GiB,
and three OCI index/platform/attestation objects totaling **805,926,348 reported
image bytes**, within six GiB. Those are measured byte counts, not invoice cost.
The later [metadata inventory](evidence/research/dash005-gcp-2026-12-28/current-resource-inventory.json)
records **46 live backup objects / 1,242,197,177 bytes**, the same three registry
objects / 805,926,348 reported image bytes, and one 30-GiB retained task disk.
These are actual byte/identity measurements rather than billing totals.
The current revised backup bound is ten GiB including soft-deleted generations;
compute reservations total nine hours, including all five future pilot hours.
The complete revised estimate is USD 10.9595; the approved USD 11 cap is unchanged.

A separate local cleanup LaunchAgent is registered for **07:00 Eastern**:

| Date | Bounded action | Retention preserved |
|---|---|---|
| January 12 | Delete the 22 exact task infrastructure objects after a fresh delete-only Terraform plan | Seven full days after the final approved January 4 window; independent bucket retained |
| January 19 | Delete only eligible task object generations after validating every name, age and hold | Fourteen-day minimum retention and seven-day soft delete |
| January 27 | Delete the empty bucket only after live and soft-deleted object lists are empty | Within the 720-hour backup horizon when scheduled execution succeeds |

The [registered schedule](evidence/research/dash005-gcp-2026-12-28/retention-cleanup-schedule.json)
and [guarded plan](evidence/research/dash005-gcp-2026-12-28/retention-cleanup-plan.json)
pin exact addresses and script hash. Read-only Terraform preview proposes exactly
22 deletions, preserves the bucket and touches no baseline object. Four guard
tests pass: held/new/unexpected objects block all generation deletion; valid
deletes use generation preconditions; soft-deleted objects block bucket deletion.
An early execution is a no-op. An explicit local `cleanup-hold.json` blocks every
phase. The job retires after all phases complete.

This is a local operator-Mac schedule: it requires the Mac awake, connected and
authorized. A missed/failed cleanup remains an unresolved cost/retention event;
no invoice value or completed cleanup is fabricated. It is separate from a
dashboard pilot observer and leaves the editor schedule unchanged.

## Integration and pilot gates

The [original exact-source CI reports](evidence/research/dash005-gcp-2026-12-28/ci-sourced506/provenance.json)
retain the passing CI scope separately from this deployment.

Joshua Myers explicitly approved #154 at
`ac67ff476803ae92e5f91294a2182754878fb412` and #156 at
`d50690b81d07510b22980cb3d6c93a938ac43031`, subject to the passing physical
recovery condition. Their 42/42 and 46/46 PR checks passed before integration.
#154 merged **15:03:42 UTC** as `9906e0e588866b38f16cbb9019f93ecbebdb3532`;
#156 was retargeted to main and merged afterward, **15:06:19 UTC**, as
`d109dbb594c75d17907590fd6308163c9c6577c7`. The resulting main tree is exactly
`778908cd7de6292b919e88f0177ae0cb703ca707`, matching the qualified source.
[Human approval](evidence/research/dash005-gcp-2026-12-28/human-integration-approval.json)
and [ordered integration](evidence/research/dash005-gcp-2026-12-28/integration-result.json)
retain this decision. The approval was in this conversation; no GitHub approval
review was impersonated. It does not accept the later pilot.

The separate [dashboard pilot](dashboard-pilot.md) uses December 28–31 and
January 4. No dashboard pilot day or acceptance has been recorded; the editor
pilot remains independent. First dashboard window is planned for 14:00–15:00
Eastern (19:00 UTC), after the editor's existing 10:00 observer. Freeze the
qualified deployment and observer before registering execution. Record actual
failures/missed windows and obtain approval for replacement dates.

## Post-merge CI findings

The premerge 42/42 and 46/46 results above remain historical evidence. Main's
new [dashboard native workflow](https://github.com/qtrpartners/jarvis/actions/runs/52322077847)
fails the unchanged two-second load gate at **2.543967 seconds** on the shared
four-core runner; its two other native cases pass. The approved GCP host has
16 vCPU and its passing measurements do not erase this CI failure. No dashboard
rerun is used to select a green sample and no threshold is lowered.

The [notebook recovery workflow](https://github.com/qtrpartners/jarvis/actions/runs/52322077781)
fails waiting for a new kernel's readiness **before** submitting PID-pressure
code. One targeted same-source retry also fails new-kernel readiness, now before
submitting the recovered-workspace result probe. Both failures are retained;
no further same-source retry is started.
The cancelled [macOS 26 CLI check](https://github.com/qtrpartners/jarvis/actions/runs/52322077920)
passes its one targeted retry. Resolve and review CI behavior before pilot launch;
this document does not change required checks or approve a CI policy exception.

The original [post-merge load report](evidence/research/dash005-gcp-2026-12-28/ci-main-d109/dashboard-native-load.json)
and [CI dispositions](evidence/research/dash005-gcp-2026-12-28/postmerge-ci-result.json)
retain exact outcomes. Draft [PR #157](https://github.com/qtrpartners/jarvis/pull/157) proposes a CI-scope change preserves every
functional operation while labeling shared-runner performance as unqualified;
it requires explicit review. The same draft proposes an independent-channel
Jupyter readiness correction with unchanged budgets; its native CI is pending.


## Proposed CI correction result

Draft [PR #157](https://github.com/qtrpartners/jarvis/pull/157), head
`1fbae5c6df96b317f67e66b313abf30b64215d1a`, tested PR merge
`b0a360f06238abb9feaba45ebfe9df5a5281e1d6`, now passes both actual native
notebook and dashboard workflows. The original main failures remain retained.
The [new dashboard report](evidence/research/dash005-gcp-2026-12-28/ci-proposal-1fbae/dashboard-native-load.json)
explicitly reports functional scope and `performance_qualified: false`; it is
not substituted for the approved fixed-host capacity measurements. Twenty-five
focused guards pass. Forty-five PR checks pass; a macOS Intel check cancelled
before execution has one targeted retry pending. Joshua subsequently explicitly approved this exact head, conditional on all
46 checks passing. Remaining CI/integration and passing main checks are still
required before pilot launch. [Exact CI identities](evidence/research/dash005-gcp-2026-12-28/proposed-ci-result.json)
retain this scope.

The [final post-rehearsal inventory](evidence/research/dash005-gcp-2026-12-28/final-rehearsal-resource-inventory.json)
records retained quantities after the final backup and verifies the host is
terminated. It does not claim invoice reconciliation or completed retention cleanup.


## Conditional integration and pilot schedules

The [exact-head owner approval](evidence/research/dash005-gcp-2026-12-28/human-ci-approval.json)
is recorded separately from pilot acceptance. Two additional operator-Mac jobs
are [registered](evidence/research/dash005-gcp-2026-12-28/dashboard-schedules.json):
the integration watcher checks every two minutes and can merge only #157 at
`1fbae5c6df96b317f67e66b313abf30b64215d1a` against tested base `d109dbb`, with
all 46 checks successful. It uses the exact-head merge guard, verifies the merged
tree and records the result; it supplies no GitHub human review and never bypasses
a required check. Head/base drift, previous failed attempt or missing approval
blocks mutation. It retires after successful integration or the pilot calendar.

The separate dashboard observer is registered for **14:00–15:00 Eastern** on
December 28–31 and January 4. Before any cloud command it requires the actual
approved integration, matching main revision and all 46 successful main checks.
The [frozen launch plan](evidence/research/dash005-gcp-2026-12-28/pilot-launch-plan.json)
pins the qualified harness, observer, infrastructure, source/image, dates, strict
nine-hour total reservation, one-hour windows, ten-viewer/900-second phase and
two-second p95 target. It verifies planned host/disk/stop identity and waits for
real IAP readiness inside the same lease. Complete observations must retain all
release, restore, five-batch load, unaccelerated 900-second expiry and zero-cleanup
gates; a partial operations result cannot qualify. Four rejection probes block
slow final batch, short TTL, cleanup residue and wrong harness. Three observer,
two reservation and four retention guard tests pass; integration predicate tests
reject incomplete, failed, cancelled, skipped and changed-head/base checks.

Both jobs require the operator Mac awake, connected and authorized. A missing
clearance or late/missed window stays blocked/missed; dates are never backfilled
or silently replaced. The observer retires January 5. Registration is not an
observation: all five dated dashboard observations and explicit acceptance remain
pending, and the editor's existing observer is unchanged.


## Approved CI integration completed

All **46/46** PR checks pass. The conditional watcher integrates the exact
approved #157 head at **16:59:42 UTC**, merge
`86dc67246e012f90b87f0d9b9b92f6c9293e60b9`, and verifies tree
`7781a34afa507710a3600285b42fbe9c1c349f67` exactly matches the approved head.
[Integration proof](evidence/research/dash005-gcp-2026-12-28/ci-integration-result.json)
records the actual outcome; no GitHub human review is impersonated. The watcher
retires successfully. [Schedule readback](evidence/research/dash005-gcp-2026-12-28/dashboard-schedule-current-status.json)
confirms the separate dashboard and retention jobs remain registered.

[Source comparison](evidence/research/dash005-gcp-2026-12-28/runtime-source-equivalence.json)
confirms only the approved tests, workflow scope and its explanatory document
change after the qualified candidate: application runtime, image/profile/data
policy and the two-second fixed-host/pilot gate are unchanged. The pilot's
[reviewed integration reference](evidence/research/dash005-gcp-2026-12-28/pilot-ci-review.json)
requires all 46 checks on the actual merged main revision to pass again before
any cloud command. Main CI is still running at this checkpoint. Registration and
successful preparation are not dated observations or final pilot acceptance.


## DASH-006 launch readiness — 17:37 UTC

Fresh main `86dc672` has **46/46 passing checks**. Its first dashboard run fails
a 30-second real widget heartbeat during cohort admission, before any p95 batch.
The separately retained one-time debug replay passes all functional operations;
the cancelled-before-execution macOS check passes its targeted retry. The
[original failure](evidence/research/dash005-gcp-2026-12-28/ci-main-86dc-attempt1/dashboard-native-load.json),
[debug replay](evidence/research/dash005-gcp-2026-12-28/ci-main-86dc-attempt2/dashboard-native-load.json)
and [exact dispositions](evidence/research/dash005-gcp-2026-12-28/fresh-main-ci-result.json)
remain separate. Replay p95 values of 2.020–2.545 seconds do **not** qualify
performance on the shared runner; `performance_qualified` is false. Fixed-GCP
capacity and every actual pilot window retain the original two-second target.
No root-cause correction for the intermittent heartbeat is claimed.

The evidence PR's initial native notebook run also fails after workspace recovery,
with `shell=False, iopub=True`. Its
[original qualification record](evidence/research/dash005-gcp-2026-12-28/ci-pr158-56e1311-notebook/qualification.json)
is retained. Review adds only bounded message-category/count, HTTP-status and
browser-boolean diagnostics, with privacy guards; readiness, query and
performance budgets and acceptance predicates remain unchanged. Native CI on
that updated PR head is still required; the paid pilot stays on the already
qualified immutable runtime and passing main revision.

The [reviewed launch/lifecycle changes](evidence/research/dash005-gcp-2026-12-28/pr158-engineering-review.json)
pass 28 channel/load privacy guards and 18 local observer/owner/reservation/
retention guards. The deferred owner prompt compiles without being displayed.
The [current frozen launch plan](evidence/research/dash005-gcp-2026-12-28/pilot-launch-plan.json)
and [registered schedules](evidence/research/dash005-gcp-2026-12-28/dashboard-schedules.json)
retain per-window CI metadata, actual archive/stop proof, real-date constraints
and explicit final human confirmation. The exact first-day Terraform preview
proposes only owned-VM replacement with the existing disk and a 20:00 UTC stop;
it does not apply or consume a slot. No dashboard pilot observation or final
acceptance exists at this checkpoint.
