# Exact-candidate GCP result review

Prepared December29; the [completed exact-candidate Firefox/Chrome run](
evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md) now passes functional,
snapshot and cleanup gates. Independent VM/local verification is complete. **Full
owner acceptance remains pending.** The earlier local-preflight failure is retained.
Use the production-project-template release-readiness and verification-loop model:
each requirement has an exact subject, evidence, pass rule and accountable decision.

## Evidence to inspect after the single attempt

Inspect only the run's controlled reports and safe metadata. Preserve original
failures alongside any passing evidence. Do not publish browser profiles,
credentials, private configurations, SQL/backup contents or unrestricted logs.
Missing, skipped, interrupted and not reached are distinct from passing.

| Requirement | Evidence and pass rule | Reviewer |
|---|---|---|
| Exact subject | Bind approval, manifest/archive SHA, candidate `46add404b976d3401d9ae0ba832802b66f2c1bb1`, all 50 exact-head CI checks, base source/image/lock, five module hashes and live controller PID. Initial and per-client loaded proofs must agree. | Maintainer/release |
| Authorized single attempt | Cross-check worker/start claims, timestamps and execution operation. Same unused start; valid December 30 UTC window, no second attempt. A calendar receipt proves scheduling only. | Operations |
| Admission | `before-publication-admission.json` and subsequent native gates must show actual `dev` scope, December 30 UTC day, matching catalogues and full remaining-journey headroom without resets. | Operations/data |
| Fresh snapshot | `snapshot-policy-install.json` and `before-publication-backup.json`: exact paired policy, bounded dump/archive, immutable generation and verified size/CRC/SHA readback before any publication. | Operations/data |
| Observation validity | Live labelled canary capture and matching PID/observer SHA before real observations; retain real bounded pre-cleanup capture separately. A synthetic canary is not the original 500 reproduction. | Security/maintainer |
| Firefox identity/profile | `macos-firefox-controlled-result.json`: native macOS 15.1 ARM64 Firefox 146.0.1, full 400 seconds, default profile network preference observed unchanged, strict TLS/CSP and real binary identity. | Research/security |
| Chrome identity/profile | `macos-chrome-controlled-result.json`: same OS/architecture, actual signed Chrome 159.0.8154.113, full 400 seconds, strict TLS/CSP and requested sandbox. Chrome is not reached if Firefox fails. | Research/security |
| Functional journeys | Both reports must pass login/publication, independent viewers/widgets, copied/third-viewer denial, reconnect, update and rollback reopening, allowed-peer survival, unpublish and durable retry. Evaluate the complete report, not initial publication alone. | Research/data |
| Revocation | Both group/source persistent observers must be operation/case/action bound, start their clock before mutation dispatch, show native authority and retired-route denial within five seconds, then stop. Explicit old-route 403/503 is required. Control-call return latency alone is insufficient. | Security |
| Final snapshot | `final-backup.json` must have the same verified immutable metadata/policy constraints. If preflight snapshot failed, record the intentionally skipped final snapshot rather than retrying it. | Operations/data |
| Cleanup | Verify local profiles/listeners/processes, owned native viewers, operation directories/markers/containers/networks/images, VM stop and original 1,800-second STOP/no-restart policy. Corroborate `restored-stopped-vm.json` with independent readback. A snapshot failure cannot excuse resource residue. | Operations |
| Full completion | `execution.json` must have `qualified_phase`, `cleanup_verified`, `snapshot_readiness_verified` and `resource_cleanup_verified` exactly true, with no executor error. Cross-check both browser reports and worker result/hash; an exit code alone is insufficient. | Maintainer/release |
| Budget and retention | Record actual conservative elapsed and aggregate usage, provider start/stop readback, remaining ceiling and model versus invoice distinction. Retain existing charges/backups/data and the separate retention schedule. | Operations/owner |

The local files are `scheduled-worker-result.json`, `scheduled-executor-output.json`
and `runs/candidate-qualification-macos-<operation>/execution.json` under the approved
plan directory. Resolve the actual operation from its controlled execution state;
do not choose whichever historical run happens to pass. Hash and index only safe
published artifacts after review. Report functional, snapshot and cleanup outcomes
separately even if the combined attempt fails.

## Acceptance handoff worksheet

This worksheet remains blank until evidence is available. Joshua Myers is the named
research/security/data/operations owner. Agent preparation and test approval are
not owner acceptance. Submit a final acceptance request only after remaining
required client/support cells and normal merge review have an explicit disposition.

| Decision field | Required entry |
|---|---|
| Candidate and approved evidence bundle | Candidate46add40 and [completed bundle](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md) prepared; owner decision pending |
| Accepted browser/OS versions and support window | Named measured cells, support policy and owned unresolved cells; pending |
| Security/data review | Current grants, revocation, isolation, snapshot custody and restore compatibility disposition; critical inherited PyArrow alert245 and applicable patched-baseline qualification; pending |
| Operations review | [Technical source-applicability review](evidence/research/dash006-source-applicability-2026-12-29/REVIEW.md) complete; owner disposition of current capacity/physical-recovery boundaries, guide approval, cleanup, retention and monitoring/support ownership pending |
| Merge review | Exact candidate decision and post-merge CI/evidence binding as applicable; pending |
| Owner decision | Approve, approve with explicitly owned risks, or block; named owner, timestamp and exact scope; pending |

Windows remains held; Safari prerequisites and Intel/Linux ARM64 browser evidence
remain open. The scheduled Firefox/Chrome run cannot close those cells. Historical
load/physical-recovery evidence is retained under its original source and failure
boundaries; the browser run supplies no new load or physical-recovery claim.

The isolated local guest installation adds no Safari browser acceptance: its
adapter readiness was not verified and no native guest probe ran. Its closed
lease and retained-storage cleanup are [recorded separately](evidence/research/dash006-isolated-macos-local-result-2026-12-30/REVIEW.md).
Operator Safari automation restoration is now confirmed Disabled.
