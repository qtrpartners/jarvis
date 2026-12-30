# Frozen PyArrow maintenance staging and promotion

This support consumes the verified maintenance record from run **52819616152**,
artifact **18269616400**, at verifier commit
`3de573c729be59abd2415a752c8fb89b599c8c8a`. Its archive SHA256 is
`00a83f0db55f55946316a38eff608113bbe7d7987c4ef84e6a14688a2574bb80`.
The original publisher **52795592386** remains failed. Its identity, successful
prerequisites and original immutable evidence remain required.

The sole supported subject is source
`b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, and image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
It retains Airflow 3.3.2 and changes PyArrow/Arrow C++ to 26.0.1.

## Execution and approval boundaries

| Manual workflow | Gate and authority | Result | Job timeout |
|---|---|---|---|
| `maintenance-staging.yml` | Actual named staging approval; staging integration identity | Healthy DAG/output, controlled failure, remote logs and cleanup | 45 minutes |
| `maintenance-staging-recovery.yml` | Actual named staging approval; existing recovery identity | All five recovery exercises, exact-image physical SQL validation, all four cleanup results | 180 minutes |
| `maintenance-production-proposal.yml` | Exact-main CI; release App limited to `jarvis-live` | One private desired-state PR; no self-approval or merge | 15 minutes |
| `maintenance-production-promotion.yml` | Read-only private resolver, exact manifest-commit review, separate named production approval | Copy the same digest; optionally deploy and read back runtime/health | 15-minute resolver; 60-minute production job |

Every workflow is manual, main-only and repository-only. The actual actor must be
`joshuamyers22`, on attempt 1, with the complete 12 exact-main push workflows
passing, including all 50 unique CI job results with no skips. Main and approval
are rechecked immediately before cloud credentials. Staging and production require actual named environment approval,
administrator bypass disabled and a main-only environment branch policy.
Normal and maintenance workflows share their operation's concurrency groups.

Merging support authorizes no workflow dispatch, resource start, image copy,
private proposal or deployment. The earlier one-run publication/verification and
client leases are consumed. Before each cloud phase, prepare and obtain an exact
resource/runtime/cost lease with a cleanup reserve and independent cleanup
readback. Workflow timeouts are execution limits, not spending caps or proof of
resource cleanup after a lost runner. The operator must retain the failure/stop
procedure and verify deletion/stopping of task resources.

Cloud workflows require a `lease_review` URL pinned to a full 40-character commit
under this repository's `docs/` tree. It is recorded in qualification evidence;
the production value must match the exact reviewed private manifest. The URL is
an audit reference, **not automated proof of financial authorization**. Actual
owner authorization and protected environment review remain required.

## Evidence consumer and frozen execution source

`scripts/maintenance_subject.py` fetches actual GitHub run/artifact/approval
records, verifies both historical CI sets and the original failed producer,
checks the exact archive, all members/hashes, runtime/scan/SBOM metadata and the
source PR's eight checks. It freshly verifies the retained SLSA bundle with pinned
standard Cosign, exact digest/type/signer/issuer and full trust/transparency checks.
No cloud credential is acquired by this reader.

Staging and deployment check out the frozen source in `maintenance-source/`,
install its frozen dependencies and verify the exact tree and Airflow/PyArrow
versions before cloud authentication. A separate scripts-only copy retains the
trusted main harness. Configuration, `ctl`, jobs, DAGs and Terraform come from
the frozen checkout. The SSH adapter uses the absolute trusted entry point so
subsequent connections cannot accidentally load the older checkout's harness.

The integration harness exercises the actual legacy-source DAGs against the
immutable image, including output rows, controlled failure, remote logging and
cleanup. This image and checkout predate the newer admission/data-access modules.
The trusted maintenance wrapper loads the exact frozen application staging client,
checks its hash, and forces one task, parallelism one, 1 vCPU, 1 GiB, 600 seconds
and zero retries. Qualification records the distinct `legacy-p43-bounded` contract
and application-harness source/hash. It does not claim newer governed-admission
qualification. The normal staging path keeps its mandatory admission attachment.
The eight common staging variables are listed in the existing runbook; the
maintenance path neither requires nor fabricates `GCP_STAGING_RESOURCE_ADMISSION`.

The recovery harness restores to isolated temporary resources and uses
that exact image for SQL/Airflow validation. Its evidence must identify a separate
physical SQL target, a runnable instance, successful SQL and Airflow checks, all
five exercises and all four cleanups. SQL measurements must satisfy the existing
300-second RPO and 7,200-second RTO. Source databases, state and notebook disks
retain the existing recovery safeguards.

The eight canonical non-secret staging bindings were reapplied and verified
through the complete supported CLI listing. An earlier missing-variable report
was withdrawn because the initial API list was paginated. The existing admission
attachment was not modified. The audit distinguishes the two values confirmed
against the earlier snapshot from six whose pre-update values were not retained.
No IAM change, secret-value access, resource start or privileged workflow occurred.
[Configuration receipt](evidence/research/dash006-maintenance-support-2026-12-30/STAGING-CONFIGURATION-READBACK.json).
[Actual legacy compatibility check](evidence/research/dash006-maintenance-support-2026-12-30/LEGACY-COMPATIBILITY-VALIDATION.json).

The [read-only consumer proof](evidence/research/dash006-maintenance-support-2026-12-30/READONLY-CONSUMER-VALIDATION.json)
uses the actual public verifier/artifact and fresh pinned Cosign. The
[frozen-checkout interoperability proof](evidence/research/dash006-maintenance-support-2026-12-30/FROZEN-CHECKOUT-INTEROPERABILITY.json)
checks the actual legacy source/tree and `ctl` selection. The focused local suite
passes 226 tests, including real CLI controls and unchanged normal release,
staging, recovery and deployment contracts. These are software/preparation
results; live qualification and production execution remain pending.

Qualification artifacts record actual run/attempt, trusted harness commit,
configuration/source commit, runtime versions, lease reference and frozen
verification run/artifact. Production requires both qualification runs to share
the exact reviewed harness commit and to follow the successful verifier.
Historical recovery or browser component evidence cannot satisfy these gates.

## Private desired state and production

The maintenance private manifest is a distinct schema 2, kind
`production-pyarrow-maintenance`, at `environments/prod/release.json`. It pins the
frozen source/image, verification and failed producer, two qualification runs,
shared harness, execution lease and reason. It permits only this repair's
`promote` operation from the reviewed baseline
`sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3`.
The normal publication/promotion validators continue rejecting this contract.

The App creates only the proposal. The existing exact-final-commit human review,
single changed file, same-repository PR and current private manifest-blob checks
are shared with normal promotion. The resolver has a read-only App token; the
production job receives no App credential. Before OIDC, production rechecks its
actual approval and all upstream proof, including a fresh standard bundle check.
After OIDC it re-verifies the maintenance publisher's image signature, copies
the exact image bytes, requires an unchanged destination digest and signs/verifies
the production reference.

Deploy uses the existing stopped-notebook precondition, expected-current-digest
checks, OS Login/IAP transport, verified pre-migration backup requirement,
transactional `ctl` migration/deploy and all-role health. The observed legacy
production inventory is exactly one `research-job`; its original baseline is
checked before starting the notebook and its new digest is checked afterward.
Any additional batch job blocks this repair pending scope review. Normal
promotion retains its full resource-class catalogue checks. Cleanup retains its task marker/key scope and runs after partial failure.
A separate successful maintenance deployment record requires actual running
container readback on every role: Airflow 3.3.2, PyArrow 26.0.1 and Arrow C++ 26.0.1.

## Operator sequence after source integration and new lease approval

1. Confirm all 50 merged-main checks and all 12 push workflows pass. Prepare the
   concrete staging and restore leases, actual variables/permissions, stop plan
   and resource-cost readback. Obtain approval before dispatching either workflow.
2. Dispatch `maintenance-staging.yml` and `maintenance-staging-recovery.yml` with
   their pinned lease reviews. Complete the separate staging reviews and inspect
   exact-image results, cleanup and the common harness commit.
3. Prepare the production execution lease and current-state/backup review.
   Dispatch `maintenance-production-proposal.yml` with the passing integration
   and recovery IDs, their `qualification_commit`, `reason` and `lease_review`.
4. Review the concrete private manifest. The release owner approves its exact
   final commit and merges the private PR. Dispatch maintenance production
   promotion with `manifest_pr`, the reviewed `lease_review` and reviewed phase
   `publish` or `deploy`; each actual production job retains its own protected
   owner review. No automatic retry or second phase is triggered.
5. Verify the distinct deployment record, running versions, application health,
   batch images and notebook/key cleanup before recording production remediation.

The critical production finding and its existing deadlines remain open until
verified remediation or verified withdrawal under release policy. Full DASH-006
client qualification and owner acceptance remain separate; Windows stays held
and required. No deadline extension or acceptance waiver is provided here.
