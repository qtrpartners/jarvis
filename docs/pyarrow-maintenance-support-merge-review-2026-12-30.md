# Maintenance staging/promotion source integration review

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

The requested support is implemented in [PR #169](https://github.com/qtrpartners/jarvis/pull/169),
head `ee5056ec2b50b08dee7ae14f3003cad74b0f97b1`, tree
`78071fbb5e6b626ab3377758d0d9b7ff796c8272`, based on main
`3de573c729be59abd2415a752c8fb89b599c8c8a`. This review concerns source integration
only. Live staging/restore, private proposal, production copy/deployment and full
DASH-006 acceptance are not authorized by it.

## What the 31 files add

- A frozen evidence consumer for actual verification run 52819616152 and artifact
  18269616400, archive SHA256
  `00a83f0db55f55946316a38eff608113bbe7d7987c4ef84e6a14688a2574bb80`.
  It revalidates actual GitHub identities/approvals, original prerequisites,
  source checks, every evidence hash and fresh pinned-Cosign verification. The
  original producer 52795592386 remains failed.
- Four manual main-only workflows for maintenance integration, physical restore,
  a private desired-state proposal and protected production copy/deploy. The
  runtime guard requires all 12 exact-main push workflows and all 50 individual
  CI jobs to pass, actual owner dispatch/attempt 1, and named staging/production
  review without administrator bypass. It rechecks immediately before OIDC.
- Explicit legacy compatibility. Frozen source b36741c predates the newer
  admission/data-access modules and resource catalogue. Its exact staging client
  is hash-checked and wrapped with one task, parallelism one, 1 vCPU, 1 GiB,
  600 seconds and zero retries. Evidence names `legacy-p43-bounded`; it does not
  claim newer governed-admission qualification. The normal staging gate retains
  its admission requirements.
- Deployment uses frozen configuration, `ctl`, jobs, DAGs and dependencies with
  trusted scripts-only orchestration and an absolute SSH entry point. Production
  metadata currently identifies exactly one `research-job`, on the expected old
  digest, with no admission profile. The maintenance path refuses additional
  jobs or a different baseline before starting the notebook, verifies that job
  after deployment, and reads actual Airflow/PyArrow/Arrow C++ versions on every
  running role. Normal promotion keeps its resource-class checks.
- A distinct maintenance private manifest, preserving the exact-final-commit
  human review, single-file/same-repository/current-blob checks, read-only App
  resolver, independent production approval, immutable copy/signature checks,
  backup requirement, OS Login/IAP and scoped cleanup. Normal release validators
  continue rejecting this distinct contract.

Source remains `b36741c9100ec5fb2f7cc23d29caa75add1e18da`; the retained image remains
`sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
Airflow stays 3.3.2 and PyArrow/Arrow C++ are 26.0.1. There is no dependency lock,
Dockerfile, application image rebuild or production state change in this PR.

## Validation and configuration audit

226 focused tests pass, including real pinned-Cosign controls and unchanged normal
release/staging/recovery/deployment contracts. Ruff, actionlint for every
maintenance workflow and host CI, shell/YAML syntax and whitespace pass. Actual
read-only GitHub evidence consumption, real frozen-source import/tree checks,
the actual legacy staging configuration parser and forced resource limits pass.

All 50 exact-head PR checks and all 12 PR workflows pass. No rejected workflow
is omitted from those counts. The actual tested merge tree matches the reviewed
head tree, with main still at the reviewed base.
[Exact-head readiness](evidence/research/dash006-maintenance-support-2026-12-30/EXACT-HEAD-CI-READINESS.json).
Named owner source merge approval remains pending; no live run is authorized.

The supported full CLI view verifies 21 staging variables. An initial API list
returned only the first page of ten recovery variables, causing a mistaken
missing-variable report; that report is withdrawn. Eight canonical non-secret
staging values were reapplied and read back. The earlier snapshot confirms
unchanged project/provider values; the other six pre-update values were not
retained, so no equality claim is made for those immediate earlier values. A
[historical readback](evidence/research/dash006-maintenance-support-2026-12-30/HISTORICAL-STAGING-BINDINGS.json)
confirms all six match the successful December 22 staging job; it cannot rule out
intervening changes. The existing
admission attachment was not modified. No IAM change, secret-value access,
privileged workflow dispatch, resource start, restore or deployment occurred.
[Configuration audit](https://github.com/qtrpartners/jarvis/blob/ee5056ec2b50b08dee7ae14f3003cad74b0f97b1/docs/evidence/research/dash006-maintenance-support-2026-12-30/STAGING-CONFIGURATION-READBACK.json).

## Exact proposed owner decision

Approve merging only PR #169 at the exact head/tree above after all 50 checks and
all 12 PR workflows pass, provided main still equals the reviewed base. Verify the
resulting merge has the same tree. Its merged-main 50-job/12-workflow set must
then pass before any later privileged use.

This is code integration only. The [release policy's ownership rule](
https://github.com/qtrpartners/jarvis/blob/3de573c729be59abd2415a752c8fb89b599c8c8a/docs/release-policy.md)
requires recorded explicit release-manager delegation for the exact change/run;
agent authorship or self-review is not approval. This decision grants no new
execution lease, spending increase, private proposal, image copy, migration or
deployment. The prior publication/verification/client starts remain consumed.

## Remaining execution and deadline boundaries

Prepare fresh resource/runtime/cost leases with independent cleanup/readback
before actual staging/physical restore or production execution. Workflow
timeouts are not spending caps or guaranteed cleanup after runner loss. A pinned
lease-review URL is an audit reference, not automatic financial authorization.
Actual protected environment review remains separate for each run.

The recorded containment/risk-reduction deadline is 2026-12-31T01:19:15Z and
verified-remediation deadline is 2027-01-02T01:19:15Z, unless an earlier receipt
applies. Current production exposure remains open. Maximum integration/restore/
production windows, plus source CI and approvals, can pass the containment
deadline; the release owner needs an execution/containment decision in time.
Critical deadlines cannot be extended by waiver. No containment or production
change is included in this source review.

After actual exact-image qualification, review the concrete private manifest and
current production/backup state, obtain its exact commit review/merge and the
protected production approval, then verify deployed versions, health and cleanup.
Full DASH-006 client cells and owner acceptance remain open; Windows stays held
and required.

[Implementation contract and operator sequence](https://github.com/qtrpartners/jarvis/blob/ee5056ec2b50b08dee7ae14f3003cad74b0f97b1/docs/pyarrow-maintenance-staging-promotion-2026-12-30.md).
