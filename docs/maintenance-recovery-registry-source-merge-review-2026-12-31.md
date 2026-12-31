# Recovery registry access: source-only merge review

Decision pending: normal source-only merge of [PR172](https://github.com/qtrpartners/jarvis/pull/172)
at `0dc2add9297d33dc7592ef503f8e4f2dcbcd204d`, base
`41bdd689b99c42e903fda8d82e0ce25b6e59e4ce`, reviewed tree
`17ff50df7d026b05f2412ae9bfa3321173bb25cc`.

All 50 exact-head checks and all 12 first-attempt PR workflows pass. The tested
merge `d4f97a67710f776a2f4bea3b6b2b74e6517604a2` preserves the exact reviewed tree
and expected parents. [CI receipt](evidence/research/maintenance-recovery-registry-source-2026-12-31/EXACT-HEAD-CI.json).

The [complete four-file source review](evidence/research/maintenance-recovery-registry-source-2026-12-31/SOURCE-REVIEW-STATUS.json)
contains the repository IAM declaration, its contract output, identity tests and
[diagnosis](https://github.com/qtrpartners/jarvis/blob/0dc2add9297d33dc7592ef503f8e4f2dcbcd204d/docs/maintenance-recovery-registry-fix-2026-12-31.md).
All 34 mocked Terraform identity controls pass, including the distinct recovery
principal, exact project/location/repository/reader role, absence of a project-wide
registry grant and development/production exclusion. Formatting and whitespace
checks pass. The local module test supplies the mocked default and billing
providers; no live backend or IAM apply is used.

The integration attempt52890311095 passes actual frozen-image application probes
and trusted evidence validation. Its initial observer read failure is retained;
a fresh seven-pair182.585-second read-only absence window passes. Recovery
attempt52892826109 fails before exercises because its existing service account
cannot download the image for fresh Cosign verification. No restore resources
are created, cleanup passes and the same staging notebook is restored RUNNING.
[Actual outcomes and cleanup](evidence/research/pyarrow-maintenance-corrected-qualification-2026-12-31/recovery-failure-receipt.json).

Recommend this four-file source integration after exact-head CI passes and the
named owner approves. It declares `roles/artifactregistry.reader` for the existing
staging recovery identity on the `research` image repository. It grants access to
that repository's images/signatures; it is not a single-image IAM binding.
Development/production receive no new membership, project roles remain unchanged,
and application source, image, dependencies and signature checks remain fixed.

Source approval grants **no live IAM apply, additional start, production restart
or full acceptance**. After an approved normal merge, require merged-main CI
before privileged use. Prepare and review the actual staging Terraform plan before
applying the repository membership. Previous starts are consumed; a fresh bounded
execution lease is required, with both phases bound to the same qualified main
harness. Corrected instance-scoped operation reads and a pause-before-dispatch
restoration lifecycle must be frozen before that lease. Component guards are
prepared but are not a complete live execution plan. Production's finding remains
open and its private containment/restart boundaries remain in force. Windows
remains held and required for full DASH-006 acceptance.
