# Corrected maintenance source integration and replacement qualification

Status: prepared; **new owner approval is pending**. No replacement integration,
restore, staging pause or production restart is authorized by preparation.

## Exact source decision

[PR171](https://github.com/qtrpartners/jarvis/pull/171), head
`69bf3fcf49634eea2ff58d73636b04c0fb9d2209`, tree
`d8436144a66a76732c641c2e3f87dfa82e71e771`, against main
`276781785aaa8df62dfae161139090446a03bd3c`. Approve a normal source-only merge
only if the head/base stay fixed and its actual tree equals this reviewed tree.

All 50 exact-head checks and all 12 first-attempt PR workflows pass. The tested
merge `5301350dd9a8fb6e1f2e72d113e6237b4b5b9087` has this exact tree and
expected parents. [CI receipt](exact-head-ci.json) and [complete ten-file inventory](file-inventory.json).

The maintenance wrapper canonicalizes only the verified frozen staging DAG's
file argument. Actual Airflow/core3.3.2 reproduces the relative-path failure and
passes the absolute-path case through authenticated local execution. A separate
CI fixture defect is corrected by binding source partitions and observation
clocks explicitly; all79 PostgreSQL16 governance tests pass across midnight/year
cases. The maintenance suite passes166 checks with6 local optional Cosign checks
skipped. The ordinary source/image, dependency and application runtime files are
unchanged. [Detailed diagnosis and actual comparisons](https://github.com/qtrpartners/jarvis/blob/69bf3fcf49634eea2ff58d73636b04c0fb9d2209/docs/maintenance-dag-path-fix-2026-12-31.md).

The first a457237 candidate's governance failure remains evidence; it was not
blindly rerun or relabelled. The source decision covers the final ten-file diff,
including the one wrapper, two test modules and diagnosis/evidence.

## Replacement execution decision

After the approved merge preserves this exact tree, require **all50 actual
merged-main checks and all12 first-attempt push workflows to pass** before either
cloud phase. The observer validates the actual merge's exact reviewed tree and
ordered parents (2767817 base, 69bf3fc approved head), rather than guessing its
future SHA. Record that actual SHA and use it for both phase dispatches. Reject
main/head/tree drift before acquiring cloud credentials.

Approve one **replacement integration dispatch**, then one **dependent recovery
dispatch only after integration and independent cleanup pass**. This replaces
the consumed/expired earlier execution scope. The original run52868963966 failed
before task execution, created/deleted its bounded job, and has independent
job-absence/empty-execution readbacks. Its unused recovery authority cannot act
as an integration retry. No additional retry is granted.

Keep **USD5 total incremental ceiling across the old failed and proposed runs**;
this is not another USD5 allocation. [Cost model](COST-MODEL.json) reserves
USD4.933357485 (round up to4.94), including the earlier attempt allowance, maximum
seven-day snapshot recycle retention and a20GiB/30-day clone-backup contingency.
Prior client/publication caps stay separate and unchanged. Standard Ubuntu
runners only; no paid/larger runner, publication or rebuild. Cost sources remain
[Cloud Run](https://cloud.google.com/run/pricing), [SQL](https://cloud.google.com/sql/pricing),
[disks/snapshots](https://cloud.google.com/compute/disks-image-pricing) and
[public-repository Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

New protected jobs must actually start before **2026-12-31T06:00:00Z**. Cancel
unstarted task dispatches at that cutoff; approval wait does not extend it.
Already started phases retain their approved windows and cleanup reserves.

| Phase | Maximum protected job window | Cleanup/readback reserve |
|---|---|---|
| Integration: `maintenance-staging.yml` |45 minutes from actual first job step|30 minutes|
| Physical recovery: `maintenance-staging-recovery.yml` |180 minutes from actual first job step|30 minutes|

The sole immutable image remains
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`,
source `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, Airflow3.3.2,
PyArrow/Arrow C++26.0.1. Keep verifier52819616152/artifact18269616400 and the
original failed producer52795592386; freshly verify their standard evidence and
the actual image signature. No substitution with current main's image.

Use only qtr-jarvis-stage/us-central1/us-central1-a. Integration permits the exact
single task job, success plus intentional-failure execution, 1vCPU/1GiB/task,
parallelism1,600seconds/execute, zero provider/DAG retries. Recovery permits one
private PostgreSQL16 db-g1-small/10GiB SSD PITR clone, one snapshot of the200GiB
source notebook disk, one200GiB restored disk and one n1-standard-1 replacement
with20GiB boot disk, no address/service account/scopes. Allow only the existing
recovery identity's replacement-instance-local OS Admin Login binding. Source
databases/disks/backups, project IAM, retention policies and networking stay
unchanged. Only unique task object/state generations may be restored/deleted.

## Notebook pause and independent recovery

Approval includes one graceful **staging-only** notebook stop and restoration of
its original RUNNING state; it can interrupt active staging notebook sessions.
Require unchanged identity and prior state in a fresh pre-dispatch baseline.
Pause after the dependent recovery dispatch exists, before its named staging
review, so the remote preflight sees a consistently stopped source.

[Pause/restoration supervisor](pause_recovery_source.py) and
[identity/state guards](staging_pause.py) are separate from the GitHub runner.
The source pause is capped at210minutes **including approval wait**: after180
minutes it cancels this recovery run, reserves25minutes for task cleanup and
5minutes for original-state restoration. Late approval can therefore shorten
available recovery execution time. It restores only the same staging VM; it
never starts a production VM. Changed identity/state, unknown stop outcome or
failed start/readback requires manual escalation and is not reported as restored.

The [independent resource observer](lease_observer.py) captures immutable IDs,
excludes every preexisting/source resource, and requires exact run creation-log
proof for recovery deletion. Multiple drill groups or identity drift require
manual review. It cancels only its own expired run and cleans only its verified
task resources. Verify active-resource absence repeatedly, no pending clone,
all object/state generations, retained snapshot/backup metadata and source state.
Distinguish control-call latency from resource readback time. Neither a workflow
timeout nor the USD allowance is a provider billing kill switch. API/ownership/
cleanup uncertainty stops new work and triggers escalation, not a hidden retry.

The [job-start supervisor](start_phase_observer.py) excludes queue time from the
resource window. 23 offline ownership, merge-binding and pause/restoration safety
controls pass. The baseline path has actual read-only staging validation. No
pause/restoration or replacement resource has been exercised during preparation.

Both runs still require their **actual separate named GitHub staging approvals**,
main-only policy and no admin bypass. Both must produce valid maintenance
qualification records on the same actual harness. Integration must pass output,
controlled failure, remote logs and cleanup. Recovery must pass all five
exercises, exact-image physical SQL/Airflow validation on a separate runnable
target, RPO300/RTO7200seconds, all four workflow cleanup results and the additional
independent readbacks/restoration. The first required failure blocks progression.

## Production and client boundary

Production is under separately approved scoped running-workload containment;
private incident/restart records retain its exact boundary and missed deadline.
**No production VM restart, image copy, deployment, private proposal/merge,
client start, deadline extension or full DASH-006 acceptance is included.**
The security finding stays open until verified repair or eligible withdrawal.
Review the cold-start and failure/rollback behavior before any future production
execution; the existing routine startup path cannot silently undo containment.
Protected production/private-manifest gates remain required for the later repair.
Safari's full Hub journey and patched dashboard client qualification are later
fresh-baseline/lease work. Windows remains held and required.
