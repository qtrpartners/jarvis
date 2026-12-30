# Verified maintenance evidence and remaining production handoff

The approved merge and single evidence-verification run are complete. PR #168
merged at `3de573c729be59abd2415a752c8fb89b599c8c8a`, tree
`b8659f025d0d04eea873144368a16e9d4ad1a24d`; all 50 merged-main checks and all
12 push workflows pass. The native notebook artifact reports full synthetic
lifecycle qualification and complete cleanup. The earlier readiness failure did
not reproduce and remains unexplained.

[Verification run 52819616152](https://github.com/qtrpartners/jarvis/actions/runs/52819616152)
passed in 15 seconds after actual staging approval by `joshuamyers22`. Its only
approved dispatch is consumed, with no automatic retry. USD 8 initial/USD 1 monthly
retained-image allowances remain unchanged. This run used retained metadata,
with no cloud credentials, image access, build, push, signing or deployment.

## Verified subject and evidence

- Source: `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
  `55a9961ae1444d92b07d6fc8c0d3227e64458ae8`.
- Existing image:
  `us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
- Retained runtime evidence: PyArrow and Arrow C++ 26.0.1, Airflow 3.3.2;
  synthetic Brotli/Parquet round trip and pandas/Polars compatibility pass.
- Artifact: `18269616400`, 1,432,471 bytes, SHA256
  `00a83f0db55f55946316a38eff608113bbe7d7987c4ef84e6a14688a2574bb80`.
- The downloaded artifact passes exact run/approval/source/digest/inventory/hash
  validation. Standard pinned Cosign verifies the retained SLSA bundle with full
  claims, signer, issuer and transparency checks. The original producer
  `52795592386` remains recorded as failed.

[Validated result](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-validated-result.json),
[exact schema-3 record](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-record-52819616152.json),
[strict bundle receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-bundle-verification.json),
[merged-main CI](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-diagnostic-merged-main-ci.json),
[run receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-recovery-run-receipt.json).

This is a distinct verification-recovery record. It validates retained build,
runtime and scan evidence; it is not a new image test/scan, normal accepted
publication, staging integration/restore drill, production deployment or full
DASH-006 owner acceptance.

## Next work requiring a reviewed implementation and execution plan

1. Prepare a maintenance-specific evidence consumer for the frozen schema-3
   record, actual successful verifier run and originally failed producer. The
   current `scripts/gcp_promotion.py` expects successful `staging-publication`
   evidence, matching integration and restore runs. Its production workflow also
   expects that normal publisher's signer. Preserve those normal guards while
   reviewing explicit support for this maintenance source, retained bundle and
   signer. No current consumer/promotion change is included in this handoff.
2. Prepare exact-digest staging integration and recovery qualification, including
   healthy output, controlled failure, remote logs, fresh physical restore and
   cleanup. Review a bounded resource lease before execution. Historical recovery
   evidence retains its approved limits; this verification does not replace a
   fresh restore or current patched client qualification.
3. Review current production state and the concrete private desired-state
   proposal. Require the release owner's exact manifest-commit review/merge and
   separate protected production approval. Verify deployed digest, actual runtime
   versions, health and synthetic readback before closing production exposure.
   No desired-state proposal, production approval or rollout occurred here.
4. Resume the remaining DASH-006 browser/OS cells and full Safari Hub journey
   under a fresh approved client lease. Windows remains held and required. The
   approved support policy and scoped operations/load/recovery documentation
   remain in force; full owner acceptance is still open.

The production security finding remains open until verified remediation or
verified withdrawal under the existing release policy. This handoff grants no
deadline extension, deployment or acceptance waiver.
