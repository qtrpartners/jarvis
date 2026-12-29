# PR #160: private GCP candidate qualification remains blocked

All50 PR checks pass at `7bdae9e3ac9db59d4cd74c66d4d04287ed3b73da`, including
the successful macOS26 capacity retry. The draft remains open and unmerged.
The current merge recommendation is **HOLD**: a new intermittent HTTP500 on
updated-viewer Open POST is retained and its cause is unconfirmed.

The frozen application is source `d50690b81d07510b22980cb3d6c93a938ac43031`,
core image `sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
The candidate's two controller modules are injected through a temporary owned
overlay; exact loaded hashes and live PID are verified before each browser test.
Baseline deployment files stay unedited. Source qualification, client qualification,
merge review and full owner acceptance are separate gates.

## Actual GCP outcomes

| Run | Observed result | Disposition |
|---|---|---|
| First candidate, `4e77fdaaac89460c81ceb8bd8af8bcc9`, 487s | Firefox146 default profile: normal TLS for all three origins; publication, third/copy-route denial, independent queries, reconnect; both update reopens31.858/31.785s and rollback30.775/31.006s. Group/source route denial0.115/0.109s. Immediate zero-live-session assertion then fails. | Full slice unqualified; Chrome not attempted. |
| Observation-corrected replay, `460952b28dcc408491b50ace4e9d16ac`, 450s | Same controller. Initial queries/reconnect pass. Updated-viewer GET200 renders Open form; POST500 at1.245s; unchanged readiness timeout120.037s. | New failure retained. Revocation correction not reached; Chrome not attempted. |
| Diagnosis only, `f60c3ef1e54a4067af9b4e7b8d731d0d`, 362s | Original POST handler is wrapped only to retain sanitized exception metadata and rethrow unchanged. First updated viewer reopens31.278s; no exception is observed. Stops after that one viewer. | HTTP500 not reproduced, cause unconfirmed. No complete browser qualification. |

Every run uses default-profile Firefox without a `network.notify.changed` override.
No HTTPS/CSP bypass, numeric gate relaxation or extra viewer is introduced. The
same-host isolated browser-container path does not qualify cross-VM firewall or
full desktop support. Existing fixed-host load and physical recovery evidence
remain separate. The first successful reopening observations do not erase the
later HTTP500. No speculative product correction is claimed for that failure.

## Confirmed harness correction and remaining defect

The first run reads the native session summary immediately after route denial.
The maintained browser test instead observes asynchronous removal inside five
seconds. The corrected helper includes control, route denial and native session
removal in one original five-second deadline. Group removal also requires exactly
one live Alice peer; source removal requires zero total sessions. Six focused
regressions cover delayed removal, expired budget and missing/wrong peers.
The replay fails earlier, so this correction has not qualified revocation on GCP.

A bounded attempt to extract safe HTTP500 frames after the replay finds its owned
log already removed by cleanup. No backup is accessed. The following diagnostic
captures exceptions before cleanup but does not reproduce the500. The instrumented
observer's tests prove unchanged arguments/return, rethrowing the same exception,
and exclusion of exception messages/local values. The diagnostic suite passes27
checks and two subtests. Earlier frozen manifests and first failures are unchanged.

## Cleanup and resource ledger

All three new leases verify unpublication, zero live registry sessions and zero
owned viewer/client containers, networks and viewer-home images. Task images,
browser stores, operation directories and temporary controller overrides are
removed. Final VM readback is TERMINATED, with the original single validation
disk and original1800-second STOP scheduling restored; automatic restart is false.
No raw logs, configs, credentials, browser profiles, query rows or private backups
are copied into the evidence packet.

Earlier usage2095s +487s +450s +362s = **3394s** against the original3600s ceiling.
Only206s remain, insufficient for a complete journey. The USD2 incremental cap,
USD11 GCP cap, USD25 combined cap and USD5 cleanup reserve are preserved; actual
invoice cost is not measured. No further VM start is authorized in this packet.

## Remaining clients and next decision

| Client | Current gate |
|---|---|
| Linux default Firefox | Complete private-GCP journey still unqualified; intermittent updated-viewer POST500 unresolved. |
| Linux actual Chrome | Corrected GCP journey not attempted because Firefox failures stop the phase; native CI passes separately. |
| Native macOS Firefox | Earlier private-GCP paced-widget failure retained; corrected complete native replay remains. |
| Native macOS Chrome159.0.8154.113 | Clean official universal PKG and untouched app pass Google signature, notarization, deep strict verification and Gatekeeper. Native arm64 headless launch passes; task profile removed. Profile-only normal CA trust and private-GCP journey remain. Earlier failed downloads remain retained. |
| Native Safari18.1 | Certificate-validation/session-proxy prerequisite unresolved. Remote automation remains owner-confirmed Disabled; no new listener is started. |
| Windows | Explicit owner hold remains. No billing upgrade or new Windows VM. |

The [prepared next attempt](evidence/research/dash006-candidate-gcp-2026-12-29/PENDING-QUALIFICATION-REVIEW.md)
requires explicit extension of aggregate runtime from3600 to4800 seconds, keeping
USD2 unchanged. One1200-second lease plus120s reserve totals4714s. Its retained-quote
cost model is USD1.6186006613, not an invoice. The owner-approval receipt is absent;
preflight blocks before CI/cloud operations or a start reservation. All32 local
checks and two subtests pass. The next scope is a complete instrumented Firefox-first,
Chrome-if-time attempt, with any new exception retained before cleanup. A passing
diagnostic alone cannot clear the earlier500 or authorize merge.

Full DASH-006, required remaining client cells and explicit owner acceptance remain
open. The owner is not being asked to accept the dashboard at this stage.

[Controlled receipts, reviewed source bundles and exact-byte provenance](
evidence/research/dash006-candidate-gcp-2026-12-29/README.md) retain all three outcomes
and the unexecuted next plan. Earlier diagnosis and correction history remain in
[the reopening investigation](dashboard-viewer-reopening-diagnosis-2026-12-29.md).
