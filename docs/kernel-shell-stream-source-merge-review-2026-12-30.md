# Kernel shell-stream source merge review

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

Candidate: [PR #170](https://github.com/qtrpartners/jarvis/pull/170), exact head
`453de160aeec6c0e0a1d02eb81a3f3fdb40937d6`, tree
`f0f0eed96de1ad196919541311dda03731240ff9`, against main
`d77b270b7829d8277f42172bfb3e7ba072a75ceb`. Owner source-only merge approval
is pending. This is a separate decision from the already completed PR #160 merge.

All 50 exact-head checks and all 12 first-attempt PR workflows pass. The actual
CI merge `2f76aee19492ccd8830dddf4917969300b9b5c7f` has the same tree
and expected base/head parents. [CI receipt](evidence/research/kernel-shell-stream-ci-2026-12-30/exact-head-ci.json)
and [complete file inventory](evidence/research/kernel-shell-stream-ci-2026-12-30/file-inventory.json).
Both native kernel journeys qualify with complete cleanup; the notebook records
zero reconnection recovery events. Their installed inventory/lock match the
reviewed 7.4.0 baseline. [Native results](evidence/research/kernel-shell-stream-ci-2026-12-30/native-results.json).
Chromium, actual Chrome and Firefox synthetic Linux dashboard slices also pass
with zero owned-resource residue. They explicitly do not declare service, provider
or performance acceptance. [Browser results](evidence/research/kernel-shell-stream-ci-2026-12-30/dashboard-browser-results.json).

## Problem and resulting behavior

The source-only PR #160 merge preserved the approved tree, but its merged-main
notebook CI stalled on both initial and replacement shell connections. That
failure remains recorded; its single-reconnection correction was insufficient.
The follow-up requires ipykernel 7.4.0's upstream shell-stream correction and
checks the actual installed wheel in every provider/profile smoke.

Linux diagnostics show a live control channel while the shell route stops
dispatching. A fresh connection releases queued replies on the old route. Healthy
counter calibration rules out inactive diagnostic instrumentation. This matches
[upstream #1554](https://github.com/ipython/ipykernel/issues/1554), corrected by
[#1529](https://github.com/ipython/ipykernel/pull/1529) in
[7.4.0](https://github.com/ipython/ipykernel/releases/tag/v7.4.0).

## Reviewed scope

The complete diff contains eleven files: four dependency/image-guard files and
seven diagnosis/evidence files. Of 477 locked entries, only ipykernel changes
version, from 7.3.0 to 7.4.0. Its direct psutil metadata edge is removed upstream;
psutil remains otherwise resolved. Airflow 3.4 and patched PyArrow 26.0.1 retain
their versions. The five dashboard runtime modules merged by PR #160 are unchanged.
No workflow authority, paid-runner setting, retry budget or execution replay is
added. [Complete diagnosis and local results](https://github.com/qtrpartners/jarvis/blob/453de160aeec6c0e0a1d02eb81a3f3fdb40937d6/docs/kernel-shell-stream-fix-2026-12-30.md).

The same Linux ARM64 component image with the original no-reconnection client
failed naturally once in 299 connections on 7.3.0. The official verified 7.4.0
wheel overlay passed 1,500 connections in 158.499 seconds with zero recovery
events. Kernels, server and task containers were cleaned. The installed-wheel
guard rejects 7.3.0 and accepts 7.4.0. All 25 focused controls, Ruff, shell syntax,
whitespace and offline lock consistency checks pass.

## Risks and boundaries

The local comparison is component evidence. A dependency change establishes a
new future image baseline; older client passes do not qualify it. Required
private-GCP and browser/OS cells, including held/required Windows, remain open.
The distinct historical collaboration restore409 remains unexplained. Its
diagnostics are retained; this change claims no correction for it.

The separate Airflow 3.3.2 production-maintenance image and its approved repair
scope are unchanged. Production PyArrow exposure and its existing remediation
deadlines remain open. Source approval grants no publication, deployment,
resource/client start, budget increase, acceptance waiver or full DASH-006
acceptance. A merge would trigger normal merged-main CI, which must pass before
later privileged use. Any source/base drift requires renewed exact-candidate
review and validation.

Recommend source-only integration of this exact candidate, subject to explicit
release-manager approval under [release policy](release-policy.md#ownership-and-approval).
The existing PR #160 approval was limited to its exact earlier commit and does
not authorize merging this new dependency change.
