# Alice old-route redirect and session-state diagnostic

Historical preparation: the single approved diagnostic completed with verified
cleanup. It observes early403 before native row retirement and does not reproduce
302. See the [completed result](../dash006-redirect-result-2026-12-29/REVIEW.md).
The original reviewed source and scope below are retained.

Status: **scope approved; locally verified and frozen; not yet executed**.
Prepared 2026-12-29T15:35:55.565311+00:00. Implementation/local verification: Codex. Resource and eventual
research/security/data/operations owner: Joshua Myers. The owner approved one
500-second diagnostic within the existing7400s/USD2.10 caps during preparation;
the final source below is frozen afterward within that unchanged scope. No further
approval, cap increase or qualification rerun is requested by this packet.

## Observed boundary and local diagnosis

The [retained failed full attempt](../dash006-persistent-qualification-result-2026-12-29/REVIEW.md)
records native403 for both old sessions after update. Bob's old route returns403;
Alice gets twelve302 replies and one timeout, failing at5.001246s. It did not retain
Location, captured route kind or cookie state. Those historical values cannot be
recovered by local inference or private-backup access.

Two local controls now narrow the next observation:

* The actual installed JupyterHub6.3.0 PrefixRedirectHandler GET, through a local
  Tornado HTTP fixture, returns302 from a user health path to the canonical Hub's
  corresponding `/hub/user/...` path. The handler documents removed/non-running
  user routes and moves requests onto the Hub origin/path for further handling.
  Unrelated auth/DB preparation is stubbed, so this is a redirect-component result,
  not full Hub, native grant or GCP acceptance. The frozen app lock also pins6.3.0.
* The unchanged health target uses string appending. A viewer URL carrying a query
  or fragment can therefore produce a different path from the canonical health
  endpoint. This is reproduced with synthetic inputs. The missing historical URL
  prevents attributing Alice's302 to that edge case; the diagnostic preserves the
  original gate target and adds a separate canonical pre-update probe only.

See [component analysis](local-route-analysis.json), [version/lock proof](local-version-proof.json)
and [verification loop](VERIFICATION.md). **144 package tests and two subtests pass**;
all support/observer/coordinator/BrowserProbe/test Ruff checks pass. No production
source fix is chosen from these local possibilities.

## Fresh bounded measurement

Use only native macOS15.1 arm64 Firefox146.0.1 with the retained task cache/NSS CA,
normal TLS/CSP and default network preference. The unmodified shared qualification
function runs the same initial login/publication, two independent viewers, real
widgets, third/copied-route denial and reconnect prefix. Twelve setup/authority
functions match the latest failed full-journey source by AST comparison; every
unrelated remote payload and all four production controller modules are byte-identical
to completed Linux. A task-only wrapper stops after the first update, before any
updated-viewer reopening, rollback, group/source revoke or Chrome start.

Capture each old page URL in memory at the existing current-session lookup point.
Keep only route/origin categories, query/fragment flags and equality comparisons
with the actor's approved origin/current page. Probe the unchanged original health
target and, only if different, a query/fragment-free canonical health target before
update. Record status/redirect categories without following redirects. Original
native200 and exact old native IDs remain independently verified before update.

A new root-only read-only helper, over the existing owned/authenticated SSH master,
validates the exact instance/source/image and prepared operation/case through the
unchanged provider summary. It reads native rows only to return aggregate counts,
old-session-presence and new-generation-presence booleans for this fixture's two
accounts, plus published/unpublished flags. IDs travel through pipe memory only;
no arbitrary actor, SQL, command, file path or credential is accepted/exported.
Before update, both expected old sessions must be present with exact2/1/1 counts.

Immediately after the original update receipt, both actors retain the **same
original five-second native403 plus exact old-route403/503 check**, max_redirects=0
and original request/poll budgets. A response wrapper adds only bounded status,
destination scheme/origin/path categories, canonical Hub-prefix match and client
timestamps. Passive document navigation is recorded categorically to distinguish
the old requested route from current page movement. Cookie queries are limited
to the owned synthetic context and approved Hub/viewer URLs; only presence/expiry
flags are retained. Values, names, domains and paths are not serialized. Cookie
presence never establishes server-side cookie validity.

If a pre-update route is already unhealthy, stop before update and record that
precondition boundary. Otherwise, the original five-second verdict is retained
even when it fails. Cookie and native-row snapshots after that gate are explicitly
diagnostic-only, capped at12s from the update receipt; they cannot supply late pass
evidence or an exact cleanup instant. One read-only helper has4s remote timeout
plus1s kill grace and5.5s local wait; local TERM2s/KILL1s bounds close it. Responses
are streamed with a4096-byte bound and scope/nonce validation. Native session
lookup still permits only its original fixed read-only action.

Location fields are bounded8192 bytes; actor response metadata128 records and
passive navigation32 records. No full URL/query, body/data rows, raw session ID,
cookie value, raw exception/stderr, private configuration/log or backup is included.
Error symbols are explicitly allowlisted. All callbacks and wrappers are removed
on exit, and diagnostic completion records full_client_qualified=false in all cases.
Exit0 means sufficient observations and cleanup, never client qualification.

## Resource authority and identity

Exactly one additional diagnostic start is approved, making at most eight plan
starts. Current conservative usage is6529/7400s with USD2.10 total client-plan cap.
Use the same stopped VM `dash005-20261228`, ID6192284370663884062, in qtr-jarvis-stage /
us-central1-a. Provider hard stop500s, test stop380s and extra conservative stop/
readback reserve120s give **6529+500+120=7149s**, leaving251s below7400. No time/cost
increase, billing upgrade, Windows VM, new disk/cohort, firewall or IAM change.
The retained full-ceiling model remains USD2.048468, below
USD2.10; it is planning rather than invoice reconciliation. The USD11 GCP, USD25
combined and USD5 cleanup allocations remain binding.

[Manifest](candidate-manifest.json) SHA256 `5d3b45ecd69685c187974dda2fe3b0278c115044c8b219a37986988d957dd1b4`.
[Prepared source archive](prepared-redirect-source.tar.gz) SHA256 `42a4163b54359fb2ee86336bf53479e83ee08702178ae613fe47a46f2d750206`.
The archive holds source/tests/rubric and the comparison source, without owner
receipt, start claim, execution, profile/configuration or credentials. Approval is
recorded as scope authority received before final freeze and is bound to this
manifest before execution; no claim is made that the owner reviewed this digest
before granting that scope. The coordinator requires the new exact diagnostic
receipt before constructing a run or consulting CI/cloud. Old full-qualification
or timing-diagnostic receipts cannot authorize it.

PR160 remains draft/unmerged at dc6188a with [all50 checks passing](current-pr-status.json).
The [native read-only preflight](native-read-only-preflight.json) verifies Firefox's
exact version/binary/architecture and existing cache; [VM readback](stopped-vm-readback.json)
verifies TERMINATED and original1800s STOP scheduling. The coordinator rechecks
source, hashes, latest failed-run hash/6529s ledger, completed Linux ledger, CI and
native prerequisites, and requires the prepared last-start/last-stop timestamps
still match to reject stale resource accounting. One exclusive start claim is
consumed; no automatic retry or full qualification follows.

Always close the browser/helpers and remove task profiles/CA/config/HOME, relay/
control socket, helper/override/operation directory and owned resources. Operator
cleanup unpublishes separately and verifies zero native sessions/owned residue.
Existing server-side final snapshot routines may run; no private backup is read,
downloaded or parsed. Stop the VM, independently verify TERMINATED, then restore
and verify original1800s STOP scheduling. Source/PID/version mismatch, disclosure,
unknown authority, time/cost or cleanup uncertainty stops the attempt.

The actual fresh redirect destination remains unknown until this approved run.
Retain both possible non-reproduction and failures; do not infer a historical
cause from a clean run. No original gate is waived, production fix selected,
merge performed or owner acceptance supplied. Safari automation stays Disabled,
Windows owner-held and required missing client cells stay open.
