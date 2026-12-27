# REX-004 qualification record — 2026-12-27

**Status: P8.4 is complete for GCP staging component engineering.** Native access
and recovery passed, and the corrected lifetime-priced cost comparison passes at
**0.6071% against the unchanged 10% limit**. The original **13.6278% counter-based
failure remains retained and unqualified**. Reconciliation used existing native
execution/log evidence and read-only provider queries; no further workload, paid
build or reservation was needed. This is engineering estimation accuracy under
the published pricing contract, not provider invoice reconciliation.

The [contract](research-governance.md) defines the outcomes and boundaries. The
[approved staging plan](research-governance-staging-plan.md) permits USD 5 total,
including cleanup, separately from REX-003. The
[machine-readable summary](evidence/research/rex004-2026-12-27/qualification-summary.json)
and [independent final readback](evidence/research/rex004-2026-12-27/final-readback.json)
retain the original stopped result. The
[cost reconciliation](evidence/research/rex004-cost-reconciliation-2026-12-27/README.md)
supersedes its cost-gate disposition without rewriting those receipts. These are ordinary engineering artifacts, not prospective
evaluation evidence or independent production/source-owner acceptance.

## Runtime and successful native gates

Runtime source: `d3958348f87e9975d624678e598958e6545a61ae`. The frozen GCP core candidate
was `us-central1-docker.pkg.dev/qtr-jarvis-stage/research/rex004-d395834-core@sha256:c4242f032b97dfaf9a62da35bb1468d02ff7cb4657e1affeb8bb2c997877a3a4`.
It was qualified only against owned synthetic PostgreSQL publications in
`qtr-jarvis-stage/us-central1`, then removed. It was never promoted to the frozen
JPR-030 pilot or a production runtime.

| Gate | Actual result and retained evidence |
|---|---|
| Frozen image and supply chain | [Gate receipt](evidence/research/rex004-2026-12-27/supply-chain-gate.json): required VERIFIED Cloud Build, SLSA level 3, two signed envelopes bound to the exact source archive/digest, SPDX 1,051 packages; zero reported fixable HIGH/CRITICAL vulnerabilities and zero reported secrets under the repository's `--ignore-unfixed` policy |
| Individual authority | Separate Alice/Bob workload identities, SQL authority/read/audit/observer logins and versioned secret grants; authenticated principal/environment spoofing denied; verified-TLS native published queries pass |
| Classified source and quality | Native writes/private-view reads denied; Bob's separately granted restricted view works, unknown classification is denied; corrupted publication rejected and scoped quality/freshness status remains visible |
| Export and cloud IAM | Actual approved GCS Parquet export, absent bulk approval and changed destination denied; each actor's other-secret and foreign-export-prefix probes denied by native IAM; [Alice](evidence/research/rex004-2026-12-27/actor-result-alice.json) / [Bob](evidence/research/rex004-2026-12-27/actor-result-bob.json) |
| Revocation | Alice's authority disabled, four native logins disabled, held source session terminated, new read denied; Bob continues successfully. No source data, existing grants or charges are deleted by revocation |
| Scoped operational status | Both users see actual own-charge projections, including retained failed history; stale publication, injected incident, missing mount and safe audit quality aggregates remain explicit |
| Narrow controller authority | [Native IAM readback](evidence/research/rex004-2026-12-27/native-controller-iam.json): run/view only on its two owned jobs; no override permission or project role; job-scoped execution polling succeeds |
| Audit/export recovery | [Safe aggregate](evidence/research/rex004-2026-12-27/audit-safe-aggregate.json): all 36 row-free audit events restore into an empty isolated target with matching trusted SHA/row digest and RLS restored; tampered, wrong-environment and nonempty restores denied; output bytes match terminal audit SHA/size |

The private audit snapshot is 24,475 bytes, SHA-256
`252ab9e823a80b0f9e16ee060d0607f0d5595f43350cd9c9094172bd788d5ddf`;
its row digest is `62e6e2bd7d608d724dfa4c4414e206e2167d511c932bfaf19a5322231f07d22c`.
The controlled aggregate retains hashes/counts rather than query values,
credentials or returned market rows. The approved output was 2,361 bytes with
SHA-256 `fd3e454058f99c429dc6fd57ba95f9cdd6ddb5907d9788fcea4d7d478c6781da`.

## Corrected cost-accuracy gate

The previous method treated a sampled startup/request counter as full job lifetime
and multiplied it by the requested CPU/memory shape. That conversion was invalid:
the retained native CPU and memory allocation counters have different units and do
not reconcile to a common full-container duration. A late readback returned the
same totals, so merely waiting longer does not fix this evidence. The provider-side
cause of the discrepant CPU allocation is not established; no startup-boost charge,
missing interval or calibration factor is inferred.

[Cloud Run pricing](https://cloud.google.com/run/pricing) defines jobs by container
instance lifetime. The corrected method uses the exact native Started condition
and the independently retained system `exit(0)` event for the **same execution,
task, attempt and container instance**, with the exact pinned image, native
1 CPU/2 GiB limits and cost attribution. Provisioning `execution.startTime` and
later control-plane completion are separate timestamps. The original process
meter remains the independent estimate. Both prices use the already reviewed
region/card, one-minute minimum and upward 100 ms precision.

| Accepted lifetime-priced input/result | Value |
|---|---:|
| Native Started condition | 2026-12-27 13:22:12.118709 UTC |
| Matching native container exit | 2026-12-27 13:25:13.226799 UTC |
| Complete native container window | 181.108090 seconds |
| Original instrumented process elapsed | 180.000615998 seconds |
| Process allocation-price estimate | USD 0.00396220 |
| Native lifetime allocation-price estimate | USD 0.00398640 |
| Relative discrepancy / unchanged limit | **0.6071% / 10% — passed** |

The [reproducible result](evidence/research/rex004-cost-reconciliation-2026-12-27/cost-qualification.json)
includes the evidence digest, native image/source identity and explicit measurement
coverage. `python -m jobs.common.research.cost_evidence` reproduces it offline and
fails closed on missing/foreign/ambiguous events, retries, fan-out, sidecars,
unqualified allocation, CPU boost, GPU, attribution mismatch and incompatible
billing quanta. Old counter-only observations remain readable as **unknown** and
cannot qualify even when their numbers happen to agree. No counter was repaired
or relabelled as an invoice. Qualification covers this bounded CPU engineering
scenario; additional native providers, allocations and integrated acceptance remain
separate gates.

## Original counter failure (retained)

The native workload and provider metric have one unique job name, one execution,
one task, zero retries and native readback of the exact frozen image, 1 CPU/2 GiB.
The metric is `run.googleapis.com/container/billable_instance_time`, a DELTA DOUBLE
seconds counter for `cloud_run_job`. The collector waited through the documented
60-second sample/120-second visibility period and retained raw intervals and stable
polls. Native CPU/memory allocation counters were collected independently too.

| Clean calibration input/result | Value |
|---|---:|
| Instrumented process elapsed | 180.000615998 seconds |
| Cgroup v1 CPU consumed / observed quota | 167.403945162 CPU-seconds / 0.93 CPU |
| Native billable-instance counter sum | 158.404016743 seconds |
| Native CPU-allocation counter sum | 218.415576802 CPU-seconds |
| Native memory-allocation counter sum | 316.808374207 GiB-seconds |
| Estimate under reviewed region/rate/minimum/quantum | USD 0.00396220 |
| Same allocation-priced calculation from native billable counter | USD 0.00348700 |
| Relative discrepancy / allowed limit | **13.6278% / 10% — failed** |

The [clean result](evidence/research/rex004-2026-12-27/cost-probe-clean-result.json),
[raw native points](evidence/research/rex004-2026-12-27/cost-probe-clean-native-points.json),
[native execution](evidence/research/rex004-2026-12-27/cost-probe-clean-execution.json)
and [authoritative metric descriptor](evidence/research/rex004-2026-12-27/container-billing-descriptor.json)
retain the discrepancy. The identity stayed present until confirmed termination.
The cgroup quota is an observed container limit; it does not replace native
allocation readback or redefine the billed resource class. These figures are
allocation-priced estimates, not provider invoice reconciliation.

The orchestration interval also failed comparison: 267.565465 seconds between
native Started/completion conditions versus 182.651016537 provider billable seconds.
Deployment, process, utilization and provider billing intervals must not be
silently treated as interchangeable. These counter-based comparisons remain
unqualified. The correction above changes the measurement basis to complete native
container lifetime under the documented job pricing contract. It does not make
the sampled counters agree: direct CPU/GiB-second pricing of their raw totals is
USD 0.0045650971 and still differs from the process estimate by 13.2067%. That
diagnostic is retained explicitly rather than used as whole-job billing evidence.

## Earlier failures and corrections

The first candidate (`1a8d40e`) passed its supply-chain gate but setup initially
failed on an unsupported IAM CLI option before any execution. PostgreSQL 16 cleanup
also required SET membership on the temporary owner's own newly created roles.
Recovery removed the owned objects/login; only that task-owned throwaway login's
password was refreshed in memory. Original passwords and worker grants were unchanged.

The first native controller used long-running-operation polling, which requires
location-wide `run.operations.get`. It failed under the deliberately narrow job
bindings. Its child was cancelled and both full reservations retained as failed.
The corrected runtime polls the owned job's execution without broader IAM; four
focused tests cover completion and ambiguous submission/read preservation.

An initial isolated 180-second meter had a read-only network interruption. Its
cleanup incorrectly removed its identity before the worker ended. The one actual
successful execution was reconciled without resubmission, its full charge retained,
and its already-terminal job removed. That run was unsuitable as a clean calibration.
Read-only retries and teardown were corrected; the clean repeat above kept the
same duration and threshold and still failed. Both results remain in the evidence.

## Validation, cleanup and spending

The corrected full local suite passed **961 tests with 15 skips** in 124.68 seconds;
Ruff, mypy over 100 source files and actionlint passed. All **34 GitHub checks**
passed on runtime commit `d395834`, including PostgreSQL 16/17 governance and native
nonroot Linux counters. The full suite requires host subprocess/local PostgreSQL
socket access; a prior sandbox-restricted repeat was stopped and is not counted
passing. The [local meter aggregate](evidence/research/rex004-2026-12-27/local-meter.json)
records its exact source hash and explicitly makes no native billing claim.

After the final cost-method guards the full suite passed **998 tests with 15 skips**
in 118.70 seconds, including real PostgreSQL 16 cost-observation visibility and
denial checks. Ruff, mypy over 101 source files and actionlint pass. The 37 added
tests include retained native evidence, the exact 10% boundary, the billing floor
and quantum, outside-tolerance CLI failure, truncated logs and attribution faults.
CI also runs the retained-evidence CLI directly on PostgreSQL 16/17 jobs. GitHub
check results are recorded against their actual commits rather than inherited
from the earlier runtime check set.

[Final readback](evidence/research/rex004-2026-12-27/final-readback.json) confirms zero
owned jobs, service accounts, secrets, databases, images, object generations or IAM
bindings remain. Cloud Build/Container Analysis return to their initially disabled
state. Original IAM bindings, SQL users, writer table/column privileges, constraints,
policy keys, four running hosts and the frozen pilot remain unchanged. Owned local
test containers are removed; the user's two original PostgreSQL containers remain
healthy.

[Ledger preservation](evidence/research/rex004-2026-12-27/ledger-preservation.json)
retains every original row and **seven new full reservations**: five complete and
two failed, **12,810 CPU-seconds / 25,620 GiB-seconds**, with no refunds. The two
failed rows were the earlier controller/child attempt; the functional cohort and
both actual meter executions completed. A qualification failure does not rewrite
a successful worker's actual terminal state.

The [conservative estimate](evidence/research/rex004-2026-12-27/total-cost-estimate.json)
is **USD 3.49**, below the approved USD 5 total. It includes all four native build
and scan durations, full configured job-deadline allowances (including failures),
27 secret versions charged for a duplicate full month, duplicate full-month registry
storage and USD 1 cleanup/storage/network/logging contingency. Actual provider
billing is not settled. Rates are referenced to
[Cloud Build](https://cloud.google.com/build/pricing),
[Cloud Run](https://cloud.google.com/run/pricing),
[Secret Manager](https://cloud.google.com/secret-manager/pricing) and
[Artifact Registry](https://cloud.google.com/artifact-registry/pricing).

[PR #151](https://github.com/qtrpartners/jarvis/pull/151) remains draft and stacked
on #150. Neither is merged by this task. Real source-owner classifications,
independent operations/security acceptance, hostile-Python/DLP boundaries, per-user
notebook tenancy and native AWS/Azure expansion retain their separate gates.
