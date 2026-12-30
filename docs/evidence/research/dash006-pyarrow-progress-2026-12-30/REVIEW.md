# Patched baseline and production exposure checkpoint

Completed verification — December 30 after 19:06 UTC: the owner-approved
PR #168 merge `3de573c` has all 50 checks and all 12 push workflows passing.
[Run 52819616152](https://github.com/qtrpartners/jarvis/actions/runs/52819616152)
passed in 15 seconds after actual GitHub staging approval by `joshuamyers22`.
[Validated result](maintenance-recovery-validated-result.json) confirms schema 3, the actual verifier identity, frozen
source/image and all evidence hashes, strict retained-bundle verification,
PyArrow/Arrow C++ 26.0.1 and Airflow 3.3.2. The original producer remains failed.
The single verification dispatch is consumed; no retry, image publication or
production deployment occurred. Budgets are unchanged. The next security work is
a reviewed maintenance staging/promotion consumer and exact-image staging/recovery
evidence before desired-state/production approval and deployed health readback.
Production exposure and full DASH-006 acceptance remain open.
[Completed verification and production handoff](../../../pyarrow-maintenance-verification-handoff-2026-12-30.md).
Earlier waiting/pending states below are historical.

Current checkpoint — December 30 after 19:05 UTC: all 50 checks and all 12
push workflows pass at the owner-approved merge `3de573c`. Final source/input/
protection preflight passes. [Verification run 52819616152](
https://github.com/qtrpartners/jarvis/actions/runs/52819616152) is dispatched at that
exact commit and waiting for actual named staging review. [Run receipt](maintenance-recovery-run-receipt.json).
The single 10-minute verification dispatch is consumed, with no automatic retry
or passing recovery result claimed. Budgets remain unchanged. No production
deployment or full DASH-006 acceptance is included. Earlier pending-CI and
unused-invocation statements below are historical.

Current checkpoint — December 30 after 18:48 UTC: the owner approved PR #168
and moving the existing unused verification invocation to its resulting merge.
It merged normally at `3de573c` with the exact reviewed tree. [Merge receipt](maintenance-diagnostic-owner-merge-receipt.json).
Merged-main CI is running; the single protected 10-minute verification remains
unused pending all 50 checks, all 12 push workflows and source/protection/input
gates. Actual named staging review remains separate. Budgets are unchanged.
The earlier notebook failure remains unclassified; production exposure and full
DASH-006 acceptance remain open.

Current hold — December 30: PR #167 is merged at `8e34518`; its push CI has
49 passes and one repeated notebook readiness failure. Both failed artifacts
report complete cleanup. The protected evidence-verification invocation remains
unused. [PR #168 and revised candidate review](../../../pyarrow-maintenance-diagnostic-candidate-review-2026-12-30.md)
add test-only active failure capture. The instrumented notebook attempt passes
with complete cleanup, without reproducing or resolving the earlier failure.
All 50 candidate checks and all 12 PR workflows pass. A revised verifier commit requires an owner decision;
no new invocation or budget increase is requested. Actual staging review remains
separate. Production exposure and full DASH-006 acceptance remain open.

Earlier checkpoints retain their original scope.

Current checkpoint after17:54 UTC: PR167 and one protected10-minute verification
are owner-approved. The code merged at8e34518 with the reviewed tree. [Receipt](
maintenance-recovery-owner-merge-receipt.json). Merged-main CI is running; the
single recovery invocation remains unused pending all50 checks, the complete
push-workflow set and source/protection gates. No cloud credentials or image/
build/push/signing/deployment operations are included. Original publication52795592386
remains failed/consumed; production exposure and full acceptance remain open.

Latest outcome: publication52795592386 failed at registry SLSA lookup after all
earlier image/runtime/scan/image-signature gates passed. [Final result](
maintenance-publication-failed-result.json). The image has PyArrow/Arrow C++26.0.1
and Airflow3.3.2; no passing release record exists. Its single invocation is
consumed with no retry. The correct local SLSA bundle passes strict pinned-CLI
verification and all mismatched controls reject. The confirmed cause is Cosign's
local-only `--bundle` behavior on its default signing-config path.
[PR167 exact code/recovery review](../../../pyarrow-maintenance-recovery-review-2026-12-30.md)
prepares the correction and a protected10-minute recovery of this one immutable
evidence set without cloud credentials or image/build/push/signing operations.
89 local tests and all50 exact-head CI checks pass; named merge/new-invocation
approval is pending. The actual Ubuntu verifier controls pass with none skipped.
All14 prior registry references remain unchanged; new candidate/signature storage
has aUSD0.124/month upper estimate, within the existing allowance. Production
exposure and full acceptance remain open; preceding running states are historical.

Current checkpoint after16:32 UTC: PR166 is owner-approved and merged at7e861cb,
with the exact reviewed tree. [Receipt](maintenance-context-owner-merge-receipt.json).
All50 merged-main checks and the actual source/protection gates pass. [Preflight](
maintenance-corrected-main-final-preflight.json). The single approved run52795592386
is dispatched at7e861cb with GitHub-recorded staging approval byjoshuamyers22.
Source/protection/authentication steps pass and the legacy-source build is running.
[Receipt](maintenance-publication-run-receipt.json). Its invocation is consumed;
no automatic retry or passing publication result is claimed. The [live staging
protection snapshot](maintenance-publication-protection-before.json) retains
named review, no bypass, main branch policy and the unchanged identity/variables.
[Registry baseline](maintenance-publication-registry-before.json) retains14
existing image records and unchanged scanning/retention metadata, with no image
content downloaded. No image has been published, and no production deployment or
client start occurs.

Current execution hold: the owner approved one publication and its budgets;
[authority remains unused](maintenance-publication-owner-approval.json). GitHub
rejects the manual publisher workflow before creating jobs because `runner.temp`
is referenced in job `env`. The50 ordinary job checks passed but did not include
that zero-job workflow validation failure. [PR166 correction/revised review](
../../../pyarrow-maintenance-context-repair-review-2026-12-30.md) resolves the same
path in a runner step and adds a SHA256-verified actionlint CI step. Both workflows
pass context lint, all shell blocks pass syntax checks and45 existing tests pass.
[Local evidence](maintenance-context-correction-validation.json). All50 exact-head
PR166 checks now pass, including actual CI actionlint with its verified archive.
The original notebook readiness/cleanup failure and passing diagnostic repeat
remain retained, without a root-cause repair claim. The revised exact-head
merge/builder decision is pending. No publication-job
OIDC credentials were issued; no dispatch, resource start, publication or
production change occurred.

Latest checkpoint after15:27 UTC: PR164 and PR165 are owner-approved and merged
at86f4f25 andc30b5f2. [Receipt](maintenance-owner-merge-receipt.json).
All50 exact merged-main checks now pass atc30b5f2; no publication is approved or dispatched.
The [final CI receipt](maintenance-merged-main-checks.json) and [dry gate
evaluation](maintenance-publication-preparation.json) verify the frozen source,
merged owner, current main and staging protection. The [original PyPI connection
timeout and passing targeted retry](maintenance-main-ci-infra-retry.json) remain
retained. No production credential or OIDC event is created by this dry evaluation.
The [one-run review](../../../pyarrow-maintenance-publication-run-review-2026-12-30.md)
freezes the builder/source, runtime/size bounds and proposed separate spending/
continuing retention allowance. PR160eb15fc0 now has all50 checks passing.
[Actual native artifacts](dashboard-eb15fc0-native-summary.json) confirm8 tests
passing without skips/errors in each Linux Chromium/Chrome/Firefox suite,
including the in-flight POST during a host bridge change. Current harness hashes
match; actual CI merge86007f5 is recorded separately from PR headeb15fc0. Each
functional report records clean task namespace/link/container cleanup. These
dated functional results are not capacity, macOS or private-GCP acceptance.
The temporary image-export opt-in label is removed; the exact exported archive's
identity is retained, but the archive has not been downloaded or loaded.
Prior checkpoint statements below are historical.

Current checkpoint, December30 after 15:00 UTC: the owner-approved PR163 head
db3915a merged at22c6a52; GitHub source alert245 is fixed, without dismissal.
[Receipt](pr163-owner-merge-receipt.json). Production exposure remains open.
PR164b36741c has8/8 passing checks and PR165f815cb8 has50/50. Both are ready for
the separate exact-head integration decision in the [maintenance merge review](
../../../pyarrow-maintenance-merge-review-2026-12-30.md). The owner selected
preparation only; neither maintenance merge nor publication is approved.

PR160eb15fc0 has47 checks passing and three native dashboard checks running at
the [current observation](pr160-checks-current.json). Following the preserved
2763f52 failure, the browser trace established a client `ERR_NETWORK_CHANGED`
before the reopened form POST reached the Hub. A Linux test-only browser network
namespace now isolates the fixture from root Docker interface changes. It keeps
the original authentication, denial and application checks.82 local tests pass,
one native-only test is skipped on macOS; actual Linux CI is still pending.
The earlier kernel-survival fixture correction is also retained. Neither fix
claims a fresh macOS/GCP/Safari qualification pass. Earlier checkpoints below
retain their original source and observation time.

PR160 originally passed50 checks at46add40. The PyArrow patch c05cc40 raises the
minimum/lock to26.0.1 and changes no other resolved package. Its ten provider/
profile builds and Arrow/C++26.0.1 Brotli/pandas/Polars checks pass. Central
provider security/image jobs subsequently pass. Native notebook isolation is
49/50 overall: attempt1 failed checkpoint409; attempt2 passed source recovery,
then failed a new-kernel readiness probe after controller restart. The first409
remains unclassified, not attributed to Arrow. Both artifacts report clean owned
resource cleanup. No further blind rerun is requested.

PR160 now has a test-only follow-up22ded14: retain the original live kernel and
prove its in-memory marker survives restart under the same60-second TTL and
resource limits. A fixture-only actual-Hub wrapper emits bounded checkpoint error
codes without arbitrary exception text.19 relevant local tests pass. Fresh
exact-head CI is pending. Product checkpoint/HTTP behavior is unchanged.

The [image matrix](patched-image-matrix.json) records the actual tested merge
bf827d5 separately from headc05cc40. Main added five planning documents; all
Dockerfile build inputs and patched lock match. It is not a whole-tree-equality
claim, new Safari pass or deployed-image claim.

## Focused security repair

[PR163](https://github.com/qtrpartners/jarvis/pull/163), head
db3915ace1c13865787c54bbeff3419f71099425, is the same six-file dependency/image
check change on main, excluding DASH-006 runtime handler changes. It has its own
CI/image/security checks; those results do not automatically qualify PR160.
[Source and remediation record](https://github.com/qtrpartners/jarvis/blob/db3915ace1c13865787c54bbeff3419f71099425/docs/pyarrow-security-remediation-2026-12-30.md).

The critical finding remains open. The production research-job references
digest2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3.
Its retained release manifest binds that digest to SBOM SHA256
f72258666f42c5b5a6586fd87547bc835e3f8e80e10484edb14c6ef7947d4ba5, containing
PyArrow25.0.1. This is a manifest/hash cross-check, not a fresh signature-chain
verification. [Selected evidence](production-sbom-selection.json). Three recent
job executions were completed; production control/feed VMs are running, but their
active container images are not yet verified. Cloud Scheduler API is disabled
and was not enabled. [Read-only inventory](production-exposure-summary.json).

The deployed releasedfdfd15 uses Airflow3.3; main uses3.4. Do not promote a
current-main image as a dependency-only production repair. A minimal production-
source backport is being prepared preserving Airflow3.3 and all unrelated locked
packages. Actual build/scan/publication, staging, deployed digest/configuration
readback and health checks still require the reviewed emergency release path.
No production mutation, job execution, merge or critical-alert dismissal occurs.

Known alert time2026-12-30T01:19:15Z gives policy deadlines2026-12-31T01:19:15Z
for containment/risk reduction and2027-01-02T01:19:15Z for verified remediation,
unless earlier receipt applies. Critical deadlines cannot be extended by waiver.
The named release manager isjoshuamyers22. Source patch/build success alone does
not meet the deployed-remediation definition.

## Remaining owner and qualification gates

Safari's local component pass does not cover full native Hub publication/update/
rollback, native denial/revocation, recovery or private certificate/routing. It
uses the legacy image, not this patched baseline. Native macOS Intel/Linux ARM64
and other declared support cells remain open; Windows stays held and required.
Owner support/version policy and operations/load/recovery document review are
requested separately from merge, release, security disposition and full acceptance.
No full-owner-acceptance request is made while these gates remain open.

GCP remains9399/10800 seconds, USD2.65 cap, all starts consumed. The qualification
VM remains TERMINATED; host Safari automation remains owner-confirmed Disabled.
No new cloud/local VM start or browser qualification occurred in this patch work.

## Recorded owner document decisions

Joshua Myers explicitly approved the proposed support policy and scoped
operations/load/recovery documentation boundaries for the a5118f2 packet.
[Receipt](owner-document-decisions.json). Missing native cells and held Windows
remain required; there is no OS/browser install, resource start, merge, release,
security waiver or full-acceptance grant.

The minimal production-source backport is now
[draft PR164](https://github.com/qtrpartners/jarvis/pull/164), targeting a
maintenance review branch at the deployed sourcedfdfd15. Only PyArrow changes
resolved version; Airflow3.3.2 remains.98 local jobs/operator tests and normal
Arrow/C++26.0.1 compatibility pass. Its exact CI/image/scan and protected
maintenance publication/rollout route remain pending; the branch is not deployed.
