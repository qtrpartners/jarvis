# Frozen maintenance integration and physical recovery lease

Prepared December 30 Indianapolis / December 31 UTC. **No execution or notebook
pause is approved yet.** This review requests one dispatch of each phase below,
sequentially, at trusted main `276781785aaa8df62dfae161139090446a03bd3c`.
All 50 required main checks and all 12 first-attempt push workflows pass. The
extra dependency-graph check also passes. Any main drift stops dispatch until
the exact harness and its CI are reviewed again.

## Subject and evidence

Use only existing image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`,
released source `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`. Airflow remains 3.3.2;
PyArrow and Arrow C++ are 26.0.1. No image build, publication or substitution.
The registry metadata and verifier artifact 18269616400 remain present and
unchanged. The consumer freshly validates successful verifier 52819616152,
the originally failed producer 52795592386 and the retained standard Cosign
bundle. Each protected run freshly checks the original image signature.

[Preparation receipt](PREPARATION.json), [cost model](COST-MODEL.json),
[reviewed observer](lease_observer.py), [safety controls](test_lease_observer.py).
The 12 offline observer controls, Ruff and live read-only baseline capture pass.
Raw baseline resource identities stay in the operator's task directory; no
secret values, notebook contents or private backup contents were read.

## Requested resource and spending authority

Approve **USD 5 total new incremental allowance**, separate from the consumed
client-plan USD 2.65 allowance and prior publication allowances. One start per
phase, no automatic retry. New cloud phases must start before
**2026-12-31T02:00:00Z**; otherwise refresh this review before execution.
This expiry is unrelated to the earlier production containment deadline.

| Phase | Existing workflow | Execution window | Independent cleanup/readback reserve |
|---|---|---|---|
| A: integration | `maintenance-staging.yml` | at most 45 minutes | 30 minutes |
| B: recovery, only after A passes and cleanup is verified | `maintenance-staging-recovery.yml` | at most 180 minutes | 30 minutes |

Use only `qtr-jarvis-stage`, `us-central1`, `us-central1-a`. No conflicting
integration/recovery operation may run in the exclusive phase window. Each
workflow needs its actual named staging review by `joshuamyers22`, admin bypass
disabled and main-only deployment policy. The pinned URL records this lease;
it does not replace owner authorization or either protected approval.

Phase A creates one exact task-owned Cloud Run Job, two sequential executions
(success and intentional failure), one task/parallelism one, 1 vCPU, 1 GiB,
600 seconds per execution, zero provider retries and zero DAG retries. Reserve
1,800 CPU/GiB seconds including startup margin. Check exact one-row output,
absent failed output, remote logs and job deletion. Preserve only its bounded
synthetic output/log/evidence records under existing lifecycle rules.

Phase B creates at most one private PITR SQL clone of the staging Airflow
database (PostgreSQL16, db-g1-small, 10 GiB SSD), one temporary snapshot of the
200 GiB staging notebook data disk, one restored 200 GiB disk and one private
replacement host. The existing CLI default is n1-standard-1; the host image's
boot disk is 20 GiB. Refuse larger or additional resources. The replacement has
no external address, no service account and no scopes. The reviewed harness adds
only its existing recovery identity's instance-local OS Admin Login binding on
that replacement; deleting it removes that binding. Project/source IAM stays
unchanged. SQL/state/data/notebook sources and existing backups are never deleted
or overwritten. Object/state copies use only the unique task recovery prefix.

**The source staging notebook is currently RUNNING.** Approval includes one
graceful stop immediately before Phase B's consistent snapshot and restoring its
prior RUNNING state after cleanup. This can interrupt active notebook sessions;
the operator records the maintenance pause before stopping it. No original disk
is detached, deleted or replaced. Refuse a changed prior state or conflicting
operation until scope is reviewed. Phase A does not require this pause.

## Cost assumptions and retention

The conservative model rounds its USD4.134316685 reservation up to **USD 4.14**, leaving **USD 0.86**
inside the USD 5 ceiling. Verify the exact arithmetic in the machine-readable
model rather than treating an estimate as billing enforcement. Existing baseline
services continue their preexisting charges; no capacity increase is included.

The model uses published [Cloud Run](https://cloud.google.com/run/pricing),
[SQL](https://cloud.google.com/sql/pricing) and
[disk/snapshot](https://cloud.google.com/compute/disks-image-pricing) rates,
with no free credits or discounts. VM compute receives a conservative USD0.10/h
allowance for the [documented default machine](https://docs.cloud.google.com/sdk/gcloud/reference/compute/instances/create).
Standard runners in this public repository are
[free](https://docs.github.com/en/billing/concepts/product-billing/github-actions);
no paid/larger runner is enabled. The storage/network allowance includes small
GCS results, logs and 90-day controlled evidence retention.

Provider metadata returns the three-day system recycle-bin rule. The model
reserves a full 200 GiB snapshot for the
[maximum seven-day recycle period](https://docs.cloud.google.com/compute/docs/disks/configure-recycle-bin)
plus 3.5 hours live, and a 10 GiB/30-day clone-backup contingency. No retention
policy or source backup changes are authorized. Do not opt into a new final
backup. Record any task-only retained backup/recoverable snapshot metadata and
its bounded storage charge; active-resource absence does not mean zero retained
storage. Unexpected tier, capacity, retention or cost drift blocks new work and
triggers cleanup/escalation.

## Independent stop and cleanup

Before each dispatch, capture a fresh baseline with the reviewed observer in a
new local phase directory. After the exact run ID exists, start the observer
outside the GitHub runner, before approving cloud work. Its phase deadline is
the protected job's start time plus the window above, never its queue time.
Pass the exact frozen review URL only after this owner authorization is recorded.
The baseline-only preparation did not arm cancellation or deletion.

The observer checks exact repository run/harness, owner, workflow, main and
attempt1. It records new immutable resource identities; source/preexisting names
are excluded. Cloud Run ownership is tied to the exact run ID. Recovery deletion
additionally requires the exact protected run's logged creation commands; a name
prefix alone is insufficient. Multiple drill groups or identity drift stop
automatic deletion for manual ownership review. At deadline, it cancels only
that run and deletes only verified task resources, in dependency order. No source
database, VM, disk, snapshot or object generation is an automatic cleanup target.

Read back SQL clone/operations, replacement VM, boot/restored disks, temporary
snapshot, Cloud Run job/executions, all task object/state generations and source
notebook state independently of workflow artifacts. The observer requires three
minutes of observed active-resource absence and no pending clone operation; the
operator separately verifies object generations, retained snapshot/backup cost,
task container/key cleanup and notebook state restoration. Failed ownership
proof or API access means **cleanup unverified**, not passed.

The local control-call log separates API latency from resource readback times.
Cancellation/deletion commands succeeding or returning late are not proof of
resource stop time. Workflow timeout and this operator-controlled allowance are
not provider billing kill switches. On lost runner, stalled API or exhausted
cleanup reserve, stop new work, retain exact identities and escalate immediately;
do not silently increase runtime/spending or retry a consumed start.

The first required failure stops progression to the next phase. The reviewed
recovery harness may finish its already-started diagnostic exercises and their
cleanup within its lease; no additional dispatch follows automatically.

## Required acceptance and follow-on approval

Both runs must complete on the same exact harness, produce valid
`maintenance-qualification.json`, and retain their actual named approvals.
Recovery must pass all five exercises, show a separate runnable physical SQL
target validated by this exact image (SQL and Airflow), satisfy RPO300s/RTO7200s,
and pass all four cleanup records plus independent readback. A historical restore
or component browser pass cannot substitute.

Passing evidence permits preparation of the concrete private production manifest
and execution review. This lease grants no private proposal dispatch/merge,
image copy, production deployment, production notebook pause, client run,
acceptance waiver or full DASH-006 owner acceptance. Those remain separate exact
decisions. After verified remediation, review the fresh dashboard image baseline
before client testing: this frozen legacy repair is not the newer merged-main
dashboard/ipykernel baseline. Safari's full Hub journey and the remaining client
cells still need a fresh bounded client lease; Windows remains held and required.

**The production containment/risk-reduction deadline remains
2026-12-31T01:19:15Z (December30, 8:19p.m. Indianapolis); verified remediation
remains 2027-01-02T01:19:15Z.** Maximum qualification and release windows can
outlast the containment deadline. The release owner needs a separate concrete
production remediation/containment decision in time; approving this staging
lease is no deadline extension. Record/escalate a missed deadline under the
[release policy](../../../release-policy.md). Source integration, verified build
metadata and staging work do not close production exposure.
