# Distinguish server cleanup from control latency: prepared diagnostic

Historical preparation: the owner subsequently approved the one-start diagnostic,
which completed with verified cleanup. See the [measured result](
../dash006-timing-diagnostic-result-2026-12-29/REVIEW.md). The original proposal below
is retained as reviewed; its start authority is now consumed.

Status: **prepared, unexecuted; one diagnostic GCP start needs explicit approval**.
Prepared 2026-12-29T14:14:23.121559+00:00. Implementation/review: Codex. Resource and final research/security/
data/operations owner: Joshua Myers. No qualification rerun, merge or full acceptance
is authorized. Current source remains `dc6188a9fab4e2c865299c7326d9213b2dfba563`; all50 checks pass.

## What is known and what cannot be recovered

The [retained native run](../dash006-native-result-2026-12-29/REVIEW.md) denies the
revoked route403 within1.321s. Its completed count replies at2.480s and3.815s still
report Alice1/Bob1; each remote call takes roughly1.1s. The next0.1s poll sleep
plus the next measured call cannot return before5.068s. The combined gate times
out at5.002788s and remains failed. The discarded late reply and missing server
timestamps mean actual cleanup before or after5s are both compatible with that
run. No local replay can retrospectively supply those missing observations.

**Local work now separates the components experimentally**, using a persistent
observer and distinct server/client intervals. The [calibration controls](local-calibration.json)
cover fast cleanup/slow delivery, slow cleanup/fast delivery, slow mutation control,
fast components and no cleanup within the bounded window. These are synthetic
controls, not GCP measurements. **111 tests plus2 subtests pass**, including a real
local process/stdin/stdout roundtrip, scope/ownership/receipt checks, exact single
mutation, transaction failure/no invented commit, privacy and failure cleanup.
Ruff passes the new diagnostic/support helpers. Copied runtime files retain their
qualified byte identities and repository CI rather than being reformatted to a
different standalone lint configuration. Read-only native Firefox preflight passes.

## The focused measurement

Use only native macOS15.1 arm64 Firefox146.0.1, with the existing task cache/NSS CA,
normal TLS/CSP and no network.notify.changed override. Set up the two existing
synthetic direct/group viewers, confirm independent real widget state and native
200 for both. No update, rollback, source revoke, Chrome or broad qualification
journey is rerun. Existing Linux qualification and prior reopening results stay
separate from this diagnostic.

Start a task-only remote observer over the already-authenticated IAP SSH master.
It imports the unchanged provider control module and verifies two native sessions
**before the five-second clock begins**. The client then starts its original
five-second clock before sending the one fixed group-revoke request. The observer
uses the original mutation function. A wrapper timestamps the first point after
the unchanged owner transaction context exits; this is a post-context commit
acknowledgement/upper bound, not a claim of the exact database commit instant. The
wrapper is restored even on failure and changes no SQL, quota or grant semantics.

| Recorded component | Clock and interpretation |
|---|---|
| Observer module import and ready/setup | Pre-clock cost; reveals repeated interpreter/import overhead separately |
| Request dispatch to post-context commit acknowledgement/control return | Server monotonic interval for the existing mutation |
| Each fresh native count query | Server timestamps immediately before/after; aggregate total/Alice/Bob counts only |
| Commit/count frame arrival | Client elapsed time from before request dispatch |
| Denied route403 and extra native403 check | Client receipt time within the original five-second window |
| First revoked-session zero / preserved Alice peer state | Separately identified; peer loss cannot be mislabeled as slow Bob cleanup |

No absolute server/client clock values are subtracted and no clock synchronization
is assumed. Reported interval differences include transport and client scheduling
(and clock-rate/measurement noise); they are retained rather than clipped or used
to excuse a failed deadline. A server observation brackets a query snapshot, not
the exact process-exit/row-deletion instant. The same client five-second criterion
still requires timely route403 and the exact Alice1/Bob0/total1 count receipt.
The extra native403 probe is recorded separately and does not redefine that gate.

Continue aggregate observation for at most **8 seconds** only to distinguish a
late server count transition from a delayed reply. Records received after5s are
explicitly diagnostic-only and cannot produce a qualification pass. The remote
helper is killed after25s plus1s forced-stop grace, covering setup/preconditions
and the bounded observer. Client frames are size/schema/count bounded. IDs from
the ready handshake stay only in memory for native checks and are excluded from
public frames and diagnostic files; no raw stderr, source rows, query/widget
payloads, credentials or private backup contents are collected. Protocol debug
logging is disabled only for this task process. No global setting is changed.

## Frozen identity and verification

[Manifest](candidate-manifest.json) SHA256 `a49405647eddd472c04b6b55d53c3a9f957b02b6d6617cd156616176be580a65`.
[Prepared source](prepared-diagnostic-source.tar.gz) SHA256 `754649bd932bf0b5195cb36577399d110f7074fce6e6026bf84d4d547bea4f6a`.
The archive contains only source/tests and manifest, with no owner receipt, start
claim, execution data, profile or credential. Existing shared payload and all four
controller files are byte-identical to the qualified Linux subject. Only the
explicit server_observer.py and timing_protocol.py helpers are added remotely;
the local diagnostic client/runner are separate from the unchanged qualification
BrowserProbe. Loaded controller hashes and MainPID are verified before/after.

The runner permits only this diagnostic and records **qualified_phase=false and
full_client_qualified=false in every case**. Exit0 means measurement completed with
verified cleanup, even if the original five-second diagnostic observation fails;
it must never be counted as a full client pass. Incomplete/malformed observations,
failed transaction/preconditions, wrong source/version, budget or cleanup failure
fail closed. No second mutation is dispatched; foreign cases/operations, extra request fields
and unbounded frames are rejected. No repeated run or automatic qualification follows.

## Exact resource approval needed

Five starts are consumed and current conservative usage is **5,934/6,600 seconds**.
Request exactly **one new diagnostic start**, with a **500-second provider hard
stop**, test stop at380s and120s extra conservative stop/readback reservation:
`5934 + 500 + 120 = 6554 ≤ 6600`, leaving46s unreserved. This makes at most six
plan starts. The old one-start approvals cannot satisfy the new bound-manifest
receipt; no reservation or new provider start has been made.

**No time or cost ceiling increase:** USD2 incremental, USD11 GCP, USD25 combined
and USD5 cleanup reserve stay unchanged. Retained full6600s quote arithmetic is
USD1.9162, not an invoice/current-price guarantee. Use the same stopped VM, original
disk/image/private TLS identities. No Windows billing upgrade, IAM/firewall change
or new cloud resource cohort. Current [readback](stopped-vm-readback.json) verifies
TERMINATED and original1800s STOP scheduling; previous5934s cleanup is a start gate.

Always close observer/browser and remove task profiles, CA/config/HOME, relay/
control socket, helper/override/operation directory and owned resources. Verify
unpublication, zero live sessions/owned residue, VM TERMINATED and original1800s
scheduling restored. Preserve retention/charges and unrelated resources. Existing
server-side final backup routines may run; no private backup is read or downloaded.

## Decision boundary

This new diagnostic slice answers component timing **in a fresh measured window**;
it cannot recover the historical cleanup instant or erase the retained failure.
The added bounded observation load and shifted warm-control timing mean its result
alone does not qualify the original full journey. Review its component evidence,
fix only a confirmed cause, then prepare any qualification rerun under fresh,
explicit authority and appropriate remaining limits.

Native Firefox remains partially qualified, native Chrome untested, Safari's strict
certificate/editor gate open with automation Disabled, macOS Intel browser cells
untested and Windows owner-held. Full DASH006 owner acceptance remains blocked.
No client waiver, provider/production support claim or JPR030 editor acceptance is
supplied by preparation or by approval of this diagnostic resource lease.
