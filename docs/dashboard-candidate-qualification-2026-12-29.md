# PR #160: private GCP qualification remains blocked

All50 PR checks pass at `7bdae9e3ac9db59d4cd74c66d4d04287ed3b73da`, including
the successful macOS26 capacity retry. The PR remains draft and unmerged, with a
**HOLD** recommendation. Private-GCP qualification has not passed: an earlier
updated-viewer POST500 remains unresolved, and the latest approved attempt stops
earlier on an old-route denial request timeout.

Frozen application: source `d50690b81d07510b22980cb3d6c93a938ac43031`, core image
`sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
The candidate's two controller modules load through a temporary owned overlay;
exact hashes and live PID are verified before each case. Baseline deployment
files remain unedited. No speculative product fix for the500 is claimed.

## Actual GCP outcomes

| Run | Observation | Disposition |
|---|---|---|
| First candidate, `4e77fdaaac89460c81ceb8bd8af8bcc9`,487s | Default Firefox146 passes TLS/publication/independent widgets/denial/reconnect. Both update reopens31.858/31.785s; rollback30.775/31.006s. Immediate zero-live-session assertion fails after route denial. | Full slice unqualified; Chrome not attempted. |
| Observation-corrected replay, `460952b28dcc408491b50ace4e9d16ac`,450s | GET200 renders Open; POST500 at1.245s; unchanged readiness timeout120.037s. | New failure retained; revocation correction and Chrome not reached. |
| Diagnosis only, `f60c3ef1e54a4067af9b4e7b8d731d0d`,362s | Original POST wrapped unchanged to capture sanitized exceptions. First updated viewer reopens31.278s; no exception observed. Stops after that viewer. |500 not reproduced; no complete qualification. |
| Owner-approved instrumented attempt, `9d646cc47f7a40f88a165d3620fa7eb8`,325s | TLS, publication, independent widgets, denial and reconnect pass; update commits19.588s. Old-route denial API request then raises TimeoutError before any reopening. | Actual denial-request HTTP status is unrecorded/unknown. POST500 is not reached or cleared. Chrome, rollback and revocation are not attempted. |

All cases use Firefox's default network-change setting with no HTTPS/CSP bypass
or numeric gate relaxation. The same-host isolated browser-container path does
not qualify cross-VM firewall or desktop support. Existing fixed-host load and
physical recovery evidence remain separate. The first successful reopens and
later diagnostic do not erase the500 or later timeout.

## Confirmed harness corrections

Native session removal is asynchronous. The first correction observes removal
and exact surviving peers within one original five-second budget including
control and route denial. Its GCP revocation cells have not yet been reached.

The latest failure identifies the old-route request boundary, not a browser
navigation or new POST500. Source review confirms that a single three-second
request timeout aborts the five-second observation early; a late403 also returns
before the deadline check. The new helper retries only request timeouts within
the original remaining budget, rejects late success, retains statuses/timings/
timeout counts, and propagates TLS failures. Underlying transport cause remains
unconfirmed; no unrecorded response status is inferred.

The prepared update/rollback check now matches maintained CI: prove the same
current sessions nativeHTTP200 before activation and exact403 afterward, then
independently accept403/503 as old-route unavailability. A503 never substitutes
for authorization denial. One five-second deadline covers both viewers' native
denial and old routes after activation. The bounded read-only control returns
only two validated current synthetic IDs into provider/client memory, never
evidence; no arbitrary account, session selector or SQL is accepted.

All59 focused checks and two subtests pass; Ruff passes. Tests cover partial
request timeouts, late403, TLS propagation, native/route status combinations,
foreign/missing/duplicate session bindings, no identifier output, resource bounds,
exact loaded modules and missing-approval gating. The controller bytes are unchanged.
This new correction has not executed on GCP and does not clear the earlier500.

## Cleanup, resources and next run

All four new leases verify unpublication, zero live registry sessions and zero
owned viewer/client containers, networks and viewer-home images. Task images,
browser stores, operation directories and temporary overrides are removed.
Latest VM readback is TERMINATED with the original single validation disk and
original1800-second STOP scheduling restored; automatic restart remains false.
No raw logs, configs, credentials, actual session IDs, browser profiles, query
rows, private keys or backup contents enter the evidence packet.

The owner explicitly approves one1200s instrumented attempt and extends aggregate
runtime3600→4800s while keeping USD2 unchanged. That one start is now consumed.
Earlier2095s +487s +450s +362s +325s = **3719/4800s**, leaving1081s. The USD11 GCP,
USD25 combined and USD5 cleanup reserve remain unchanged; invoice cost is unmeasured.

A [reviewed next attempt](evidence/research/dash006-instrumented-gcp-2026-12-29/NEXT-RUN-REVIEW.md)
requests **one additional900s start**, Firefox first and Chrome if time permits,
with tests ending800s and120s stop/readback reserve:3719+900+120=4739/4800s.
No time or cost ceiling increase is requested. The unchanged full-ceiling model
is USD1.6186006613 using the retained quote, not a fresh price or invoice.
Its distinct additional-start approval receipt is absent; preflight stops before
CI/cloud access or a start reservation. The earlier one-start approval cannot
implicitly authorize this new start. No further run is currently authorized.

## Remaining client cells

| Client | Current gate |
|---|---|
| Linux default Firefox | Complete private-GCP journey still unqualified; latest timeout and prior intermittent POST500 remain retained. |
| Linux actual Chrome | Corrected private-GCP journey not attempted because Firefox failures stop the phase; native CI passes separately. |
| Native macOS Firefox | Earlier private-GCP widget failure retained; corrected complete native replay remains. |
| Native macOS Chrome159.0.8154.113 | Untouched Google-signed/notarized app passes strict verification and Gatekeeper. Local normal TLS control passes with sandbox explicitly enabled: untrusted CA rejected, profile-only CA accepted in two independent contexts, wrong hostname rejected, cookie isolation preserved. Profile/keys/listener removed. Private-GCP journey remains. |
| Native Safari18.1 | Certificate-validation/session-proxy prerequisite unresolved. Automation remains owner-confirmed Disabled; no new listener. |
| Windows | Explicit owner hold remains. No billing upgrade or new VM. |

Full DASH-006 and explicit owner acceptance remain open. This is engineering
review evidence, not an acceptance request or production rollout.

[Latest controlled evidence and exact-byte provenance](
evidence/research/dash006-instrumented-gcp-2026-12-29/README.md),
[earlier immutable candidate packet](evidence/research/dash006-candidate-gcp-2026-12-29/README.md)
and [reopening investigation](dashboard-viewer-reopening-diagnosis-2026-12-29.md)
retain every original outcome and the unexecuted preparation.
