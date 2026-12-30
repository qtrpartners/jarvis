# Exact-candidate private GCP qualification — PASS

**Native default-profile Firefox 146.0.1 and actual signed Chrome 159.0.8154.113
pass the full functional journey on macOS 15.1 ARM64.** Worker exit0; snapshot
readiness, resource cleanup and overall cleanup all pass. This is not full DASH-006
acceptance, a merge approval or a new load/physical-recovery qualification.

## Exact subject and execution

PR160 candidate `46add404b976d3401d9ae0ba832802b66f2c1bb1`, all 50 exact-head
CI checks pass; draft/open/unmerged. The retained app base is
`d50690b81d07510b22980cb3d6c93a938ac43031`, Artifact Registry image digest
`04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`, profile
lock `a7a7c95388e4f0c5c6d4ae03f7bc125a8dc290cd79b795cdb48cd457a352be7c`.
[CI clearance](candidate-ci-clearance.json), [execution](execution.json).

Operation `769fd30c3b214af896de0626544f5d06`; approved direct worker began
00:30:05.883778Z December30 (7:30pm Indianapolis December29) and completed
00:44:14.066750Z. The earlier7:01pm scheduled invocation failed local preflight
without starting GCP; its [original failure](../dash006-scheduled-preflight-result-2026-12-30/REVIEW.md)
is retained. The owner explicitly authorized this corrected invocation using the
same unused VM start. [Preparation/approval](../dash006-system-tools-retry-2026-12-30/REVIEW.md),
[receipt](owner-client-plan.json), [worker result](scheduled-worker-result.json).
Manifest `f4feb9dff4ec31736803d466d4d07cfc3dae940e723fd9af650470537448218d`;
all 80 frozen bindings were reverified after completion. The five overlay hashes
match before/after both clients under the same live controller PID 2324:
[initial](initial-loaded-controller.json),
[before Firefox](before-macos-firefox-controller.json),
[after Firefox](after-macos-firefox-controller.json),
[before Chrome](before-macos-chrome-controller.json),
[after Chrome](after-macos-chrome-controller.json).

## Browser gates

Both reports retain full 400-second phase budgets, not expired/clipped; native binary
versions, strict TLS/CSP, task-only CA/profile trust and normal network preference
policy pass. Chrome sandbox is requested; Firefox's unchanged network preference
is observed. An authenticated loopback IAP relay transports TLS without terminating
it. Global DNS/proxy/trust remains unchanged; this is not a separate cross-VM
firewall qualification. [Native preflight](native-client-preflight.json),
[Firefox report](macos-firefox-controlled-result.json),
[Chrome report](macos-chrome-controlled-result.json).

Both pass login/publication, third/copy-route denial, individual/group independent
widgets, reconnect, update and rollback reopening of both viewers, current native
403 and retired-route explicit403/503, allowed-peer survival, unpublish and durable
retry. All update/rollback denials complete within five seconds. Chrome's rollback
case retains one request timeout followed by old-route 503 at 3.128 seconds; native authority
is 403 and the combined observation completes in 3.287 seconds. It is a passing explicit denial,
not a timeout or redirect counted as denial.

| Browser | Group revocation/native removal | Source revocation/native removal | Five-second persistent observer |
|---|---:|---:|---|
| Firefox 146.0.1 | 2.892s | 1.821s | PASS; scope/clock/deadline and process-stop checks pass |
| Chrome 159.0.8154.113 | 1.930s | 1.690s | PASS; scope/clock/deadline and process-stop checks pass |

Live labelled capture is verified in PID 2324 and collected before operation cleanup.
[Canary](live-canary-capture.json), [final capture](before-operation-cleanup-capture.json).
The canary is observer verification. The exact original historical Chrome 500
stack/URL remains unavailable; this run does not reconstruct that missing evidence.

## Quota, snapshots and cleanup

[Native admission](before-publication-admission.json) verifies actual dev scope,
December30 UTC day, registered catalogues and enough CPU/memory/per-owner allowance
for the full journey, without quota/history reset. Both per-client admission gates
also pass. The approved paired 64 MB SQL/2MB config/69MB archive policy is installed
with source/owner/mode proof. [Policy receipt](snapshot-policy-install.json).

| Fresh immutable snapshot | SQL bytes | Archive bytes | Generation/size/CRC/SHA readback |
|---|---:|---:|---|
| [Before publication](before-publication-backup.json) | 51,289,768 | 12,725,546 | PASS |
| [Final](final-backup.json) | 55,087,159 | 13,662,980 | PASS |

Existing backups, data and charge history are retained; no existing private backup
contents are opened/downloaded/parsed. This verifies live snapshot readiness, not
an actual new provider restore. Larger restores require the pinned updated
entrypoint/helper; physical-recovery applicability remains separately reviewed.

[Final owned cleanup](final-owned-cleanup.json) records zero containers/networks/
home images/live registry sessions, unpublished state and 168 historical admissions
with retained charges. The actual owner HTTP unpublish/durable retry is recorded
in each browser report; the later cleanup helper does not repeat that test.
[Operation cleanup](final-client-cleanup.json) confirms exact task directory,
owned containers/networks/images removal. Candidate override, local browser stores,
configs/CA, listeners and SSH socket are removed; no matching operation processes
remain. [Independent verification](independent-verification.json).

Independent [GCP readback](independent-stopped-vm.json) confirms VM 6192284370663884062
TERMINATED and original 1,800-second STOP/no automatic restart restored. Provider start
00:30:46.248Z, stop00:44:08.904Z. Conservative 826 seconds includes startup/stop
margin; aggregate 9,399/10,800 seconds, 1,401 remain. The retained total model is
USD 2.378969295 against the approvedUSD 2.65 incremental cap, **not an invoice**.
The sixteenth plan VM-start allowance is consumed; no further start/retry is approved.

## Owner handoff

The macOS ARM64 Firefox and Chrome exact-candidate cells are technically complete.
The [current readiness packet](../../../dashboard-gcp-owner-acceptance-readiness-2026-12-29.md)
retains Safari strict-certificate/proxy/editor prerequisites, macOS Intel/Linux
ARM64 browser evidence, held Windows, version/support-window decisions, load/physical
recovery applicability, guide review, normal merge review and explicit named owner
acceptance. Joshua Myers remains the research/security/data/operations decision
owner. Safari automation stays Disabled. No merge, rollout, support waiver or final
acceptance is included in this run.
