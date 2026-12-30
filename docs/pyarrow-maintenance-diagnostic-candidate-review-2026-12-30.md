# Test-only diagnostic candidate and unused verification review

Completed verification — December 30 after 19:06 UTC: the owner-approved
PR #168 merge `3de573c` has all 50 checks and all 12 push workflows passing.
[Run 52819616152](https://github.com/qtrpartners/jarvis/actions/runs/52819616152)
passed in 15 seconds after actual GitHub staging approval by `joshuamyers22`.
[Validated result](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-validated-result.json) confirms schema 3, the actual verifier identity, frozen
source/image and all evidence hashes, strict retained-bundle verification,
PyArrow/Arrow C++ 26.0.1 and Airflow 3.3.2. The original producer remains failed.
The single verification dispatch is consumed; no retry, image publication or
production deployment occurred. Budgets are unchanged. The next security work is
a reviewed maintenance staging/promotion consumer and exact-image staging/recovery
evidence before desired-state/production approval and deployed health readback.
Production exposure and full DASH-006 acceptance remain open.
[Completed verification and production handoff](pyarrow-maintenance-verification-handoff-2026-12-30.md).
Earlier waiting/pending states below are historical.

Current checkpoint — December 30 after 19:05 UTC: all 50 checks and all 12
push workflows pass at the owner-approved merge `3de573c`. Final source/input/
protection preflight passes. [Verification run 52819616152](
https://github.com/qtrpartners/jarvis/actions/runs/52819616152) is dispatched at that
exact commit and waiting for actual named staging review. [Run receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-run-receipt.json).
The single 10-minute verification dispatch is consumed, with no automatic retry
or passing recovery result claimed. Budgets remain unchanged. No production
deployment or full DASH-006 acceptance is included. Earlier pending-CI and
unused-invocation statements below are historical.

Current checkpoint — December 30 after 18:48 UTC: the owner approved PR #168
and moving the existing unused verification invocation to its resulting merge.
It merged normally at `3de573c` with the exact reviewed tree. [Merge receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-diagnostic-owner-merge-receipt.json).
Merged-main CI is running; the single protected 10-minute verification remains
unused pending all 50 checks, all 12 push workflows and source/protection/input
gates. Actual named staging review remains separate. Budgets are unchanged.
The earlier notebook failure remains unclassified; production exposure and full
DASH-006 acceptance remain open.

PR #167's approved merge is complete at `8e34518dfb93214b8da446a6d3f9bb9853af945f`.
Its merged-main CI has 49 passes and one notebook failure after two inspected
attempts. Both failed artifacts report complete cleanup. The owner-approved one
protected evidence-verification invocation remains unused. No further automatic
main repeat or CI exemption is proposed.

## Exact test-only candidate

[PR #168](https://github.com/qtrpartners/jarvis/pull/168), head
`6880730ab585e0b225e85757acd83bee47cf6e44`, tree
`b8659f025d0d04eea873144368a16e9d4ad1a24d`, is based on that exact main commit.
Its four files add a failure observer, focused tests, a callback in the native
notebook test and a diagnostic scope document. Application modules, dependency
lock, images, workflows and release/recovery/promotion verification code do not
change.

If readiness fails, the observer runs before the failed kernel is deleted. It
matches one owned synthetic backend, reads numeric resource/process counters and
compares fresh authenticated Hub/direct-backend shell/control metadata probes.
It records no credentials, raw messages or notebook contents, executes no user
code and cannot convert a timeout into a pass. Readiness/resource/authentication/
quota/lifecycle/cleanup requirements remain enforced.

15 focused local tests and Ruff pass. Actual isolated local Jupyter shell/control
metadata replies pass; 12 earlier local kernel cycles did not reproduce the Linux
Hub failure. The [instrumented Linux run 52811899064](
https://github.com/qtrpartners/jarvis/actions/runs/52811899064) passes full notebook
lifecycle qualification and complete cleanup. Its actual PR merge source
`99a9083bcbdda3045cfddabe6c378c5629439363` has the same reviewed tree. No readiness
failure occurred, so no active failure capture exists and no root-cause repair is
claimed. This passing PR run does not clear the earlier failed main run.

All 50 exact-head checks and all 12 PR workflows pass, with no rejected workflow.
The candidate is ready for the exact-source owner decision below; no repair of the
earlier failures is claimed. [Evidence receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-diagnostic-candidate-readiness.json).

## Proposed owner decision

Approve merging this exact PR #168 head only after all 50 PR checks pass, provided
main remains `8e34518` and its resulting main tree equals the reviewed tree. Then
move the existing unused single protected 10-minute evidence-verification
invocation to that resulting main commit, gated on all 50 merged-main checks and
the complete 12 successful push-workflow set, unchanged source/protection/input
checks and actual named staging review. Stop on source/tree/protection drift or a
failed/rejected workflow. No automatic retry or exemption is included.

This changes the frozen verifier commit from the earlier [approved review](
pyarrow-maintenance-recovery-review-2026-12-30.md); it therefore requires an owner
decision before merge or protected dispatch. It grants no second verification
invocation. The original failed publication remains failed and consumed.

The frozen source b36741c, producer 52795592386, artifact 18260458255 and existing
image `sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`
remain unchanged. Recovery has no cloud credentials/image access/build/push/
signing/deployment operations. USD 8 initial/USD 1 monthly retained-storage
allowances remain unchanged. Actual protected staging review is separate. The
schema3 evidence record is distinct from a normal accepted production release.

Production exposure, reviewed maintenance promotion/desired state/deployed
health, current patched client cells, held/required Windows and full DASH-006
owner acceptance remain open. No production remediation is claimed by this review.
