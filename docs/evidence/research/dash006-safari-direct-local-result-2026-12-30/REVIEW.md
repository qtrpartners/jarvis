# Native Safari local component qualification — PASS

December 30, 2026, 13:07:37–13:08:50 UTC. Real Safari **18.1**
(build20619.2.8.11.10), macOS **15.1 / 24B83**, ARM64. This is a measured old
compatibility snapshot, not a maintained-version support claim.

## Result and exact subject

The [final native result](result.json) passes token login, actual slider
recomputation (4→9 and4→16), two separate Linux Marimo backends, independent widget
state and no editor rendered. The corrected editor selector has positive/negative
controls through an open shadow root. Widget round trips establish interaction;
WebSocket frame counts are unavailable and are not invented.

Safari returned literal `acceptInsecureCerts: false`; the request omitted that
key. The trusted public TLS control passed. For the untrusted task certificate,
Safari generated certificate-unknown TLS alerts and **zero application GETs**.
The positive control verifies public PKI, not a private dashboard certificate.
A synthetic same-origin cookie control observed separate automation-window
cookies; it is not Hub identity, authorization or revocation acceptance.

The [pinned plan](plan.json) identifies cached ARM64 image
`sha256:9211502d9fc56c3d71354c860fcb496d110fa2ff3a434701dd57e6e4f9bef150`,
source750a954b979ed8491dd78bf11f9845dce7fb2765. The backend preflight reads installed
Marimo0.26.1 and PyArrow25.0.1. This legacy cached image has no frozen runtime-profile
manifest and **is not the current qualified GCP candidate image**. Source harness
hashes and the synthetic notebook hash are retained. No dataset or backup is read.

## Corrected harness startup race

The [first segment](result-first-segment.json) passed TLS/editor controls but
rejected Docker's transient pre-running state. The [task lifecycle events](docker-first-attempt-events.json)
show create/attach/start followed by task cleanup kill/die137/destroy, rather than
an independently observed application crash. The readiness check now waits through
nonterminal startup states and rejects exited/dead states. The continuation
preserved the original **13:22:37 UTC deadline**; it did not reset the900-second
work window or enlarge the resource limits. The final segment completed at13:08:50.
The initial failed segment is retained, not overwritten as a pass.

## Cleanup and remaining gates

[Independent cleanup](independent-cleanup.json), observed13:09:06 UTC, confirms
zero task/preflight containers, zero SafariDriver/runner processes and zero
temporary fixture directories. The runner likewise reports no cleanup errors.
Only task resources were stopped/removed. No VM/GCP start, image download, host
trust, proxy, DNS or firewall modification occurred. GCP usage remains9399/10800
seconds with USD2.65 cap; no further GCP start is approved. Windows stays held.

The owner confirmed automation enabled for this run, then explicitly confirmed
it **Disabled** after cleanup. The [restoration receipt](host-setting-restored.json)
records owner attestation, not automated setting readback. The task's SafariDriver
listener is stopped; local resource and setting cleanup are complete.

This pass establishes **local native Safari component compatibility only**.
Actual Hub publication/update/rollback, grant denial/revocation, recovery, private
certificate/routing and the full exact-candidate GCP Safari journey remain open.
The retained isolated VM stays closed; this run does not restart its consumed
lifecycle. Other declared client cells, support-version decisions, owner document
review and the critical PyArrow security disposition remain open. No merge, full
DASH-006 completion or final owner acceptance is requested or recorded.

Only controlled JSON and source are included. Private raw browser/backend logs,
keys, tokens and screenshots are excluded. [Artifact hashes](artifact-sha256.json)
cover the included result and source files.
