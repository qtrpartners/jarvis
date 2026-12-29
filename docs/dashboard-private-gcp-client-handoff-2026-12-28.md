# Private GCP client qualification: blocked engineering handoff

December29 latest follow-up: all50 PR checks pass. The owner-approved instrumented
run stops on an old-route request timeout before reopening; the earlier POST500
remains unresolved. Confirmed harness timing/authorization-contract corrections
pass59 focused checks/two subtests but have not replayed on GCP. Cleanup/stop/
restoration pass; aggregate use is3719/4800s after the explicitly approved time
extension. That one-start approval is consumed. Native macOS Chrome's local
normal-TLS prerequisite now passes; its private-GCP journey remains open.
See the [current qualification and merge disposition](dashboard-candidate-qualification-2026-12-29.md).
Earlier results and pending statements below describe their original checkpoints.

Status: **not ready for full client or owner acceptance**. Owner: Joshua Myers.
The current instruction authorizes bounded qualification, not a waiver or a
production rollout. PR #158 and #159 are merged. All50 checks on merged main
`b27290f1f72a8fc8d67265fe7f82706b4f1682e2` pass; the original macOS capacity
cancellation and successful targeted retry are retained separately.

The frozen application remains source
`d50690b81d07510b22980cb3d6c93a938ac43031`, GCP core image
`sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
The historical runs below use that unchanged subject. The December29 follow-up
confirms the updated-viewer cause and proposes a controller correction; see the
[new diagnosis and verification boundary](dashboard-viewer-reopening-diagnosis-2026-12-29.md).
Its default-Firefox paced widget checks pass, but the new controller still needs
fresh CI/review and exact-subject GCP qualification. Historical observations below
remain retained as recorded; they do not describe a passing corrected candidate.
Existing fixed-host p95 and physical recovery proofs remain separate; these new
functional cases do not replace them or claim new capacity acceptance.

## Actual outcomes

| Client | Passing evidence | Remaining gate |
|---|---|---|
| Linux x86_64 / actual Chrome159.0.8154.112 | Normal TLS chain/hostname/exact leaf for Hub and both viewer origins; login; exact owner publication; ungranted third denial; two initial viewers in32.37/32.86s | Independent-widget target times out; corrected pacing has not replayed on GCP; later recovery/revocation cells unqualified |
| Native macOS15.1 arm64 / Firefox146.0.1 | Same real private-GCP TLS through authenticated IAP; login/publication; first governed query in0.845s | Second two-arrow target reaches the requested slider value but receives HTTP429; expected result missing at30s |
| Isolated native Linux x86_64 / default-profile Firefox146.0.1 | Normal private TLS; publication/audience/copy-route denial; independent queries in0.886/0.897s; reconnect in6.098s; update commits in20.616s | Updated-viewer readiness times out; rollback and live group/source revocation not reached; cause unconfirmed |
| Native Safari18.1 | Default session can be created; actual session reports acceptInsecureCerts=true even when prerequisite requests false | Certificate-validation gate blocks the current component; corrected editor assertion and private-GCP Safari acceptance remain open |
| Native macOS Chrome | Official archive/disk-image bytes and signature results retained | CFT has an ad-hoc signature without the required Google identity; stable image fails arm64 signature validation; neither browser is executed |
| Windows | Earlier provider rejection/cleanup retained | Explicit owner hold remains; no new attempt or billing change |

Linux browser clients use the pinned official Playwright Linux base on the native
GCP x86_64 host, with an internal network namespace and a relay restricted to the
three approved HTTPS origins. TLS remains end-to-end and is not decrypted by the
relay. This does not claim cross-VM firewall or full desktop/P10 support. Actual
Chrome retains the root-fixture no-sandbox constraint. Native macOS Firefox uses
task-scoped profile/request trust and loopback IAP relay; system trust, DNS and
proxy settings are unchanged. Default Firefox's network-change preference is not
overridden. Other required unavailable OS/architecture cells remain open.

## Confirmed harness corrections and unresolved recovery

The first private trial assumes a successful publication receipt contains
`active_release`. The actual API returns `state`, `version`, `request`; a fresh
status read supplies the active release. The correction checks both the committed
receipt/version and exact status. Three contract tests pass and the next trial
passes owner publication. Original failure bytes remain retained.

The later input diagnostics show trusted keys, correct slider value, focus,
open WebSocket and HTTP429 for the second rapid target. The unchanged
`GuardedProxy.prepare` rejects widget POSTs less than100ms apart. The new harness
had sent two arrows without awaiting the first governed result. The maintained
dashboard `step` waits for that result after each key. Six local Marimo0.26.1
controls pass without the governed ingress guard; they do not repair or qualify
the GCP boundary.

The V4 harness now awaits each real intermediate result and respects the existing
ingress spacing. Its entire target still has one30-second deadline. A focused
regression rejects early or overlapping input and passes the corrected sequence.
No application guard, TLS/CSP/authority check, viewer count or120/30/5-second
gate is relaxed. [Correction source and custody](
evidence/research/dash006-private-gcp-2026-12-28/CORRECTION-V4.md) are retained.

**V4 has not been replayed on GCP.** A guarded continuation of the existing third
lease first observes the terminal Linux Firefox report. That report exposes a
different updated-viewer readiness timeout, beyond the widget-only correction's
stop condition. The continuation stops and cleans up before installing/running
V4. It starts no VM and does not extend scheduling. No updated-viewer cause or
application fix is asserted. Historical failures cannot be replaced by the local
pacing regression or an inferred future pass.

## Resource and cleanup disposition

Three starts of the same VM, ID6192284370663884062, use a conservative total
execution window of1340 seconds (22m20s), below the original3600-second envelope.
The initial two-start layout is revised only after stopped receipts release its
unused reservation; no financial/time ceiling increases. Each provider stop
remains1800 seconds with automatic restart disabled. The subsequent fourth,
diagnosis-only start is reported in the December29 follow-up; aggregate usage
is now2095 seconds, within the same3600-second envelope.
The full reserved model remains USD1.420200496 within USD2 incremental,
USD11 GCP and USD25 combined, preserving USD5 cleanup. Invoice costs are not
measured. No paid client VM, cloud role, firewall or billing change is created.

First-trial viewer cleanup and backup succeed, but its client wrapper treats an
already-absent base image as unresolved. The next lease verifies that absence,
zero prior client resources and exact prior-directory removal before new tests.
The final cleanup/readback verifies:

- VM TERMINATED with its original validation disk and stop policy preserved.
- Zero owned viewer/client containers and networks, zero viewer home images and
  zero live registry sessions; final service unpublished and charges retained.
- Task browser stores and operation directories removed; task images removed
  without broad pruning; no active local task controllers or IAP forwards.
- Safari WebDriver/component backends stopped; owner confirms remote automation
  **Disabled** again. January12/19/27 retention remains unchanged.

Local NSS3.135/NSPR4.41 tooling remains installed. Homebrew automatically cleared
stale package caches during that installation; no unrelated installed package or
user document removal is claimed. Failed official Chrome downloads remain in
private custody for review; their temporary disk-image mount is detached.

Automatic approval review rejected optional private-backup download/parsing
because it contains database/session material outside the browser-test scope.
The download never occurred; the backup is not accessed through another path.
All diagnostics here use bounded browser observations and synthetic local
controls. Raw logs, private configs, SQL snapshots, tokens, cookies, query rows
and browser state are excluded from the repository evidence.

## Next acceptance gate

The updated-viewer cause is now confirmed in the December29 diagnosis. Finish
candidate CI/review for the controller correction. Requalify the paced-input Chrome/Firefox
journeys, update/rollback and live group/source revocation only after that cause
is established. Resolve Safari's validation baseline, native Chrome signature
failure and the remaining declared client cells. Windows stays held unless the
owner changes that decision. Present a new exact-subject packet for explicit
owner acceptance after the required technical cells pass.

This packet is a blocked engineering handoff. Full DASH-006/P10 completion,
other-provider maturity and production/editor acceptance are not granted.

[Controlled results and source archive](
evidence/research/dash006-private-gcp-2026-12-28/) include all first failures,
passing boundaries, phase stop conditions, source indexes and cleanup readbacks.
[Provenance](
evidence/research/dash006-private-gcp-2026-12-28/provenance.json) binds their exact
bytes. The source archive contains only whitelisted reviewed code/docs; the
latest driver and pacing regression are also readable as text.
