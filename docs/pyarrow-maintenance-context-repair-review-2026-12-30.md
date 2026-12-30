# Maintenance publisher context repair and revised builder review

Final publication outcome: the context correction passed its actual workflow
steps, but the one publication failed later at SLSA registry lookup. Its invocation
is consumed, with no retry or accepted release record. [Final result and PR167
recovery review](pyarrow-maintenance-recovery-review-2026-12-30.md). The successful
merge/source-context observations and intermediate running state below are historical.

Completed owner decision: Joshua Myers approved PR166's exact head and the
conditional same-tree builder authorization below. It merged normally at
`7e861cb9d35f0b849642ba58662c138eca64f464`; the merged tree exactly matches
`3052a688426acd43a625d7502a903b71f5280b27`. [Approval/merge receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-context-owner-merge-receipt.json).
All50 exact merged-main checks and the live source/protection preflight pass.
The single approved [publication run52795592386](https://github.com/qtrpartners/jarvis/actions/runs/52795592386)
is dispatched at that exact builder. GitHub records protected staging approval
byjoshuamyers22; frozen-source/protection checks and cloud authentication pass,
and the legacy-source build is running. [Dispatch/approval receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-run-receipt.json).
The one invocation is consumed; no automatic retry is authorized. No passing
publication result, production deployment or client start is claimed.
The prior review and failure history below retain their original scope.

Publication is blocked before dispatch. The owner approved the one invocation
and its budgets in the [frozen publication review](pyarrow-maintenance-publication-run-review-2026-12-30.md).
That authority remains unused. [Approval and zero-job history receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-owner-approval.json).

The ordinary50 job checks passed atc30b5f2, but GitHub separately rejected the
manual publisher workflow without creating any jobs. Those job checks did not
establish that the publisher was dispatchable. Its job-level `env` contains
`${{ runner.temp }}`, a context unavailable there. GitHub's [context availability
table](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#context-availability)
permits `runner` in step contexts, not job `env`. Actionlint1.7.12 reproduces
the original rejection at line35 and accepts the correction.

## Exact correction

[PR166](https://github.com/qtrpartners/jarvis/pull/166), head
`6171bcca3bcc09893fbd5107b7597dfd4532a3fa`, tree
`3052a688426acd43a625d7502a903b71f5280b27`, contains only two workflow changes:

- Resolve the same `$RUNNER_TEMP/maintenance-source` path in the initial runner
  step and export `SOURCE_DIRECTORY` through `$GITHUB_ENV` for subsequent steps.
- Add SHA256-verified actionlint1.7.12 validation of the protected publisher to
  the existing Ubuntu host CLI job, so this failure reaches an ordinary CI gate.

There is no new job, trigger, permission, application dependency, legacy source,
image/digest authority, cloud role or production consumer. The new linter downloads
one bounded public tool archive, verifies its pinned official release checksum,
and runs without cloud credentials. Existing runner timeout/cache limits remain.

[Local validation](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-context-correction-validation.json):
original workflow fails context lint; both corrected workflows pass; all embedded
shell blocks pass `bash -n`;45 existing maintenance/release/promotion tests pass.
[Exact-head CI receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/pr166-checks-current.json)
now records all50 checks passing at the exact reviewed head. The [actual Ubuntu lint step passes](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-context-correction-ci-lint.json),
including its pinned archive checksum verification. [Readiness receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-context-correction-readiness.json)
also records no rejected publisher workflow for this head. No protected
invocation has run. Technical recommendation: ready for the named merge and
revised-builder decision, with both notebook attempts retained below.

The first notebook isolation/recovery job failed a new-kernel readiness check
after the missing-mount test: kernel HTTP200/idle, IOPub traffic, no matching shell
reply within its unchanged budget. Its artifact has source recovery result30,
but `qualified:false` and cleanup with one home image plus a filesystem error.
Nearby proxy EPIPE errors are retained without a causal claim. The test and
application are unchanged by this two-workflow diff. One exact-head diagnostic
repeat passed after inspection; no fixture/threshold/resource change or
further automatic repeat is included. [Original failure receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-context-notebook-ci-diagnostic.json).
The repeat's actual artifact reports `qualified:true` and zero remaining task
containers, networks or home images, with no cleanup errors. The original failure
and its cleanup residue remain retained. The cause is unclassified and is not
claimed repaired by this workflow fix; named review must include that limitation.

## Revised decision boundary

The prior execution review binds builderc30b5f2 and says to stop if it changes.
The existing publication budget and unused invocation are still approved; they
are not requested again. What requires a new named decision is this two-file
merge and the corrected builder used for that same single publication.

Proposed revised authorization: merge PR166 at the exact reviewed head after all
50 checks pass, then use its resulting main merge as the builder only if the
merged tree equals the reviewed tree above, current main is that merge, all50
merged-main checks pass, and no zero-job workflow-validation failures exist for
that builder. Record the actual merge SHA before dispatch. Any tree drift,
unreviewed main update, failed/pending CI or changed protection stops execution.
No administrator bypass is included.

Before merging, verify main still equals the reviewed basec30b5f2. The approved
legacy application source and all publication spending/start limits stay fixed.

The same original single invocation remains limited to90 minutes and an8GiB raw
image, frozen sourceb36741c, USD8 initially and up to USD1/month retained candidate
storage. No automatic retry or second invocation is added. The owner must still
review the actual GitHub staging-environment request. No deployment, VM/Cloud Run
execution, client start, private backup read or full DASH-006 acceptance is added.
Production exposure remains open. A published staging candidate will still need
reviewed maintenance integration/promotion consumers and production approval.
