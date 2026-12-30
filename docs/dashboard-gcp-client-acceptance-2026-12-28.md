# DASH-006 GCP client qualification and owner handoff

Owner document checkpoint — December30: Joshua Myers [approved support policy
and the scoped operations/load/recovery evidence boundaries](evidence/research/dash006-pyarrow-progress-2026-12-30/owner-document-decisions.json).
This closes those document decisions only. Security/production remediation,
patched-image client qualification, held/missing native cells, merge/release and
full owner acceptance remain open. Draft PR164 isolates the production-source
PyArrow backport from current main's Airflow upgrade.


Current checkpoint — December30: the [PyArrow26.0.1 patch and production
exposure review](evidence/research/dash006-pyarrow-progress-2026-12-30/REVIEW.md)
replace the old dependency baseline. PR160 now22ded14 has fresh CI pending after
a test-only kernel-restart proof/diagnostic correction; c05cc40 had49/50 checks,
all ten provider/profile builds and central provider security/image checks pass,
with two distinct native notebook fixture failures retained. The focused
[security PR163](https://github.com/qtrpartners/jarvis/pull/163) avoids coupling
main's dependency repair to unfinished DASH-006 acceptance. Production's retained
SBOM still contains25.0.1, so the critical finding remains open. A production-
source backport preserves Airflow3.3 rather than implicitly upgrading to3.4.
Full patched Safari/remaining client cells and named owner decisions remain open.
No resource start, production mutation, merge or full acceptance occurs. Earlier
checkpoints below retain their original source and image scope.


Current checkpoint — December30,13:09 UTC: [native operator Safari local
component qualification passes](evidence/research/dash006-safari-direct-local-result-2026-12-30/REVIEW.md)
with strict TLS, corrected shadow-editor controls, token login and independent
widget recomputation against two pinned cached Linux Marimo backends. A harness
Docker-startup race was corrected within the original900-second window; its failed
first segment is retained. Independent cleanup confirms no task containers,
listeners or temporary controls. The owner has confirmed host automation
Disabled after cleanup. The old cached image is not the current frozen GCP runtime;
full Hub/private-GCP Safari, other required client/support cells, PyArrow security
disposition and owner review/acceptance remain open. No VM/GCP start occurred;
Windows remains held. Earlier checkpoints below are historical.


Current checkpoint — December30 UTC: the [approved isolated Parallels attempt](
evidence/research/dash006-isolated-macos-local-result-2026-12-30/REVIEW.md) downloaded
and verified the Apple image, corrected the metadata helper entitlement, and
installed the task guest with fixed2-CPU/4GiB resources and disabled host sharing.
**Native guest Safari qualification did not run:** its adapter never supplied
verified readiness before the prepared startup gate closed. Host-side TLS/proxy
fixture controls pass; they are not a guest browser pass. All task resources are
stopped/unregistered, the observer/listeners removed, and35.8GiB of bounded guest/
installer storage retained unmounted. Independent cleanup completed within the
original300s reservation, with the other two VM registrations/states unchanged.
Host Safari automation is owner-confirmed Disabled; host trust/proxy/DNS/firewall
unchanged. The one local lifecycle is consumed; no additional local or GCP start
is approved. A new local lease needs actual bootstrap handoff and fresh storage
headroom preflight. GCP remains9399/10800s,USD2.65; PR160 is unchanged46add40,
all50 checks pass, draft/unmerged with zero formal reviews. Critical PyArrow,
remaining client/support cells and scoped/full owner decisions remain open.
Earlier checkpoints below are historical.

Current checkpoint — December30 UTC: Safari18.1 local strict TLS and the corrected
native Marimo editor check **pass**; the tested manual session proxy is rejected,
so private-GCP Safari routing/qualification remains open. The [controlled result](
evidence/research/dash006-safari-prerequisite-result-2026-12-30/REVIEW.md) retains
all failures, waited positive controls and stopped listeners/backends. The local
grant expired; host remote automation restoration is awaiting Disabled confirmation.
The owner selected an [isolated Parallels guest plan](
evidence/research/dash006-isolated-macos-vm-plan-2026-12-30/REVIEW.md) for review;
no image download, VM creation or new GCP start is approved or performed.
The [complete PR160 merge review](dashboard-pr160-merge-review-2026-12-30.md)
records all50 CI checks/current Firefox-Chrome GCP journeys passing, zero formal
reviews and a **new critical inherited PyArrow25.0.1 dependency alert245**; patched
26.0.1 baseline/exposure/security disposition remains open. No merge or full
acceptance is requested. [Support decisions](dashboard-gcp-support-decisions-2026-12-30.md)
and [operations/load/recovery owner review](dashboard-gcp-owner-review-2026-12-30.md)
are prepared, with measured browser snapshots separated from current vendor tracks.
Windows remains held; GCP usage9399/10800 seconds,USD2.65 cap, all starts consumed.
Earlier checkpoints below are historical and do not override this status.

Current result — December29 evening /December30 UTC: **exact-candidate native
Firefox146.0.1 and actual signed Chrome159.0.8154.113 on macOS15.1 ARM64 both PASS
the complete private-GCP functional journey.** The [completed run and independent
cleanup verification](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md)
retain full400s windows, strict TLS/profile checks, independent viewers, denial,
reconnect, update/rollback reopening, persistent group/source revocation and
unpublish/durable retry. All five46add40 module hashes match live PID2324 before/
after both clients; all50 exact-head CI checks pass. Approved64MB snapshot policy
is installed and fresh pre/post immutable snapshots/readbacks pass. Overall,
snapshot and resource cleanup pass; independent VM readback is TERMINATED with
original1800s STOP/no restart restored. Local task stores/socket/processes and
remote owned resources are cleared; data/charges/backups retained.826 conservative
seconds used, aggregate9399/10800s, USD2.65 cap,1401s remain; no further start/retry
is approved. The earlier7:01pm local-preflight failure remains retained. PR160
stays draft/unmerged; remaining client/support cells, load/physical-recovery
applicability, guide review and explicit named full owner acceptance remain open.
Windows held; Safari Disabled. Earlier checkpoints below are historical.

Current result — December29,7:01pm Indianapolis: **the scheduled worker ran
once and failed local preflight after six seconds; no VM/browser started.**
The [controlled result and diagnosis](evidence/research/dash006-scheduled-preflight-result-2026-12-30/REVIEW.md)
confirm all50 candidate CI checks passed, then bare spctl could not resolve:
the frozen scheduler PATH omitted/usr/sbin, where/usr/sbin/spctl exists.
No start claim/policy/snapshot/browser action occurred. Independent VM readback
remains TERMINATED/original1800s STOP with unchanged earlier start/stop timestamps.
Worker unloaded its own job; no automatic retry. Its one invocation is consumed,
but the GCP start remains unused; usage8573/10800s andUSD2.65 unchanged. Next is a
verified system-tool/noninteractive-environment correction and reviewed replacement
invocation. Original frozen files/receipt remain intact. Current-head GCP evidence,
remaining clients, merge review and explicit full owner acceptance remain open.
Windows held; Safari Disabled. Earlier schedule checkpoints below are historical.

Current checkpoint — December 29: **the corrected exact-harness job is approved
and scheduled for7:01pm Indianapolis today** (00:01Z December30). The [approval,
same-start binding and schedule readback](evidence/research/dash006-full-qualification-exit-fix-2026-12-29/REVIEW.md)
confirm one waiting replacement job, zero runs, no old/new start claims, and VM
TERMINATED/original1800s STOP. It uses the same unused approved start; no added
start or cap increase. The corrected completion gate requires both full clients,
snapshot readiness and resource/overall cleanup.358 tests plus2 subtests/Ruff pass;
five runtime modules remain46add40 and all50 exact-head CI checks pass. Limits
remain8573/10800s used, worst10793s, USD2.65,2100s provider STOP, full400s native
Firefox then actual Chrome, approved64MB SQL/2MB config/69MB archive policy.
The job rechecks actual December30 native dev quota/catalogues and fresh snapshot
readiness before publication. Policy deployment/live snapshots/current-head GCP
qualification remain unverified. Keep the Mac awake or wake before9pm; no retry
after failure/expiry. The [operations guide](dashboard-gcp-operations.md) and
[result/acceptance worksheet](dashboard-gcp-result-review-2026-12-30.md) are prepared;
owner guide review, remaining client cells, merge review and explicit full owner
acceptance remain open. Windows held; Safari Disabled.

Offline continuation — December29: the [load/recovery source-applicability review](
evidence/research/dash006-source-applicability-2026-12-29/REVIEW.md) is complete.
116/121 jobs files are unchanged from the historical GCP source; five controller
modules differ. Existing exact-tree Linux Chromium/Chrome/Firefox artifacts verify
nine passing native functional/reopening/release/registry-recovery cases. Their
functional-only shared-runner load reports do not qualify the two-second fixed-host
capacity target. Historical GCP performance/physical recovery retain their source
boundaries; the new provider archive has synthetic compatibility evidence, not an
actual new restore. Owner applicability disposition remains open. No GCP start,
CI rerun, browser setting or approved scheduled-harness change occurs.

Earlier checkpoints are historical.

Earlier checkpoint — December29: **the bounded snapshot/new-UTC-day full-client
plan is frozen and locally verified, awaiting one combined owner grant**. The
[concrete review](evidence/research/dash006-newday-snapshot-qualification-2026-12-30/REVIEW.md)
proposes matching64MB snapshot/SQL-restore guards, a69MB archive bound, one2100s
start at7:01pm Indianapolis (December30 UTC) and10800s/USD2.65 ceilings. Worst
reservation8573+2100+120=10793s.344 tests plus2 subtests/Ruff pass; native browser
signature/cache preflight and all50 exact-head CI checks pass at unchanged46add40.
Actual native dev scope/day/catalogue/headroom and a fresh immutable snapshot must
pass before publication. Firefox then actual Chrome retain full400s windows and
all original gates/capture. Snapshot failure cannot skip owned cleanup. The local
one-shot has no KeepAlive/RunAtLoad and refuses an expired UTC window. **No receipt,
claim, loaded schedule, VM start or policy change exists yet.** Current approval
remains9000s/USD2.35,8573s used,15 starts consumed and none approved. VM stopped/
original1800s STOP. The old50MB policy still blocks the last51,289,857-byte dump;
live snapshot readiness/current-head GCP/client acceptance remain pending. No
charge/history reset, backup deletion/read, actual restore, automatic retry,
merge or owner acceptance. Windows held; Safari Disabled. Earlier checkpoints
retain their exact evidence subjects.

Earlier checkpoint — December29: **native daily quota exhaustion is confirmed,
and the resource-denial500 handling fix is pushed**. The [corrected read](
evidence/research/dash006-admission-scope-result-2026-12-29/REVIEW.md) finds94
December29 reservations/172,020 CPU-seconds; next1,830 exceeds172,800. Native base/
managed catalogues match; Bob failed without an admission attempt, and the last
accepted reservation falls inside the original Chrome run. The original GCP500
stack/exact URL remain unavailable; do not present the canary as its reproduction.
The [fix](evidence/research/dash006-admission-denial-fix-2026-12-29/REVIEW.md) catches
ResourceError, rechecks current grant/capacity and returns503 while retaining all
charges/quotas. New PR160 head46add40 has83 local tests passing/3 PostgreSQL skips,
Ruff passing, **all50 exact-head CI checks passing** after one targeted standard
Linux prototype retry. The original slider timeout is retained; standard macOS26
passes without a paid selector. The full native Firefox GCP pass remains
bound to4e099c1; current-head full GCP qualification is not claimed. VM independently
TERMINATED/original1800s STOP, task teardown verified. Usage8573/9000s,427 remain,
USD2.35 unchanged; fifteen starts consumed, none remain approved. Before another
full-client lease: exact-head CI is clear; use a native new UTC day with sufficient
quota, and review snapshot readiness (51,289,857-byte dump exceeds unchanged50MB
guard). No reset, environment switch, backup-limit change or automatic retry.
PR stays draft/unmerged; remaining clients/merge review/explicit owner acceptance
stay open. Windows held; Safari Disabled. Earlier checkpoints are historical.

Earlier checkpoints are historical.

Earlier checkpoint — December29: **cleanup is complete and independently
verified**. VM is TERMINATED with original1800s STOP/no automatic restart; failed
task residue, viewer/native resources and local processes are cleared. The
[recovery result](evidence/research/dash006-cleanup-recovery-result-2026-12-29/REVIEW.md)
confirms publication failed at admission and the dump is51,289,857 bytes, above
the unchanged50MB snapshot guard. No backup contents are read and no fresh snapshot
is created; snapshot readiness stays open. Usage8384/9000s, USD2.35 unchanged;
thirteen starts consumed, none remain. A [local reproduction](
evidence/research/dash006-admission-denial-diagnosis-2026-12-29/REVIEW.md) confirms
uncaught ResourceError becomes500; a proposed typed catch returns503 while
preserving quotas. The original GCP500 remains unconfirmed. The next [frozen
read-only check](evidence/research/dash006-admission-ledger-read-2026-12-29/REVIEW.md)
requests one250s start plus120s reserve (8754s worst) for actual daily admission
and original-run session counts. No source change or browser/publication/backup
retry is included. PR160 has50 passing checks at unchanged4e099c1 and stays draft/
on hold. Remaining client cells and explicit owner acceptance stay open. Windows
held, Safari Disabled. Earlier checkpoints are historical.

Earlier checkpoint — December29: **the live GCP capture canary passes**, with
matching observer hash and controller PID2096. The actual diagnostic stops earlier
at owner publication HTTP409, before initial viewers; no real500 is captured and
the original Chrome500 cause remains unconfirmed. The [completed result](
evidence/research/dash006-active-capture-result-2026-12-29/REVIEW.md) retains
normal TLS/Chrome bootstrap, pre-cleanup capture and the new failure. VM is
independently TERMINATED/original1800s STOP; viewer/native sessions and local
stores/processes are cleared. **Full remote cleanup remains incomplete**: snapshot
fails its existing50MB dump guard before operation-directory removal. No backup
contents are read and no guard is changed. Usage8284/9000s, USD2.35 unchanged;
twelve starts consumed, none approved. A [concrete cleanup-only recovery](
evidence/research/dash006-cleanup-recovery-2026-12-29/REVIEW.md) proposes one400s
start plus120s reserve (8804s worst), read-only failure/size metadata and exact-task
residue removal without a new snapshot. No publication/browser retry is included.
PR160 still has50 passing checks and stays draft/on hold; acceptance and remaining
client cells remain open. Windows held, Safari Disabled. Earlier checkpoints are
historical and do not supply a new start or passing outcome.

Earlier checkpoint — December29: **the initial-viewer500 diagnostic is frozen
and locally verified, awaiting one additional GCP start approval**. The
[concrete review](evidence/research/dash006-http500-active-capture-2026-12-29/REVIEW.md)
requires a live one-shot synthetic500, matching observer SHA/controller PID,
bounded initial route/method/status capture and collection before cleanup.
Actual native Chrome→local custom-renderer500→collector passes; full289 harness
tests plus2 subtests and changed-helper/test Ruff pass. All50 exact-head CI checks
remain passing at4e099c1. Five runtime modules and BrowserProbe are unchanged.
Proposed800s provider STOP plus120s reserve totals8991/9000s from8071s used;
USD2.35 unchanged. No receipt/claim/run exists and no automatic retry is authorized.
The GCP500's cause remains unconfirmed; full qualification/merge/owner acceptance
stay on hold. Windows held, Safari automation Disabled. Earlier checkpoints
retain their original subjects and limitations.

Earlier checkpoint — December29: **PR160 has all50 exact-head CI checks passing;
native macOS default Firefox fully passes, but actual Chrome qualification fails
at initial_viewers**. Chrome's HOME bootstrap fix and normal private TLS/login/
publication pass. Bob's context records one HTTP500 before timeout; its exact
route/server cause is unconfirmed, and the400s phase budget has not expired.
Update/rollback and revocation are not reached. The [exact failed result](
evidence/research/dash006-chrome-gcp-result-2026-12-29/REVIEW.md) records a confirmed
observer activation gap and tested offline observation correction, with no claimed
application fix. Cleanup is independently verified: VM TERMINATED/original1800s
STOP, no task residue,8071/9000s used and USD2.35 unchanged. Eleven starts consumed;
no approved start remains. PR stays draft/unmerged/on hold. Diagnose the500 with
verified active capture before another qualification run; no automatic retry.
[Owner readiness](dashboard-gcp-owner-acceptance-readiness-2026-12-29.md) keeps the
remaining client/version cells and explicit owner acceptance open. Windows held;
Safari automation Disabled. Earlier checkpoints retain their original scope.

Earlier checkpoint — December29: **all50 exact-head PR160 checks pass at
4e099c1. Native default Firefox146.0.1 on macOS15.1 ARM64 passes the complete
private-GCP functional journey**, including update/rollback reopening, native403,
old-route403/503 and both persistent revocation observers. All five loaded modules
match PID2111. Chrome stops before launch on a confirmed existing-HOME bootstrap
collision; its helper correction and actual local Chrome TLS controls now pass.
The [exact result and independently verified cleanup](
evidence/research/dash006-five-module-gcp-result-2026-12-29/REVIEW.md) retain
TERMINATED/original1800s STOP, no task residue and7676/9000s usage. Ten starts are
consumed; no approved start remains. A [frozen Chrome-only retry](
evidence/research/dash006-chrome-only-qualification-2026-12-29/REVIEW.md) requests
one1000s start plus120s stop/readback, worst8796s within unchanged9000s/USD2.35.
No receipt/claim/run exists for that retry. PR remains draft/unmerged; remaining
client cells and explicit owner acceptance stay open. Windows held, Safari
Disabled; the paid Mac CI selector is removed. Earlier checkpoints retain their
original subjects and limitations.

Earlier CI-only binding — December29: the single macOS26 ARM64 xlarge check passes
and its paid selector is removed. Current head4e099c1 changes only the reviewed
workflow. All five runtime modules and47 approved files remain byte-identical;
245 harness tests plus2 subtests pass. The [same unconsumed GCP grant/source
binding](evidence/research/dash006-xlarge-source-binding-2026-12-29/REVIEW.md)
retains9000s/USD2.35 and one1600s start, gated on all50 fresh checks. No GCP start,
merge or full owner acceptance occurs yet.

Owner lease update — December29: one additional1600s five-module native Firefox→
actualChrome start and both increases to9000s aggregate/USD2.35 total incremental
cap are explicitly approved. Usage remains7167s; no start/claim exists. All50
exact-head CI checks must pass first. [Approval and frozen review](
evidence/research/dash006-five-module-qualification-2026-12-29/REVIEW.md).

Earlier checkpoint — exact five-module qualification preparation, December29:
PR #160 includes scoped explicit503 before Hub redirect. CI collection and native
foreign-Host assertions are corrected without changing runtime bytes. The full
native Firefox→actualChrome preparation verifies all five modules and reserves
fixed400s client windows.245 harness tests plus2 subtests pass. Fresh exact-head50
CI and a new owner lease remain required; no provider start is authorized. Current
usage7167/7400s, nine starts consumed, USD2.10 cap. Proposed one1600s start needs
9000s aggregate ceiling and USD2.35 total incremental cap. See [the concrete review](
evidence/research/dash006-five-module-qualification-2026-12-29/REVIEW.md).
Earlier checkpoints below retain their original subjects and limitations.

Status: in progress; acceptance is blocked pending required client evidence.
Owner: Joshua Myers, synthetic research/security/data/operations decision.
Implementation: Codex under the December 28 instruction to complete qualification.

Earlier checkpoint, December29: Alice's [fresh redirect destination is observed](
evidence/research/dash006-redirect-destination-2026-12-29/REVIEW.md): four302 responses
at3.292–3.778s exactly match the canonical Hub `/hub/user/<viewer-account>/dashboard/health`
prefix target. Native authorization is403 for both old sessions; Bob's old route
returns403 at0.314s. The source-supported teardown fallback returns302 instead of
the required explicit denial. No query/fragment construction fault is seen.
Overall client timeout interrupts at3.875s, before the5s verdict and20s tail finish;
no exact row/proxy removal time is claimed. Next fix is scoped explicit denial at
Hub fallback, preserving native authority and exact status/deadline gates; no
production code or qualification rerun occurs here. Cleanup independently verified;
VM stopped/original scheduling restored. Usage7167/7400s, USD2.10; nine starts
consumed,233s remain and no further start is authorized. `dc6188a` retains50 passing
CI and both full Linux journeys; PR draft, missing clients/full owner acceptance
open. Safari Disabled, Windows held. Older checkpoints below are historical.

Earlier checkpoint: owner-approved PR #158 merged as `d2a16c9` and PR #159 as
`b27290f`. All **50 fresh-main checks pass** on `b27290f`, including the bounded
retry after macOS runner capacity recovered. Those runs retain application
`d50690b`; the new reopening correction changes the Hub controller and needs
fresh candidate CI/review.

At that earlier checkpoint, the private-GCP browser work was **not ready for acceptance**. Actual Chrome
and native macOS Firefox pass normal TLS and initial access, then the new
harness's two rapid arrows encounter the existing 100ms widget ingress guard.
The focused December29 diagnosis replays paced input successfully on default
Linux Firefox. It confirms the reopening cause: the Hub redirects to a ready
but superseded native session, which correctly returns403. The corrected Hub
checks current native readiness and replaces stale viewers through authorized
POST. Local regression tests pass; fresh native-browser CI and exact-candidate
GCP qualification remain required. See the [reopening diagnosis](
dashboard-viewer-reopening-diagnosis-2026-12-29.md), the [prior execution handoff](
dashboard-private-gcp-client-handoff-2026-12-28.md) and retained first failures.
No full DASH-006 owner acceptance is recorded.

Main `d2a16c9` passes all 46 checks. The approved first Windows create attempt is
rejected by Google with `windowsVmNotAllowedInFreeTrialProject`. Its temporary
service account and firewall rule are removed and absence verified; no Windows VM
or original Linux start occurs. The owner explicitly directs: **keep Windows
blocked; continue Firefox**. Billing remains unchanged and no second attempt runs.

## Subject and blocking rubric

PR #158 subject: `e990417eba5bd0fc968fb2d7ccc3425f040006fe`, based on main
`86dc67246e012f90b87f0d9b9b92f6c9293e60b9`. Client harness changes are isolated on
`feat/dash006-client-qualification-20261228` so they do not silently change that
candidate. Ordinary CI/review and explicit acceptance remain required.

The application subject is the previously qualified synthetic GCP release at
source `d50690b81d07510b22980cb3d6c93a938ac43031`, runtime
`us-central1-docker.pkg.dev/qtr-jarvis-stage/dash005-20261228/core@sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
Use the [retained qualification](dashboard-gcp-qualification-2026-12-28.md),
[build manifest](evidence/research/dash005-gcp-2026-12-28/build-manifest.json) and
[current acceptance rubric](dashboard-pilot.md).

| Blocking dimension | Required evidence | Current boundary |
|---|---|---|
| Candidate | Full current-head CI; reviewed code/evidence; retained first failures | #158/#159 merged; #160 4e099c1 passes all50 exact-head checks and remains draft/unmerged |
| Browser compatibility | Actual widget/authentication and independent viewer backends in each declared browser | Exact five-module native macOS default Firefox full journey passes. Actual Chrome passes bootstrap/TLS/publication but fails initial viewers with Bob-context500 observed; exact server cause remains unconfirmed. Linux passes retain their earlier controller; Safari's strict certificate/editor gate remains open |
| GCP client path | Real private hostname/TLS, Hub login, individual/group audience, independent state, third-user denial, live revoke, update/unpublish/recovery | At4e099c1 native macOS Firefox passes reopening, native403 and independent403/503, both persistent group/source observers and cleanup. Actual Chrome full run fails at initial viewers; later gates remain unqualified. Historical Linux/load/physical recovery retain their original source scope |
| Host/client support | Actual declared macOS/Windows/Linux cells and exact versions | Native macOS15.1 ARM64 Firefox146.0.1 full functional journey passes; Chrome159.0.8154.113 reaches GCP but its full journey fails at initial viewers. Remaining declared Safari/macOS Intel/Linux ARM64 cells remain open; Windows owner-held. Host CLI CI is narrower than browser acceptance |
| Security and cleanup | Current grants; unchanged numeric gates; task-scoped trust; zero owned resource residue; retained charges | Final VM TERMINATED; zero owned viewer/client containers/networks and live sessions; Safari automation disabled; no global trust/DNS/proxy change |
| Owner decision | Explicit response to the frozen packet and its residual risks | Pending; task authorization and pilot withdrawal supply no acceptance |

## Verification scope and stop rules

Extend the existing run-mode prototype and managed Linux fixture, keeping original
readiness, query, revocation, capacity and cleanup assertions. Record actual browser
version, native OS/build/architecture, image/profile/lock and evidence scope. Add
isolated Firefox CI lanes without removing the existing Chromium lanes. Native
Safari uses SafariDriver with certificate validation enabled; a loopback component
probe does not establish GCP TLS/ingress or multi-user Hub acceptance.

Use at most three evidence-changing corrections per coherent slice before
reassessing. Stop on disclosure, authority ambiguity, wrong artifact, unbounded
cost or cleanup failure. Do not weaken thresholds or silently omit a required
client. A missing Windows machine remains an untested required cell. No replacement
pilot calendar is introduced.

Reuse the immutable image for local component tests; local emulated amd64 runtime
execution on an arm64 Mac must be recorded and is not native arm64 image acceptance.
No GCP VM start or new cloud cohort is authorized by this document. Prepare any
additional bounded provider run with exact identity, conservative costs, automatic
stop, retained originals and cleanup before execution under applicable authority.

## Handoff decision

Full DASH-006 completion requires the required technical/client rows and an actual
owner decision. If required cells remain unavailable, present a narrower GCP
engineering handoff with those cells explicitly open. A narrower decision cannot
mark the full milestone complete, change provider maturity or supply JPR-030's
independent editor acceptance.

Retain browser-setting changes and restoration status in the final handoff. The
owner approved Safari remote automation, then enabled it directly after the native
enable command required administrator authentication. No administrator credential
was collected. No task CA or global browser proxy/trust setting has been changed.

## Initial execution checkpoint (historical)

- PR #158: 45 current-head checks pass. macOS 26 was cancelled before any step
  executed; its original job is retained and one targeted retry is queued. No
  cancelled check is counted as success. The focused diagnostic/privacy tests
  pass (12); all 112 qualification and 13 withdrawal manifest entries verify.
- macOS 15.1 arm64 / Safari 18.1: native login, real widget recomputation and
  independent backends pass in 14.51 seconds; zero owned containers remain.
  The first probe used an insufficient editor selector; its editor-absence claim
  is superseded by the maintained `.cm-content` assertion in the current harness.
  A fresh current-harness native run is required before crediting that assertion.
- macOS 15.1 arm64 / Firefox 146.0.1: the existing authentication, recomputation,
  viewer isolation and editor-absence component assertions pass in 18.36 seconds;
  zero owned containers remain. The task-installed Firefox cache was removed
  after retaining the result to relieve disk pressure.
- Both local probes used the exact GCP image under Docker Desktop amd64 emulation.
  They establish loopback components, not private GCP TLS, Hub roles or provider
  acceptance. Original local reports did not record the dirty harness identity;
  future runs record Git revision, dirty status and exact harness file hashes.
- macOS Chrome: download/extraction failed from local disk exhaustion. The
  partial task directory and archive were removed; no Chrome pass is claimed.
- New CI adds separate actual Chrome and Firefox lanes for both the run-mode
  prototype and the full managed Linux dashboard fixture, preserving the existing
  Chromium check names, assertions and shared-runner functional scope. Results
  remain pending until actual CI finishes.
- Windows: the owner reports no usable client. Native host CLI CI passes, while
  the Windows browser/GCP dashboard journey remains untested and required.
- Further local native execution is blocked by disk capacity and a Docker daemon
  error. Removing only this task's pulled image was attempted but timed out;
  its local-cache disposition is unresolved. No unrelated files were removed.
- GCP VM remains stopped according to the read-only provider check. No new
  cloud VM run, rollout, IAM change, global trust change or replacement pilot
  schedule occurred. Existing retention cleanup remains applicable.

[Controlled client records](evidence/research/dash006-clients-2026-12-28/)
retain original results and open gates. No full acceptance is recorded.

The retained GitHub cancellation annotations identify hosted macOS arm64 capacity
constraints and a job never acquired by a runner. This is infrastructure failure,
not a successful native test. The owner confirmed Safari remote automation was
**disabled again** after the loopback component run, and explicitly approved a
Docker Desktop restart followed by removal of only the task-downloaded image.
The restart/cleanup must still be read back; approval alone is not completion.

Draft implementation PR: [#159](https://github.com/qtrpartners/jarvis/pull/159),
stacked on [#158](https://github.com/qtrpartners/jarvis/pull/158). Actual Chrome and
Firefox jobs are scheduled at harness revision `782013ea915d60797cae6bb013437593d2a9e15a`.

## First CI client results and correction

At harness `782013e` / CI merge `324b8ff3`, native Linux Chrome
**159.0.8154.112** and Firefox **146.0.1** pass the complete run-mode component
probe with zero owned containers remaining. Each retains its own image identity
and clean harness hashes; neither is substituted for the earlier GCP image.

The Firefox managed fixture fails before app navigation because root inherited
runner-owned HOME/XDG runtime-directory settings. Its release transaction passes
independently; both viewer failures and zero-resource cleanup reports are retained.
The correction sets HOME=/root and removes XDG_RUNTIME_DIR in the existing root-only
fixture, matching effective identity. No browser sandbox, app authority, numeric
threshold or cleanup gate is relaxed. A new native run must prove the correction.

The same candidate's separate tenancy job fails with no shell reply despite
IOPub status, an idle kernel and HTTP 200. Zero owned resource residue is retained;
one same-source diagnostic replay is requested. No root cause or runtime fix is
claimed, and the original failure remains visible.

Local static verification passes repository Ruff and mypy over 146 source files;
23 focused browser/privacy/kernel checks pass. Runtime/deployment sources match
qualified GCP source d50690b across jobs, ctl, Docker, schemas, configuration,
Compose, Packer, Terraform, scripts and dependency/packaging inputs.

## Recovery and current handoff limits

Docker recovery completed after the stalled controller was terminated under the
owner's explicit restart approval. API version 29.7.2 responds. Only the task-pulled
image was removed; zero owned run-mode containers remain and approximately 62 GB
is free. The remote GCP image and unrelated local images/data remain intact.
Safari remote automation is confirmed disabled by the owner.

Actual Linux Chrome passes both viewer cases and the native release/recovery
transaction, with zero owned containers/networks/home images. Its ten-viewer
record remains functional-only, with performance_qualified=false. Original
Chromium and the tenancy diagnostic replay also pass; retained first failures
remain separate and no missing-shell root cause is claimed.

PR #158's sole macOS 26 retry is again cancelled by hosted-runner capacity; the
other 45 checks pass. Twelve local macOS 15.1 arm64 host/CLI tests pass at the exact
#158 head, but they do not establish macOS 26 support or silently waive its check.
An owner-approved exact-head infrastructure exception would need an explicit
rationale, scope and expiry before any merge relying on it. None is granted here.

## Third bounded Firefox correction

At `ec161fa` / CI merge `f6a0572`, Chromium and actual Chrome pass all managed
cases. Firefox passes the two-viewer security journey (cold 22.026/21.235 seconds)
and release transaction; its ten-viewer case times out waiting for whole-document
load during admission. The original report retains an idle session and six
per-load cleanup errors; final fixture cleanup still records zero owned resources.

The third bounded correction separates exact route commitment from actual
application readiness, then retains the existing real slider, governed-query
result and original 120-second total cold bound. The predicate inspects path,
not matching query text. Navigation and widget failures get bounded booleans/counts
without URL queries, credentials or widget payloads. Harness hashes now include
all load-driver files. Twenty-eight focused checks pass. Another failing native
trial requires reassessment rather than another unchanged retry or lower gate.

## Firefox reassessment after the third trial

At `54b62d7` / CI merge `7d67150`, 49 checks pass, including macOS 26.
The sole Firefox failure is in the initial viewer pair's whole-document load
wait, before the additional viewers reach the corrected helper. Its two-viewer
security case and release transaction pass. Final cleanup reports zero owned
containers, networks and homes with no errors. Original reports are retained.

The bounded slice was reassessed before another correction. A separate native
Firefox 146.0.1 loopback experiment serves a visible slider/result while one
resource remains pending: default URL waiting times out, route-commit waiting
passes, and load completes after the resource is released. The retained script
and structured report establish browser behavior, not the exact CI failure cause
or application acceptance.

The next correction uses one route-commit helper for initial and extra viewers.
Real slider, governed result, pinned known-at, denial and original total cold
assertions remain. Initial navigation failures now retain safe booleans/counts.
This is a harness correction; no application or numeric gate changes. A new native
run must prove it. No further unchanged retry or capacity claim follows.

Review also corrected native Safari's editor assertion to search open shadow
roots, matching Playwright's selector behavior. A controlled Firefox DOM diagnostic
demonstrates that the old light-DOM selector misses a shadow editor, the deep
selector finds it, and removing it makes the absence assertion pass. Its source
hash and structured result are retained. Native Safari has not rerun this current
assertion, and its acceptance cell remains open with automation disabled.

## Declared client matrix and remaining acceptance work

The browser scope comes from DASH-006 in the
[dashboard project plan](marimo-dashboard-project-plan.md); the host/architecture
dependencies come from the [P10 support plan](cross-platform-delivery-plan.md).
Component, shared-runner functional and private-GCP evidence are distinct.

| Actual client cell | Current retained result | Remaining requirement |
|---|---|---|
| Linux x86_64 / Chromium | Retained fixed-GCP private TLS/load/recovery; current native CI functional pass | Review exact-source and changed-controller integration boundary |
| Linux x86_64 / actual Chrome159.0.8154.112 | Complete private-GCP journey passes at earlier dc6188a; current native CI passes | Current-source integration evidence before claiming the full cell complete |
| Linux x86_64 / default Firefox146.0.1 | Complete private-GCP journey passes at earlier dc6188a; current CI uses declared Docker-fixture preference | Keep default-profile private-GCP/managed CI scopes distinct; current-source integration boundary |
| macOS15.1 ARM64 / default Firefox146.0.1 | **Complete private-GCP functional PASS at4e099c1**, all five loaded modules, both persistent observers and cleanup | Version/support review and final owner decision |
| macOS15.1 ARM64 / actual Chrome159.0.8154.113 | Prior full run reaches initial viewers and observes Bob-context500. New live canary passes, but publication409 blocks initial viewers; snapshot guard then blocks full remote cleanup | Finish cleanup/read-only blocker metadata, resolve publication prerequisite, then diagnose the500 and qualify the confirmed fix |
| macOS15.1 ARM64 / Safari18.1 | Historical component editor selector superseded; strict certificate capability/proxy prerequisites unresolved; automation Disabled | Verified strict TLS/private route, current shadow editor assertion and full journey; version decision |
| macOS Intel / declared browsers | Host CLI CI passes; dashboard browser cells untested | Suitable native client/runner and applicable browser evidence |
| Windows2025 x86_64 / PowerShell CLI | Native CLI CI passes | Does not close Windows11/WSL2/desktop browser requirements |
| Windows11 / WSL2 / declared desktop paths | No suitable owner client; free-trial Windows VM creation rejected and cleaned | **Owner-held**; no billing upgrade or new create authorized |
| Linux ARM64 / declared browsers | Host CLI CI passes; dashboard browser cells untested | Suitable native client/runner and applicable browser evidence |

The earlier Windows proposal was attempted once and rejected by Google before a
Windows VM or original Linux start. Cleanup is verified; the owner explicitly
holds Windows. Historical approval does not authorize account-wide billing changes
or another create attempt. The Firefox macOS ARM64 pass cannot close other OS/
architecture/browser cells. GCP functional evidence does not establish AWS/Azure
or full P10 lifecycle support.

All required untested cells stay open. The broader full P10 and other-provider
gates remain independent; neither a Windows Server browser pass nor a component
pass supplies full client or production support. Safari remote automation remains
disabled per the owner; the listener is stopped. Docker recovery and task-only
image removal have verified cleanup records. Existing retention dates remain.

The [current #158 CI/review record](evidence/research/dash006-clients-2026-12-28/pr158-current-ci-review.json)
supersedes the earlier cancellation blocker. The original failure/review records
retain their original bytes and timestamps. Owner review/merge and bounded cloud launch approval are recorded separately;
final DASH-006 acceptance remains pending.

## Confirmed Firefox fixture cause and correction

At `bbb1c64`, the first trial passes all 50 checks. The deliberately bounded
same-head diagnostic replay then fails the ten-viewer initial navigation with
`NS_ERROR_ABORT`. Its trusted form submit reaches the original Hub, which exits302
to the dashboard using HTTP and the same public port. No form-action CSP violation
is recorded. The original pass and failing replay retain separate artifact IDs,
digests and source hashes; the pass is not treated as a fix.

Controlled Linux Firefox 146.0.1 experiments reproduce the mechanism: a pending
synthetic POST succeeds without interface changes; attaching a task-owned network
interface during that same POST causes `NS_ERROR_ABORT` and leaves the form DOM.
The same-host native fixture creates Docker interfaces during cold viewer startup.
Firefox's network-change notification checks existing connections for activity
and can retire a quiet pending connection, as described in
[Mozilla's implementation discussion](https://bugzilla.mozilla.org/show_bug.cgi?id=1245059).

The correction sets `network.notify.changed=false` only when the managed native
Docker fixture explicitly requests a disposable Firefox profile. Its exact
preference is retained in each report. Default run-mode/component profiles and
real client settings are unchanged. A controlled repeat with the correction
survives interface attachment and completes the real POST/302. A separate actual
server socket disconnect still fails readiness with `NS_ERROR_NET_RESET`.

The controls use the pinned official Playwright Linux image under amd64 emulation
on this arm64 Mac; they are causal controls, not GCP or native-arm64 qualification.
All their owned containers and internal networks are removed. Generic same-origin,
cross-origin, OAuth-chain and long hosts-alias controls also pass without reproducing
the failure. Scripts, original results and hashes are retained.

No application/runtime, CSP, certificate validation, grant, viewer count, cold,
query, revocation or cleanup limit changes. Thirty-five focused checks and Ruff
pass. Full current-head native qualification remains required. This fixture profile
does not establish default Firefox client, private-GCP or full P10 acceptance.
