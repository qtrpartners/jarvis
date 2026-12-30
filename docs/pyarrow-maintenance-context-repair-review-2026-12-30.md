# Maintenance publisher context repair and revised builder review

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
is still in progress. A merge recommendation is conditional on completion of
all50 exact-head checks and the actual new Ubuntu lint step passing.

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

The same original single invocation remains limited to90 minutes and an8GiB raw
image, frozen sourceb36741c, USD8 initially and up to USD1/month retained candidate
storage. No automatic retry or second invocation is added. The owner must still
review the actual GitHub staging-environment request. No deployment, VM/Cloud Run
execution, client start, private backup read or full DASH-006 acceptance is added.
Production exposure remains open. A published staging candidate will still need
reviewed maintenance integration/promotion consumers and production approval.
