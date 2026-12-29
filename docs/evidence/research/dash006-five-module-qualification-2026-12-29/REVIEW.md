# Exact five-module GCP qualification and fresh lease review

Current source binding — the owner-selected CI-only larger-runner change passes
the macOS26 ARM64 gate. The [same-grant current binding](
../dash006-xlarge-source-binding-2026-12-29/REVIEW.md) is4e099c1. All five runtime
modules and all47 original frozen files are identical. The old active receipt is
retained as superseded, so there is still only one unconsumed GCP start. No start
or cap increase is added by the rebind.

Current CI disposition — December29: **49 checks pass; the required macOS26 host
check cancelled after hosted-runner acquisition failed, with zero steps**.
[Direct scheduler evidence](current-ci-blocker.json) explicitly records the ARM64
capacity notice. The GCP lease is approved but unconsumed; no start or claim exists.
[Prepared runner alternatives](../dash006-macos26-workaround-2026-12-29/REVIEW.md)
keep OS26/ARM64/tests intact; the paid route needs a plan decision and is not applied.
Both current PostgreSQL versions execute the native binding and10 HTTP controls:
[11/11 pass each, no skips; tested merge tree equals candidate](postgresql-executed-case-proof.json).

Status: **owner approved one manifest-bound start and both cap increases; exact-head CI still required; no provider start or reservation**. Prepared 2026-12-29T17:05:06.186774+00:00.
Owner: Joshua Myers. Implementation/local verification: Codex. PR #160 remains
draft/open/unmerged at `da750f071eb93e7b65551e61b72f8208bbe652c8`.

## Exact candidate and full journey

The [controller correction](https://github.com/qtrpartners/jarvis/blob/da750f071eb93e7b65551e61b72f8208bbe652c8/docs/dashboard-retired-route-denial-2026-12-29.md)
returns explicit503 before the first Hub redirect for recognized dashboard routes
that reach the missing-backend fallback. The [fresh original302 observation](
../dash006-redirect-destination-2026-12-29/REVIEW.md) and its partial timeout remain
retained. The current follow-ups correct CI dependency handling and strengthen the
foreign-Host test to explicit403/503/no-redirect; runtime bytes are unchanged since
ef42844. No old failure is waived or silently converted to success.

The complete functional journey is **native macOS15.1 arm64 Firefox146.0.1 first,
then actual signed Chrome159.0.8154.113** after Firefox fully passes and cleanup
succeeds. It covers normal TLS/login/publication, independent viewers and widgets,
third/copied-route denial, reconnect, update/rollback reopening, native200-before/
403-after, independent old-route403/503 within5s, group/source revocation through
the persistent observer, surviving peer and unpublish/idempotence/cleanup.
Original120s cold,30s query and5s denial bounds, native locks/quotas and normal
TLS/CSP remain. No302 acceptance, trust bypass or Firefox networking override.
This is functional client qualification; retained physical recovery/load records
need applicability review rather than a new physical recovery claim.

**Five runtime files** are copied from that exact Git commit: dashboard Hub/store
and workspace Hub/models/store. The installer moves all five into task-owned
overlay paths; loader rejects missing/corrupt/foreign-path/symlinked modules and
verifies every actual imported path/hash. The preflight rejects any omitted fifth
source/payload/binding before provider use. Initial and before/after each completed
browser proofs must include all five hashes and the same live MainPID. The frozen
application/image/profile lock remain d50690b/core04c72cf1/a7a7c953.

Historical full Linux dc6188a results are hash-bound and retained as historical
prerequisites, **not current-candidate qualification**. All unrelated remote payload
bytes remain equal, with only the explicitly reviewed current controller/loader
changes and existing persistent-observer additions. BrowserProbe's only changes
from its retained qualified original remain observer dispatch and its CLI option;
an AST comparison enforces this. Review the [preparation diff](qualification-preparation.diff)
and [source manifest](candidate-manifest.json).

## Full client window and local verification

Each browser receives a fixed **400-second child budget** and420-second coordinator
wait. Before starting case preparation,720 test seconds must remain. After profile/
relay preparation, at least540s must remain:400 client +20 exit/report +120 post-case
reserve. The coordinator records that reservation before dispatch and never clips
the child budget. The browser report must confirm400s and no budget expiry. Chrome
is skipped if it cannot reserve the complete case/window; that leaves the phase
incomplete. Any first required failure stops the phase and still cleans up.

[Local verification](local-validation.json): **245 tests and2 subtests pass**,
including all-five real imports with broker Registry/exception-class identity,
corrupt/missing/symlinked fifth-module rejection, actual installer staging, fixed
CLI/command budgets, setup consuming the window, Chrome deferral, first-failure
cleanup, missing/old/wrong owner authority, and both original persistent mutations
with exact five-second receipt gates. Harness support/helper/test Ruff passes;
inherited long lines are excluded. Runtime229 local cases pass,70 native/provider
fixtures skip; repository Ruff and mypy146 source files pass. These local controls
are not GCP browser acceptance.

[Native read-only checks](native-read-only-preflight.json) verify Firefox version/
executable hash and actual Chrome package hash, deep strict signature, Google
identity and Gatekeeper. They launch no browser and change no global settings.
The [verification rubric](VERIFICATION.md) follows the production template.

## CI gate

[CI snapshot](ci-status.json) at this preparation: `{"IN_PROGRESS": 19, "QUEUED": 11, "SUCCESS": 17}`.
This is **not CI clearance** unless all50 exact-head checks are successful.
The execution preflight must independently recheck all50 and exact PR head before
claiming a start or changing scheduling. Draft/unmerged state is retained.
[Retained CI failures and corrections](ci-followup-controls.json) distinguish the
fixed optional-dependency/foreign-Host assertions from earlier notebook readiness
and Chromium slider timeouts. No timeout or assertion is relaxed to gain clearance.

## Fresh lease requiring explicit owner approval

Current use is **7167/7400 conservative seconds**, leaving233, USD2.10 total
incremental cap. All **nine** approved plan starts are consumed. This review
requests exactly **one additional start**, with both cap increases below.

| Item | Proposed bound |
|---|---|
| VM | Existing dash005-20261228, qtr-jarvis-stage, us-central1-a, ID6192284370663884062 |
| Provider hard stop |1600s, STOP, automatic restart disabled |
| Test stop |1480s from original start clock |
| Additional stop/readback reservation |120s |
| Worst reserved aggregate |7167+1600+120 = **8887s** |
| Aggregate ceiling |**7400 → 9000s**,113s headroom above reservation |
| Total incremental client-plan cap |**USD2.10 → USD2.35**, USD0.25 increase |
| Client order |Native Firefox, then actual Chrome with full window and prior pass |
| Starts/retries |One new start, at most ten total; stop on first required failure; no automatic retry |

The [cost calculation](resource-lease-review.json) uses the retained model
`((seconds/3600)*(0.53609136+0.005)+0.40+0.35)*1.10`:
**USD2.294319 at8887s**, **USD2.313002 rounded upward at9000s**, below USD2.35.
The current indexed [Google e2-standard-16/Iowa pricing](
https://cloud.google.com/poc/compute/vm-instance-pricing) lists USD0.53609136/hour;
[Google VPC pricing](https://cloud.google.com/vpc/pricing) lists USD0.005/hour for
standard in-use IPv4. Checked December29. This is conservative planning, not an
invoice or tax/discount guarantee; stop if the approved bound cannot be honored.
The original USD11 GCP, USD25 combined and USD5 cleanup allocations remain binding.
The retained pilot-withdrawal planning upper plus USD2.35 is approximatelyUSD10.3335,
within the GCP allocation. No new VM/disk/cohort, billing upgrade, IAM/firewall or
Windows action is included.

The [explicit owner approval](owner-client-plan-context.json) is now recorded in a new
[exact manifest-bound receipt](owner-client-plan.json), required before creating a run or
consulting execution preflight CI/cloud. Old receipts, old caps, extra grants,
wrong manifest, mismatched prior cleanup and existing claims reject. The latest
332s failed diagnostic is pinned by execution hash with aggregate7167; its incomplete
status is required rather than misrepresented as a pass. VM last-start/last-stop
must match the prepared stopped readback, preventing an intervening start from
silently reusing stale accounting. The receipt exists; no reservation or run exists now.

## Cleanup, remaining cells and decision boundary

[Readback](stopped-vm-readback.json) confirms the same VM TERMINATED with original
1800s STOP scheduling. Execution must close all helpers/browsers, remove task-only
profiles/CA/config/HOME, relay/socket, override/operation directory and owned client
resources, unpublish and verify zero native sessions/owned residue, stop the VM,
independently verify TERMINATED and restore original1800s STOP. Preserve unrelated
resources and retention. Existing server-side snapshot routines may run; private
backup download/read/parse, raw private logs/configuration and credentials are
excluded from review artifacts.

The [remaining matrix](qualification-matrix.md) keeps Safari's strict certificate/
editor gate, macOS Intel, Linux arm64 and owner-held Windows cells explicit. Safari
automation remains Disabled. This lease does not complete those cells or waive
required evidence. Merge review follows adequate exact-candidate results; explicit
full owner acceptance follows required technical/client closure or a separately
named narrower decision. No merge, rollout or full acceptance is granted here.

Manifest SHA256 **`c57eaf395aad8f8af8952cbf70ce41271badca675465239eda6dfd14dd6ec51b`**;47 frozen source/rubric files.
[Prepared source archive](prepared-qualification-source.tar.gz) SHA256
**`016d27bc2d0cc13c02ca6d5a47f025425fc82a085446360523bd3ee14643a580`**. Archive contains source/tests/manifest/rubric only; no receipt,
claim, execution/profile/config, raw log, credentials or backup.
