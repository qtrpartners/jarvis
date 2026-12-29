# Prepared full qualification with persistent revocation observers

Historical preparation: the owner subsequently approved this exact start and both
cap increases. The single attempt is consumed and fails update old-route denial
before either revocation observer; cleanup is verified. See the [completed result](
../dash006-persistent-qualification-result-2026-12-29/REVIEW.md). The reviewed proposal
below is retained as prepared.

Status: **integrated and locally verified; no provider start or reservation**.
Prepared 2026-12-29T14:51:28.804077+00:00. Implementation and local verification: Codex. Accountable resource
and research/security/data/operations owner: Joshua Myers. PR160 remains draft and
unmerged at `dc6188a9fab4e2c865299c7326d9213b2dfba563`; all 50 checks pass.

## Change and evidence boundary

The [fresh diagnostic](../dash006-timing-diagnostic-result-2026-12-29/REVIEW.md)
observes the clean native peer state 1.443s after commit acknowledgement, received
at1.520s with route403 at0.243s. It separates import/setup and server/client intervals
without recovering the historical failed run's cleanup instant. No production
cleanup defect was confirmed and **no production controller change is made**.

The complete native qualification journey now uses the bounded persistent observer
for **both group and source revocation**. All original TLS/login/publication,
independent widgets, third/copied-route denial, reconnect, update/rollback reopening,
native200-before/403-after, old-route denial, surviving peer and unpublish/idempotence
checks remain. Native Firefox146.0.1 runs first; actual Chrome159.0.8154.113 follows
only after a full Firefox pass, cleanup and at least420s of remaining test budget.
A skipped second browser leaves the phase incomplete. Neither prior Linux passes
nor the diagnostic are relabeled as a new complete native pass. This is the complete
functional client journey; it does not rerun physical host/registry replacement or
load qualification. Those retained records require applicability review at handoff.

The [BrowserProbe diff](browser-probe-integration.diff) adds only the observer
dispatch branch and CLI option. An AST comparison removes exactly those additions
and requires the rest to match the retained qualified source. Original BrowserProbe
SHA256 `e60f0e7d43b3b0161f6e01580ef3be2cff0aade6299b556adc496b209506e534`; prepared BrowserProbe SHA256
`6018b33d2d31d63a33526120a5414e1b6fb6565df422c60705350a33ee5fe3e2`. Every unrelated remote payload
and all four runtime controller files remain byte-identical to completed Linux.
The old native per-command adapter is narrowed to current-session lookup only for
the two pre-activation checks; it can no longer mutate or poll revocation.

## Unchanged gate and bounded protocol

Before each mutation, a task observer imports the unchanged provider control and
checks the exact native baseline: Alice1/Bob1/total2 for group, then Alice1/Bob0/total1
for source. Readiness is capped at7s. The helper is a single scoped SSH channel over
the existing owned/authenticated master, with no new connection fallback, gcloud
credentials in browser HOME or broad command interface. Each frame/request is
bound to the operation, macOS browser case, action and fresh correlation nonce.

The **client clock starts before sending the original mutation request**. Write,
drain, transaction acknowledgement, route403 and exact native count receipt share
the same five-second deadline. Group requires Alice1/Bob0/total1 and preserves the
allowed peer throughout; source requires Alice0/Bob0/total0. No timer reset, rounded
late value, delayed frame or server-only timestamp can produce a pass. The observer
must also finish its valid ordered stream within that gate; malformed/stale frames,
unexpected sessions, peer loss, bad baseline or missing commit fail closed.

Each helper performs exactly one original provider mutation and observes fresh
aggregate native counts at0.1s intervals for at most8s, at most82 samples, with
frames capped at4096 bytes. Its remote hard timeout is25s plus1s kill grace. The
client stops its qualification wait at5s; the remote window cannot extend that
criterion. A successful helper must exit0 within a separate1s cleanup wait, with
no new evidence admitted after the gate. Local close uses2s TERM then1s KILL;
cleanup/exit failure rejects qualification. The unchanged provider marker prevents
reapplying an action and requires group revoke before source revoke. The original
owner context is restored after the post-context acknowledgement wrapper, including
transaction failure; SQL, grants, quotas and native locking remain unchanged.

Frames retain server-local query bounds and client receipt intervals, not absolute
cross-clock subtraction or an inferred exact deletion instant. Session IDs remain
only in the existing private current-session lookup path; this observer protocol
has no ID field. Debug output is disabled only in task child processes. No raw
exception text, private config/profile, credentials, data rows or backup contents
enter the evidence packet.

## Local qualification of the harness

**218 tests and two subtests pass**; support/observer/coordinator/BrowserProbe/test
Ruff passes. The [validation](local-validation.json) and [verification loop](VERIFICATION.md)
retain the rubric, findings and three slices. Controls cover both mutations,
failed transaction/no invented commit, exact baseline, action/operation/case/nonce
binding, frame/order/size limits, peer loss, delayed cleanup/delivery, the original
five-second boundary, real local subprocess/stdin/stdout cleanup and the complete
qualify() journey with synthetic browser boundaries. Injecting failure in either
revocation prevents unpublish/completion and still closes Firefox.

The existing native client profile/cache, trust and malformed-report cleanup tests
remain. Read-only [native preflight](native-read-only-preflight.json) verifies
macOS15.1 arm64, Firefox146.0.1/executable hash, signed Google Chrome159.0.8154.113,
deep strict signature, Gatekeeper and package hash. No browser or provider is
started by preflight. Existing controller source CI remains50/50; these local
controls are **not actual private-GCP browser qualification**.

## Fresh resource lease for owner review

The diagnostic start is consumed. Current usage is **6,212/6,600 conservative
seconds**, leaving388; the incremental cap remains **USD2** until explicitly changed.
This preparation requests exactly **one additional start**, making at most seven
plan starts, with both increases below:

| Item | Proposed bound |
|---|---|
| Same existing VM | dash005-20261228, qtr-jarvis-stage, us-central1-a; ID6192284370663884062 |
| Provider hard stop / action | 1000s / STOP, automatic restart disabled |
| Test stop | 880s from the original start clock |
| Extra stop/readback reservation | 120 conservative seconds |
| Worst reserved aggregate | 6212+1000+120 = **7332s** |
| Aggregate ceiling increase | **6600 → 7400s**, leaving68s above reservation |
| Incremental client-plan cap increase | **USD2 → USD2.10 total**, not USD2.10 additional |
| Client order | Native Firefox first; actual Chrome only on full Firefox success and sufficient time |
| Start/retry limit | One new start; stop on first required failure; no automatic retry |

The [lease calculation](resource-lease-review.json) keeps the retained model:
`((seconds/3600)×(0.53609136+0.005)+0.40+0.35)×1.10`.
It gives **USD2.037225 at7332s** and
**USD2.048468 at7400s**, below the proposed USD2.10.
The retained compute rate matches the current indexed [Google compute row](
https://cloud.google.com/products/compute/pricing/general-purpose); the directly
checked [Google network page](https://cloud.google.com/vpc/network-pricing) confirms
the standard in-use IPv4 rate. The full compute page could not be opened in the web
tool. This planning model is not an invoice, discount or tax guarantee. Stop if
the approved cost bound cannot be honored even with time remaining.

The original USD11 GCP, USD25 combined and USD5 cleanup allocations remain binding.
The [pilot-withdrawal planning upper](../pilot-requirement-removal-2026-12-28/cost-estimate.json)
plus the proposed USD2.10 client-plan cap is approximatelyUSD10.0835, within the
GCP allocation; this is conservative planning, not billing reconciliation. No new
resource cohort, disk, billing upgrade, Windows VM, IAM or firewall change is included.

The coordinator requires a **new exact manifest-bound receipt** acknowledging this
start and both cap increases before constructing a run or consulting CI/cloud.
Old diagnostic/adapter receipts, old caps, wrong manifests and extra grants fail
closed. It rechecks50 exact-head CI results, unchanged source, the hashed completed
Linux ledger, the exact prior diagnostic execution/cleanup record and native client
prerequisites. The stopped VM and prepared last-start/last-stop timestamps must still
match, preventing an intervening start from silently reusing stale accounting.
No approval receipt or start reservation exists during preparation.

## Identity, cleanup and decision boundary

[Manifest](candidate-manifest.json) SHA256 `cfaaabe2a8911ed7cda60afea5db0441cf32feb48bda291bdc0758d30ef9dd7f`.
[Prepared source archive](prepared-qualification-source.tar.gz) SHA256 `21393d9b54bd98b0e58643c746edb05ac06019f3c22cc6305d5b9398bf7d7795`.
The archive contains frozen source/tests, the original BrowserProbe comparison and
verification rubric; no owner receipt, start claim, execution/profile/config, raw
log, credential or backup. All file hashes are checked before any start and payload
hashes again before remote activation. Exact four-module loaded proofs and live
MainPID are checked initially and before/after each completed browser journey.

Always close observers/browsers; remove task profiles/CA/config/HOME, relay/control
socket, helper/override/operation directory and owned client resources. Unpublish
and verify zero live sessions/owned residue; preserve unrelated resources and
retention. Existing server-side final snapshot routines may run, metadata only;
private backup read/download/parse remains excluded. Stop the VM, independently
verify TERMINATED, then restore and verify original1800s STOP scheduling. The
current [readback](stopped-vm-readback.json) already confirms the original stopped
VM. Wrong source/version/PID, authority ambiguity, disclosure, time/cost or cleanup
uncertainty stops the attempt.

No provider start, automatic retry, merge or full owner acceptance is authorized
by this preparation. Both full Linux journeys remain passing; the historical full
native Firefox journey remains failed despite successful update/rollback and the
fresh group diagnostic. Native Chrome's full journey, Safari's strict TLS/editor
gate and macOS Intel browser cells remain open. Safari automation stays Disabled,
Windows stays owner-held, and this lease cannot waive required client cells or
supply independent JPR030 editor acceptance.
