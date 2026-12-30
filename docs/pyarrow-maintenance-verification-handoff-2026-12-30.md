# Verified maintenance evidence and remaining production handoff

Completed source integration — December 30: the owner approved the exact
PR #169 head `ee5056e`. It merged normally at
`947456adb45b2123df5d8245493b30de8dfa96c1`, preserving reviewed tree
`78071fbb5e6b626ab3377758d0d9b7ff796c8272`; all 50 merged-main checks and all
12 push workflows pass. [Owner merge receipt](evidence/research/dash006-maintenance-support-2026-12-30/OWNER-SOURCE-MERGE-RECEIPT.json)
and [main CI clearance](evidence/research/dash006-maintenance-support-2026-12-30/MERGED-MAIN-CI-CLEARANCE.json).
The maintenance support implementation is integrated. Fresh bounded execution
leases and actual protected reviews remain necessary before live staging/physical
restore, private proposal, image copy or deployment; no such action occurred.
Production exposure, patched-image client qualification and full DASH-006 owner
acceptance remain open. PR #160 remains draft at refreshed `c25574c`: current-main integration CI
is running, and exact source merge approval remains separate from release/client
acceptance. [Current integration status](evidence/research/dash006-maintenance-support-2026-12-30/PR160-INTEGRATION-STATUS.json).
Earlier pending-source and CI states below are historical.

Maintenance support checkpoint — December 30: [PR #169](https://github.com/qtrpartners/jarvis/pull/169)
implements the frozen maintenance evidence consumer, bounded legacy staging,
physical restore, private proposal and protected production promotion paths.
Candidate `ee5056ec2b50b08dee7ae14f3003cad74b0f97b1` has 226 focused local tests
passing; all 50 exact-head checks and all 12 PR workflows pass. [Exact source integration review](pyarrow-maintenance-support-merge-review-2026-12-30.md)
records the source/tree, actual legacy interoperability and configuration audit.
Source merge requires the named owner's exact approval after all 50 checks and
all 12 PR workflows pass. No new execution lease, staging/restore run, private
proposal, image copy or deployment has occurred. After source integration and
merged-main CI, prepare fresh bounded execution leases and complete the separate
protected reviews. Production exposure and full DASH-006 acceptance stay open.
Recorded containment/risk-reduction deadline: 2026-12-31T01:19:15Z; verified
remediation: 2027-01-02T01:19:15Z, unless an earlier receipt applies. The owner
needs an execution/containment decision in time; source integration does not
close the finding or extend these deadlines. Earlier checkpoints are historical.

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

## Historical next steps from the verification handoff

The source implementation described above supersedes item 1 below; it awaits
exact owner merge approval. Execution and production gates in items 2–4 remain
open. No older preparation statement grants a live start.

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
