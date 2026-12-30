# Retained provenance correction and recovery review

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

Completed owner decision: Joshua Myers approved this exact code merge and one
protected10-minute evidence-verification invocation. PR167 merged normally at
`8e34518dfb93214b8da446a6d3f9bb9853af945f`, with the exact reviewed tree
`448d1b440eb88a0e5ffe4ad45adb6454ca67c8b0`. [Approval/merge receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-owner-merge-receipt.json).
Merged-main CI has49 passing checks and one notebook failure after two inspected
attempts. Both artifacts report complete fixture cleanup. [Failure receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-main-notebook-ci-diagnostic.json).
The one recovery invocation remains unused and blocked; no further automatic
main repeat is planned. [Draft diagnostic PR168](https://github.com/qtrpartners/jarvis/pull/168)
captures active backend/proxy observations without qualifying failures or changing
application/release behavior.15 focused tests and actual local metadata probes
pass; all50 candidate checks and all12 PR workflows pass. The cause remains
unclassified. [Revised exact-source review](pyarrow-maintenance-diagnostic-candidate-review-2026-12-30.md).
No merge or revised
execution candidate is approved. Actual protected staging review remains separate. The original publication
remains failed and its invocation consumed. The proposal below is the approved scope.

The original [publication52795592386](https://github.com/qtrpartners/jarvis/actions/runs/52795592386)
failed at SLSA registry lookup. Its one approved invocation is consumed, with no
retry. [Final producer receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-failed-result.json).
Build,8GiB ceiling, runtime, SBOM, HIGH/CRITICAL scan and image-signature checks
passed. Actual PyArrow/Arrow C++ are26.0.1; Airflow remains3.3.2. The run lasted874
seconds, within the90-minute hard stop. It produced no accepted release record.

The existing candidate is
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
[Registry readback](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-registry-after.json)
confirms all14 prior versions/tags unchanged, and only this image plus its signing
bundle added. Logical new compressed storage is1,304,129,894 bytes; a31-day upper
storage estimate isUSD0.124. This is not a claim about total metered spending.

## Confirmed cause and verification

Cosign3.0.6's default signing-config path writes `--bundle` locally and returns
before registry upload, as shown by the [pinned implementation](https://github.com/sigstore/cosign/blob/v3.0.6/cmd/cosign/cli/signcommon/common.go#L506).
The next command searched the registry and found only the image-signing predicate.
The retained file contains the actual SLSA statement for the correct image/source.

[Read-only pinned-CLI verification](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-local-bundle-verification.json)
passes the exact digest, SLSA type, signer and issuer. Wrong digest/type/identity/
issuer each fail for their expected reason. Full certificate/transparency checks
remain enabled. This diagnosis does not turn the failed producer into a pass.

## Exact proposed code and execution

[PR167](https://github.com/qtrpartners/jarvis/pull/167), head
`2771b35cfe03d18ae5d26d3a8c2443f28de7683b`, tree
`448d1b440eb88a0e5ffe4ad45adb6454ca67c8b0`, contains12 files:

- Correct normal maintenance provenance verification to use the retained bundle,
  then enforce the full existing source/builder/run/subject policy. Preserve and
  hash the bundle and verification receipt. No verifier guard is relaxed.
- Add a separate protected10-minute recovery workflow and reader frozen to the
  original producer7e861cb/run52795592386, artifact18260458255, its archive/all10
  file hashes and the existing image digest. It validates actual named approval,
  complete CI workflow sets, original successful prerequisite steps, runtime,
  scan, SBOM and fresh bundle verification.
- Exercise actual pinned-CLI positive/negative controls in the existing Ubuntu
  job, and add context lint for both manual workflows.89 local focused tests and
  Ruff/actionlint/YAML/action-pin/shell checks pass. The [exact-head CI receipt](
  evidence/research/dash006-pyarrow-progress-2026-12-30/pr167-checks-current.json)
  now records all50 checks passing at the exact reviewed head. The [actual Ubuntu verifier gate](
  evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-ci-verifier-controls.json)
  passes all10 tests, including the five required real-CLI controls.

[Final readiness receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-review-readiness.json)
records the exact source/tree/base and no rejected workflow for this head.
Technical recommendation: ready for the named exact-head integration and single
verification-invocation decision below. No merge or recovery execution is granted
by these passing checks.

The recovery job has only GitHub read permissions, no OIDC permission, cloud
credentials, image access, build, push, signing or deployment. It emits a distinct
schema3 record retaining the failed producer and naming the new verifier's actual
commit/run; normal promotion rejects it. [Actual frozen-input diagnostic](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-input-diagnostic.json)
validates the original archive/hashes and retained runtime/scan/SBOM/signature
metadata without executing recovery or creating an accepted release record.

Proposed named authorization: merge this exact head after all50 PR checks pass,
provided main still equals the reviewed base7e861cb; then use only its resulting
same-tree main merge for one recovery invocation after all50 merged-main checks
and the complete12 push-workflow set pass. Record the actual merge SHA and stop
on any tree/main/protection drift or rejected workflow. Actual protected staging
review remains with the owner. No administrator bypass or automatic retry is used.

This is one new metadata verification invocation, not a retry of the publication.
The original invocation is already consumed, so execution requires a fresh named
decision. Its10-minute hard stop, approximately1.4MB metadata download and no cloud/
new-image operations preserve the existing USD8 initial/USD1 monthly allowances;
no cap increase is requested. Sourceb36741c and the image digest remain fixed.

Code preparation and local verification are complete; neither PR167 merge nor
recovery execution is approved. Production still references the vulnerable old
image. Reviewed maintenance integration/promotion consumers, desired-state/
protected production approval and deployed health/readback remain required.
Windows stays held/required; patched client cells and full acceptance remain open.
