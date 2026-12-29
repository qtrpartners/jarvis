# DASH-006 native control diagnosis and bounded macOS qualification

Status: **prepared; one additional macOS start and this control adapter need explicit
owner approval**. Prepared 2026-12-29T12:55:01.131005+00:00. Implementation/review: Codex. Resource and final
research/security/data/operations decision: Joshua Myers. PR160 remains draft/unmerged.

## Retained results and confirmed defect

The [completed Linux evidence](../dash006-qualified-clients-2026-12-29/REVIEW.md) remains
qualified at controller `dc6188a9fab4e2c865299c7326d9213b2dfba563`: default Firefox146.0.1 and actual
Chrome159.0.8154.112 both pass the complete private-GCP journey, including both
update/rollback reopen pairs, native200-before/403-after and old-route denial,
live revocation and cleanup. Their rollback POST500 does not recur. The50 current
candidate CI checks/nine native cases stay separate from missing client cells.

The owner-approved macOS cache-corrected attempt51bc122e2ac7473ea421a043f96e0174
launches native Firefox146.0.1 successfully. It passes normal private TLS/login,
initial publication, denied third/copy routes, independent real widgets and
reconnect recovery. Cold viewers are33.161/29.296s; functional widget observations
0.872/1.706s; reconnect4.399s. These are not capacity/performance acceptance.
It then fails in current-viewer-sessions control **before update publication,
update/rollback reopening or live revocation**. Chrome is not started.
The [partial review](macos-partial-review.json) binds exact source, initial/before
module/PID proofs, controlled reports and cleanup. No application HTTP500 is observed
in this failure and no full macOS pass is claimed.

The BrowserProbe invokes gcloud for native controls under its temporary HOME.
Source inspection shows this is the only RuntimeError path at that stage. The
original privacy-limited report omits subprocess stderr. A [read-only local control](local-controls/gcloud-HOME-diagnosis.json)
shows gcloud has an active account under the coordinator HOME and none under the
task HOME, with no explicit CLOUDSDK_CONFIG override. No account identifier or
credential is retained. This confirms a deterministic native harness configuration
defect; additional remote failures cannot be ruled out by that omitted stderr.

## Corrected control boundary and evidence-changing reassessment

Keep the browser HOME/profile/cache/TLS settings unchanged. A task-only executable
adapter accepts the existing frozen BrowserProbe's exact four-action command shape:
current-viewer-sessions, summary, group-revoke, source-revoke. It checks the fixed
project/zone/VM, exact script/operation/case, exclusive start reservation and the
owned live SSH control socket. It delegates only those commands through the
**already-authenticated IAP SSH master**. No gcloud account/configuration is copied
into the client environment and no new SSH connection fallback is permitted.
OpenSSH ignores global config for this call and uses the explicit master socket.

Remote execution has a4s timeout plus1s forced-stop grace; local SSH capture is
bounded at5.5s. Valid replies are at most8192 bytes and must match the requested
action's schema, including two distinct scoped session IDs. IDs stay in requesting
process memory and are never written to diagnostics. At most128 safe action/status/
timing/error-code records are retained under a32KiB bound; no raw stdout/stderr,
credentials, private config or widget/query payload is recorded. This accommodates
both original five-second polling windows instead of imposing a lower event count.
The BrowserProbe's **120s cold /30s query /5s denial bounds remain unchanged**, with
the denial timer still starting before the control call. A slow control can fail
that gate; this adapter supplies no deadline extension.

This is the third evidence-changing harness correction in this client slice
(shared installer, native cache discovery, native control context). The slice is
reassessed here: retain all failures; freeze successful Linux and application bytes;
correct only the demonstrated native control boundary; verify scope, deadline,
transport and privacy failures locally; permit at most one explicitly approved
provider attempt. **Another failed required gate ends this slice for reassessment;
no repeated or automatic retry follows.** No source or client gate is waived.

All remote payload files, BrowserProbe and four controller hashes are byte-identical
to the qualified Linux subject, verified by the original manifest/hashed completion
ledger and per-file bindings. The adapter is local only. Native preflight rechecks
Firefox146.0.1 arm64/cache and Chrome159.0.8154.113's pinned signed PKG/Gatekeeper.
**144 tests plus2 subtests and Ruff pass**. Tests exercise all four actions and
reject foreign VM/project/script/operation/case/socket, unreserved operations,
symlink/file masters, malformed/oversized replies, nonzero/timeout transport,
wrong result shapes and diagnostic disclosure. A real local SSH negative control
fails immediately with a missing master and fallback disabled. The initial sandbox
fixture-bind errors are retained separately and the full allowed-socket suite passes.
See [validation](validation.json). No provider start occurs in preparation.

## Exact proposed authority and budget

Manifest SHA256 `7eda76869a153c1ca24b9a7003ae4910f298b4883420ac50d0c16391e5c250ac` ([manifest](candidate-manifest.json)).
Source archive SHA256 `96cd9d7973bd6aed98eff99341d31ac30f7ba751db09a0a56eacbe79af3ccab6` ([archive](prepared-client-source.tar.gz));
the adapter alone has executable0700 mode. The archive contains only frozen source,
tests and manifest, not owner receipts, starts, execution data, private configs or logs.
Earlier approvals, consumed start claims and failed attempts remain immutable.
The new strict receipt requires explicit approval of this bounded adapter and one
additional macOS start before CI/cloud access or a reservation; old receipts fail.

Current usage is **5,475 of6,600 conservative seconds**, leaving1,125. Four starts
are consumed. Request exactly **one additional macOS start**, maximum1,000 provider
seconds, test stop at880s and120s additional conservative stop/readback reservation:
`5475 + 1000 + 120 = 6595 ≤ 6600`. Five seconds remain unreserved. The provider hard
stop and cleanup reserve are binding; stop rather than extend the ceiling.
**No time or cost cap increase**: USD2 incremental, USD11 GCP, USD25 combined and
USD5 cleanup reserve remain. Retained quote arithmetic for6600s is USD1.9162;
this is not a current price guarantee or invoice reconciliation.

Run native Firefox first, then actual Chrome only if sufficient time remains.
A skipped second browser remains unqualified. Exercise private TLS/login,
individual/group publication and independent widgets, third/copied-route denial,
reconnect, exact native before/after and old-route denial, update/rollback and both
reopen pairs, group/source revocation and unpublish. Verify source hashes/PID
before/after each client. Preserve normal TLS/CSP, native authority/quotas and
Firefox default network preference. Stop on first required failure, wrong source/
client, budget limit or cleanup uncertainty; never start another phase automatically.

## Cleanup and acceptance boundary

The completed macOS attempt uses287 conservative seconds. It closes Firefox and
removes task profiles, HOME/CA/config and relay/control socket. Remote cleanup
verifies zero live sessions/owned viewer and client resources, removed override/
operation directory, VM TERMINATED and original1800s STOP scheduling restored;
[independent provider readback](independent-stopped-vm.json). No private backups,
IAM/firewall/billing or global trust/DNS/proxy settings are changed/accessed.
Apply the same cleanup and retained-charge checks after the proposed attempt.

Linux qualification remains valid. Native Firefox remains partial, Chrome
unattempted, Safari's strict-certificate/current editor gate remains open with
automation **Disabled**, macOS Intel browser cells remain untested and Windows is
owner-held. Full DASH-006 owner acceptance remains open. This resource decision
supplies no merge, client waiver, full cross-platform/provider support or JPR-030
editor acceptance. The owner handoff must retain all remaining matrix rows.
