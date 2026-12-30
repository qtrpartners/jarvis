# PR160 source integration review after kernel qualification repair

Kernel source integration complete — December 30: owner-approved PR #170 is
merged at `276781785aaa8df62dfae161139090446a03bd3c`, preserving the exact
reviewed tree. All 50 required merged-main checks and all 12 first-attempt push
workflows pass; GitHub's extra dependency-graph update also passes.
[Main CI clearance](evidence/research/kernel-shell-stream-ci-2026-12-30/merged-main-ci.json)
and [owner merge receipt](evidence/research/kernel-shell-stream-ci-2026-12-30/owner-source-merge-receipt.json).
Both native kernel journeys pass with complete cleanup; notebook reconnection
counters are zero. All three synthetic Linux dashboard browser slices pass with
zero owned-resource residue. [Native evidence](evidence/research/kernel-shell-stream-ci-2026-12-30/merged-main-native-results.json)
and [browser evidence](evidence/research/kernel-shell-stream-ci-2026-12-30/merged-main-browser-results.json).
The source/CI integration gate is complete. These CI results do not grant private-
GCP, full client, performance or production acceptance. The historical restore409
remains unexplained. Production PyArrow remediation, fresh image/client
qualification and full DASH-006 owner acceptance remain open. No GCP start,
publication or deployment occurred. Earlier pending/failed states below retain
their historical scope.

Kernel follow-up owner-approved merge — December 30: the owner approved
PR #170 at `453de160aeec6c0e0a1d02eb81a3f3fdb40937d6` in the frozen
32c15be source-only review. It merged normally as
`276781785aaa8df62dfae161139090446a03bd3c`, preserving the exact reviewed
tree `f0f0eed96de1ad196919541311dda03731240ff9` and expected parents.
[Owner merge receipt](evidence/research/kernel-shell-stream-ci-2026-12-30/owner-source-merge-receipt.json).
All 50 PR checks and all 12 first-attempt PR workflows passed; merged-main CI
is running and must pass before privileged use. The ipykernel 7.4.0 correction
is source-integrated. The historical collaboration restore409 is still unexplained.
Private-GCP/client qualification, production remediation and full acceptance
remain open. No publication, deployment or resource start occurred. Earlier
pending-approval/source-candidate states below are historical.

Kernel follow-up source review ready — December 30: PR #160 is merged at
`d77b270b7829d8277f42172bfb3e7ba072a75ceb`; its merged-main notebook CI
failed. [PR #170](https://github.com/qtrpartners/jarvis/pull/170) at
`453de160aeec6c0e0a1d02eb81a3f3fdb40937d6` applies the upstream ipykernel
7.4.0 shell-stream correction. All 50 exact-head checks and all 12 first-attempt
PR workflows pass; the tested merge tree matches. Both native kernel journeys
and the three synthetic Linux dashboard browser slices pass with complete
cleanup. [Exact source-only review](kernel-shell-stream-source-merge-review-2026-12-30.md)
records the dependency change, local 1,500-connection no-fallback pass and remaining
boundaries. Named owner approval for this new exact source candidate is pending.
Main remains on the failed d77b270 set until an approved merge and passing main CI.
The historical collaboration restore409 remains unexplained. Private-GCP/client,
production remediation and full acceptance remain separate and open; no resource
start, publication or deployment occurred. Earlier states below are historical.

PR160 merged-main CI block — December30: the owner-approved source merge
`d77b270b7829d8277f42172bfb3e7ba072a75ceb` preserves the reviewed tree, but
its required native notebook check fails after both initial and replacement
connections lack shell readiness. Fresh Hub/direct diagnostic connections work;
no OOM/PID-limit event is recorded and owned-resource cleanup is complete.
[Actual main CI block](evidence/research/dash006-kernel-transport-fix-2026-12-30/MERGED-MAIN-CI-BLOCK.json)
and [owner source merge receipt](evidence/research/dash006-kernel-transport-fix-2026-12-30/OWNER-SOURCE-MERGE-RECEIPT.json).
The one-replacement correction is insufficient to close the failure. Main CI is
not cleared. No automatic retry, privileged workflow, GCP/client start, production
deployment or full acceptance is authorized or claimed. Further shell-channel
diagnosis is active; an isolated follow-up checkout is based on this merge.
Earlier all-pass claims concern the PR61e4f5f set, not the failed main set.

PR160 owner-approved source integration — December30: the owner approved the
exact61e4f5f source-only decision in the frozen4713019 review. PR160 merged
normally at`d77b270b7829d8277f42172bfb3e7ba072a75ceb`, preserving the approved
tree`0dfa23a3cac57db4356a8e621acec3f76e977305` and reviewed parents.
[Owner merge receipt](evidence/research/dash006-kernel-transport-fix-2026-12-30/OWNER-SOURCE-MERGE-RECEIPT.json).
All50 PR checks/all12 first-attempt PR workflows passed; merged-main CI is now
running and must clear before later privileged use. The kernel fixture fix is
reproduced/validated; the separate earlier collaboration restore409 remains
unexplained and did not recur in the instrumented PR attempt. No GCP/client start,
private proposal, production deployment, budget increase or full owner acceptance
is authorized or claimed. Remaining execution/client/release gates stay separate.
Earlier source-approval/CI-pending states below are historical.

The current [PR #160](https://github.com/qtrpartners/jarvis/pull/160) candidate is
`61e4f5f46587884e3a45dba49d29f71e0f660ded`, tree
`0dfa23a3cac57db4356a8e621acec3f76e977305`, against main
`947456adb45b2123df5d8245493b30de8dfa96c1`. This review concerns source-only
integration. Named owner approval remains pending; no merge or privileged run is
included. All50 exact-head checks and all12 first-attempt PR workflows pass.

## Resulting behavior and scope

The five runtime modules are byte-identical to the earlier reviewed46add40
candidate. They recheck native release/session authority when reopening,
coordinate cleanup/spawner generations, and return403/503 for retired dashboard
routes before Hub fallback while preserving ordinary routing and403/429 behavior.
There is no dependency-file difference against current main's patched
PyArrow26.0.1 baseline. Production's separate maintenance image retains its
Airflow3.3.2 scope; this code decision grants no migration or rollout.

The complete paginated inventory matches the actual current-main Git diff:
147 paths covering the five runtime modules, three workflows, regression and
fixture changes, plans and retained evidence. The temporary paid-runner
activation variable is absent; normal CI applies. The labelled GCP core export
remains opt-in, bounded at4GiB/one day; no new qualification resource is started.
[File inventory](evidence/research/dash006-kernel-transport-fix-2026-12-30/CURRENT-FILE-INVENTORY.json).

## Confirmed kernel fixture defect and repair

The prior c25574c CI failed when one authenticated kernel WebSocket received
IOPub status but no matching shell reply for45seconds. Fresh connections to the
same kernel worked, and resource/correct-cleanup diagnostics remained healthy.
A standalone Linux ARM64 reproduction, without Hub/proxy, produced the identical
failure in one of299 attempts. A new metadata connection replied in0.042seconds.
The fixture had no recovery for its stalled connection. The deeper upstream
Jupyter/ZMQ trigger is not attributed to a particular upstream bug.

After five seconds of incomplete readiness, replace that metadata-only connection
once, using the same kernel/authorization and only the remaining original
45second budget. Require a matching shell reply and actual IOPub traffic on the
replacement. Send user code once, retain matching completion checks, and never
reconnect or replay after execution is sent. Persistent failure still fails and
captures diagnostics; transport counters make recovery visible.

The old helper fails the deterministic regression control. All22 kernel controls
pass after the fix, including persistent/incomplete/unrelated replies, late
readiness rejection and no execution replay. The same Linux reproduction passes
all300 attempts; three naturally stalled connections recover in5.76/5.718/5.167
seconds before execution. The macOS loopback control has90 passes without
reproducing the failure. Task servers/kernels/containers are stopped/removed;
local runtime configuration is removed. These are scoped component controls,
not patched-image, private-GCP, Safari or production acceptance.

At8ce5cf2, the actual native notebook CI job passes the full quota, revocation,
retained-kernel restart and recovery journey with complete cleanup. Its transport
counters are zero, so that particular attempt did not exercise a replacement.
[Natural failure](evidence/research/dash006-kernel-transport-fix-2026-12-30/LINUX-BEFORE.json),
[natural recovery](evidence/research/dash006-kernel-transport-fix-2026-12-30/LINUX-AFTER.json),
[actual native result](evidence/research/dash006-kernel-transport-fix-2026-12-30/CI-NOTEBOOK-PASS-8ce5cf2.json).

## Separate collaboration restore history

The same8ce5cf2 CI has an unexpected collaboration restore409 before it invokes
the kernel helper. Cleanup is complete; its exact cause is not established.
The current candidate adds bounded test-only capture of the original exception's
whitelisted stage/category/SQLSTATE and failure-only scoped document epoch/state
and session-status counts. Original decorated handlers, exceptions, authorization
and restore behavior remain intact. No source/backup contents, arbitrary error
text or credential values are logged. Three capture controls pass, for25 focused
controls overall. A passing repeat would not establish that the earlier conflict
was fixed. [Retained restore conflict](evidence/research/dash006-kernel-transport-fix-2026-12-30/CI-COLLABORATION-BLOCK-8ce5cf2.json).

Current candidate CI disposition: all50 exact-head checks and all12 first-attempt
PR workflows pass; no rejected workflow is omitted from those counts. The actual
tested merge tree matches this reviewed tree, and main remains the reviewed base.
Both the native notebook and collaboration jobs pass, with their actual runtime
source bound to this tested merge. [Current native results](evidence/research/dash006-kernel-transport-fix-2026-12-30/CURRENT-NATIVE-RESULTS.json).
The earlier collaboration
restore409 did not recur; its cause remains unestablished and no fix is claimed.
[Exact-head readiness](evidence/research/dash006-kernel-transport-fix-2026-12-30/EXACT-HEAD-CI-READINESS.json).

Technical recommendation: present this exact candidate for named source-only
integration approval with the retained restore uncertainty explicit. Approval is
still pending; this is not release or full client acceptance.

## Proposed source-only owner decision after CI clearance

Review this exact head/tree and the explicitly retained restore409 uncertainty.
After complete CI clearance, approve code integration only, then verify the
actual merge tree and its complete merged-main CI. The
[release policy](https://github.com/qtrpartners/jarvis/blob/947456adb45b2123df5d8245493b30de8dfa96c1/docs/release-policy.md)
requires recorded explicit release-manager delegation for the exact change/run;
agent authorship or self-review is not approval.

This decision grants no GCP/client start, private proposal, image copy, migration,
deployment, budget increase or acceptance waiver. Existing starts remain
consumed. Applicable patched-image macOS/private-GCP qualification, Safari's full
Hub journey, held Windows/remaining cells and explicit full DASH-006 owner
acceptance remain open. Support policy and scoped operations/load/recovery
document decisions are already approved.

PR169's source integration and all50 main checks/all12 push workflows are complete.
Production exposure remains open pending verified remediation or withdrawal.
Its recorded containment/risk-reduction deadline is2026-12-31T01:19:15Z and
verified-remediation deadline is2027-01-02T01:19:15Z unless an earlier receipt
applies. Code integration does not close the finding or extend deadlines.
Fresh bounded staging/physical-restore leases, concrete private manifest review,
protected reviews and actual deployed version/health/cleanup verification remain
required for production remediation.
