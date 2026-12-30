# One protected maintenance publication: execution review

Final outcome: run52795592386 failed at SLSA registry lookup after the earlier
image/runtime/scan/image-signature gates passed. Its one approved invocation is
consumed, with no retry or accepted release record. [Final receipt](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-failed-result.json).
The correct retained bundle passes strict pinned-CLI verification. [PR167 and
frozen recovery proposal](pyarrow-maintenance-recovery-review-2026-12-30.md) address
the local-file/registry lookup mismatch without rebuilding or republishing this
candidate. New code integration/execution approval is pending; the states below
retain their historical timing.

Current execution state: the owner-approved PR166 correction merged at7e861cb,
with the exact reviewed tree, and all50 merged-main checks pass. The owner also
approved using that corrected builder for this same single invocation and budgets.
[Run52795592386](https://github.com/qtrpartners/jarvis/actions/runs/52795592386)
is dispatched at7e861cb. GitHub records staging approval byjoshuamyers22 and the
legacy-source build is running after successful source/protection/authentication
steps. [Preflight](
evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-corrected-main-final-preflight.json)
and [dispatch receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-run-receipt.json).
The single invocation is consumed; no automatic retry or second start is approved.
No passing publication result or production deployment is claimed. The original c30b5f2 hold
and proposal below are historical; the revised builder is documented in the
linked correction review and owner receipt.

Execution hold discovered before dispatch: the owner approved this invocation
and budgets, but GitHub separately rejects the publisher's job-level runner
context. The50 ordinary job checks did not expose that zero-job workflow failure.
[Correction and revised builder review](pyarrow-maintenance-context-repair-review-2026-12-30.md).
No publication was dispatched; the single approved invocation remains unused.
The original c30b5f2-bound proposal and dry-check observations below are retained.

Prepared after the owner-approved PR164 and PR165 merges. No publication has
been dispatched. This is the concrete subject for a separate invocation decision.

All50 checks now pass on the exact merged builder `c30b5f2`.
[Final CI receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-merged-main-checks.json).
A [read-only gate evaluation](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-publication-preparation.json)
also passes against the actual frozen source, merged PR164, eight source checks,
current main, successful central CI and existing staging protections. This dry
evaluation is not a workflow/OIDC event or publication authority. Recheck these
conditions immediately before any separately approved dispatch. The original
macOS Intel PyPI connection timeout and successful exact-commit targeted retry
are retained in the [CI retry receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-main-ci-infra-retry.json).

| Boundary | Frozen proposal |
|---|---|
| Application source | `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, PR164; tree `55a9961ae1444d92b07d6fc8c0d3227e64458ae8` |
| Trusted main builder | `c30b5f2a45ad1b59fe7537c849c462dacc346fc3`, merged PR165 |
| Workflow | `.github/workflows/maintenance-publication.yml`, dispatched once from `main` with the frozen source input |
| Execution gate | All exact-main checks pass, including successful push `ci.yml`; merged source head and staging protection still match |
| Runner and hard stop | Standard `ubuntu-24.04`; one invocation; 90-minute job timeout; no automatic retry |
| Destination | Existing `us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base`; unique source/run/attempt candidate tag |
| Size | Enforced 8 GiB raw-image ceiling before push; allow 9 GiB in the storage estimate for image and associated metadata |
| Proposed new budget | USD8 for this invocation and its first 30 days of storage; retained-candidate storage estimated below USD1 per month afterward, explicitly included in the requested decision |
| Existing client lease | Unchanged: 9399/10800 seconds, USD2.65, no remaining start authorization |

## Invocation and protection

Immediately before dispatch, verify that `main` still equals the frozen builder,
the source is the approved merged head, exact-main checks pass, the reviewer is
still `joshuamyers22`, and administrator bypass remains disabled. If the builder,
source, protections or cost assumptions change, stop for a revised review.
After dispatch, retain its exact run/head and confirm the expected builder before
the owner approves its staging environment. A mismatched run is cancelled without
environment approval. The owner must complete the actual protected staging review;
the agent does not approve its own environment request.

The workflow revalidates the frozen source/lock/tree, merged owner and eight source
checks before cloud authentication. It builds the legacy source once, pushes a
unique tag and uses the resolved immutable digest for role smoke, installed
PyArrow26.0.1/Airflow3.3.2 inventory, ordinary Brotli round trips, SBOM, unchanged
HIGH/CRITICAL scans, image signature and explicit-source SLSA verification. Any
required failure prevents a passing maintenance release record. Retain the failed
stage and actual candidate identity; do not retry or claim deployed remediation.

No VM, Cloud Run execution, browser session, production deployment, IAM change,
API enablement or existing-tag overwrite is included. The ordinary main publisher
and schema-1 resolver remain unchanged. Maintenance staging/promotion consumers,
production desired-state approval, health/readback and recovery review remain
separate work. No private backup contents are read.

## Cost and retention assumptions

The repository is public and this workflow uses a standard hosted runner, so its
compute is free under [GitHub's current billing rules](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
The observed cache storage limit is10 GiB; do not raise it. Normal cache eviction
may occur. Only bounded metadata artifacts are retained for90 days, with no image
archive uploaded by this workflow.

[Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing)
lists USD0.000136986 per GiB-hour, with free ingress. Without assuming any free
allowance, 9 GiB for30 days is USD0.888; a31-day month is USD0.917. The existing
registry has no cleanup policy. Image storage therefore continues after the run;
this is explicitly not a lifetime USD8 cap. The proposed retained-image allowance
is USD1/month until a separate retention/deployment/cleanup decision. Record
actual stored bytes and references after publication. No existing digest, tag,
signature, backup or repository cleanup policy is deleted or changed by this plan.

For an intentionally conservative transfer estimate, reserve three complete
8 GiB downloads at the highest listed USD0.23/GiB Premium internet destination
rate: USD5.52. North America/Europe list USD0.12/GiB, and local runner layers may
avoid most downloads. [Current internet transfer rates](https://cloud.google.com/vpc/network-pricing).
This is a planning reserve, not a provider-enforced byte or billing limit; observe
the one-run/size/time bounds and stop if the assumptions no longer hold. Do not
add manual image downloads or consumer runs under this approval.

Registry automatic scanning is currently disabled because its API is disabled;
leave that unchanged. The workflow's existing Trivy gate still runs. Automatic
scanning, if separately enabled later, is USD0.26 for a new digest under
[Artifact Analysis pricing](https://cloud.google.com/artifact-analysis/pricing)
and needs its own scope decision. The USD8 reserve includes room above the
USD6.408 modeled transfer-plus-first-month storage estimate. This new publication
budget is separate from the consumed client-plan spending authorization.

## Required decision and completion evidence

Requested: one gated publication invocation with the budget and continuing
retention allowance above. Prior approval covered the two code merges only.
The actual environment approval remains a separate protected control.

After the run, retain run/head/attempt, immutable image digest, source and builder
identity, runtime inventory, SBOM, scan result, signature/provenance verification,
hashed maintenance release evidence, registry growth/retained references and the
pass or first required failure. A publication pass establishes a staging artifact;
deployed exposure and full DASH-006 acceptance remain open. Do not restore an
affected25.0.1 image as a safe automatic rollback.
