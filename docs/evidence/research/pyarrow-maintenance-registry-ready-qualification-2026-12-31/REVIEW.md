# Staging registry repair and fresh frozen-image qualification

Status: prepared; **live IAM apply and new starts need explicit owner approval**.
The earlier decision approved source integration only. Previous starts are consumed.

## Exact source and saved IAM plan

PR #172 merged normally at `930e52366ae4a17515d07bbf91c2f188c06c8fc3`, preserving
tree `17ff50df7d026b05f2412ae9bfa3321173bb25cc` and reviewed parents.
[All 50 merged-main checks and all 12 first-attempt push workflows pass](MERGED-MAIN-CI.json).
No application/runtime, dependency, image or signature bypass is introduced.

Approve **one staging Terraform apply** of the private saved plan with SHA256
`9931a4bfe911dc57eaeb41c28bceb09121e756d61dfae197d58141704eff17bf`.
The [actual plan review](IAM-PLAN-REVIEW.json) has one managed addition and zero
updates/destroys: `module.platform.google_artifact_registry_repository_iam_member.recovery_reader[0]`.
It adds `roles/artifactregistry.reader` for
`serviceAccount:research-stage-recovery@qtr-jarvis-stage.iam.gserviceaccount.com`
on `qtr-jarvis-stage/us-central1/research`. This membership persists after the
qualification cleanup. It covers the repository's images/signatures, not a
single image. Existing policy members and project roles remain unchanged.

The plan uses the canonical `environments/stage` state. Planning left its generation
and size unchanged. A missing required image input was supplied from the existing
staging job's immutable image metadata solely for planning; no workload/image
change is present. This is a targeted IAM repair plan, not full-stack convergence.
Raw plan/state and private inputs remain local. The [apply guard](operator/apply_registry_reader.py)
checks owner approval, deadline, source/main CI, saved-plan hash, exact binding and
unchanged state generation. One command, ten-minute command bound, no retry after
an uncertain outcome. Apply and new phase starts must begin before
**2026-12-31T08:00:00Z (3:00 a.m. Indianapolis, December31)**.

## One fresh integration and one dependent recovery

After the exact apply succeeds and reader membership is verified, approve one
new integration dispatch, then one physical-recovery dispatch **only if integration
and independent cleanup pass**. Both use the same actual 930e523 main harness.
The earlier passing integration52890311095 remains dated evidence at41bdd689;
it cannot pair with a new-harness recovery. Recovery 52892826109 failed at registry
signature access before exercises. No restore was qualified; its cleanup and
original staging notebook restoration pass. No previous start is reused.

| Phase | Maximum from actual first protected job step | Cleanup/readback reserve |
|---|---|---|
| `maintenance-staging.yml` |45 minutes|30 minutes|
| `maintenance-staging-recovery.yml` |180 minutes|30 minutes|

Both runs still require their actual **separate named GitHub staging reviews**.
No admin bypass, automatic retry, extra start, publication or rebuild is included.
Cancel unstarted task runs at 08:00Z. Started phases retain their bounded windows.

Keep the exact image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`,
source/config `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, Airflow 3.3.2 and
PyArrow/Arrow C++ 26.0.1. Fresh standard verifier52819616152/artifact18269616400,
original failed producer52795592386 and actual image-signature checks remain mandatory.

Use only qtr-jarvis-stage/us-central1/us-central1-a. Integration permits one exact
job, one success plus one intentional-failure execution, 1vCPU/1GiB, one task,
parallelism1,600seconds/execute and zero task/DAG retries. Recovery permits one
PostgreSQL16 db-g1-small/10GiB SSD PITR clone; one snapshot of the200GiB source
notebook disk; one200GiB restored disk; and one private n1-standard-1 replacement
with20GiB boot disk, no public address, attached service account or scopes.
The existing recovery identity may receive only the reviewed replacement-instance-
local OS Admin Login binding beyond its existing grants and the new repo reader.
Keep original databases, disks, backups, networking, billing and project IAM intact.
Only unique task object/state generations may be restored/deleted. Recheck fresh
identities, sizes, source statuses, PITR and retention bounds before each phase.

## Pause, observation and acceptance safeguards

Approval includes one graceful staging-notebook stop and restoration of its
original RUNNING state; active staging sessions can be interrupted. The reviewed
source identity is 1655388099525320374. **Verify it TERMINATED before dispatching
recovery**, with the independent restoration supervisor already armed. This
resolves the observed race between dispatch, early GitHub review and pause.

The [pre-dispatch supervisor](operator/pause_before_recovery.py) reserves ten
minutes to obtain a confirmed dispatch, then enforces at most 210minutes including
approval wait: cancel this run after180minutes from the pause request, reserve
25minutes for cleanup and five for restoration. Late approval shortens available
execution time. Identity/state uncertainty stops progression and is recorded;
restoration never starts a production VM. No restored state is claimed without
same-identity RUNNING readback.

The [one-use dispatcher](operator/qualification_controller.py) requires the exact
applied grant and a fresh membership readback before either start. It records
intent/counter before its one POST and resolves an uncertain response using reads,
without repeating the POST. It automatically arms the job-start/resource observer
for the exact recorded run. The [observer](operator/lease_observer.py) excludes
preexisting/source resources, requires creation proof before deletion, scopes SQL
operation reads to known and requested clone targets, and preserves pending-target
visibility even before a target appears in inventory. Failed reads do not become
empty lists. Repeat active-resource absence observations for at least 180seconds;
separate monotonic observation time and API latency from server cleanup time.
Retained snapshot/backup metadata and charges remain explicit.

Use the trusted actual-artifact consumer. Require all integration output, failure,
remote-log and cleanup checks. Recovery needs all five exercises, all four cleanup
results, fresh physical SQL/Airflow validation on a separate runnable exact-image
target, RPO 300/RTO 7200 seconds, independent cleanup and source restoration. The
[final chronology check](operator/recovery_completion.py) rejects supervisor errors,
early source restoration, mismatched evidence and dispatch before pause verification.
It accounts for GitHub's whole-second timestamps using the ordered local dispatch
intent. All 69 offline safety controls and Ruff pass. They are preparation evidence,
not a live recovery qualification. First required failure blocks progression.

## Cumulative cost and remaining boundaries

Keep **USD 5 total incremental ceiling across all prior and proposed maintenance
qualification attempts**, not another USD 5 allocation. [Cost model](COST-MODEL.json)
reserves USD 4.969357485, rounded up to 4.97, including a full USD 0.036 carry-forward
for the prior passing integration. It assumes no free credits/discounts and covers
3.5hours of clone/VM/disks, full200GiB snapshot storage plus up to seven days of
recycle retention,20GiB/30days clone-backup contingency and logs/network/evidence.
No final backup is opted in; source backups and retention policy stay unchanged.

Current rate inputs are [Cloud Run CPU/memory](https://cloud.google.com/run/pricing),
[SQL instance/storage/backup](https://cloud.google.com/sql/pricing) and
[disk/snapshot/recycle storage](https://cloud.google.com/compute/disks-image-pricing).
The n1 default is documented in [instances create](https://docs.cloud.google.com/sdk/gcloud/reference/compute/instances/create).
[Snapshot retention](https://docs.cloud.google.com/compute/docs/disks/configure-recycle-bin)
and the [SQL final-backup opt-in/default](https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/delete)
remain visible assumptions; recheck them before acquisition. The [read-only policy check](SNAPSHOT-RETENTION-READBACK.json) observed three days; the cost reservation retains seven. Standard Ubuntu
[public-repository Actions compute is free](https://docs.github.com/en/billing/concepts/product-billing/github-actions);
no paid/larger runner is authorized. Existing baseline, publication and client
allowances stay separate. Budget alerts and workflow cancellation are not provider
billing kill switches; API/ownership/cleanup uncertainty triggers escalation and
no additional work. Never infer absence from a successful delete call alone.

No production image copy, private proposal, deployment, VM restart, migration,
local browser/VM start, deadline extension or full DASH-006 acceptance is included.
Production remains under separate scoped running-workload containment; its finding
is open. Cold-host startup/failure/rollback review is still required before a
future production repair. Safari/full patched-dashboard client work remains later
fresh-baseline work, and Windows stays held and required.
