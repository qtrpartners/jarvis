# Operational runbooks

P6.5 is documentation-complete locally. These procedures describe the GCP-first
operating contract; they do not execute recovery, grant access, establish staffed
on-call coverage or prove production recovery times. AWS/Azure use the same
incident discipline but require their own qualified commands and restore paths.
P6.6 [failure drills](failure-drills.md) provide isolated local exercises and the
remaining live qualification matrix. Critical paging selection and live routing
tests remain deferred at the user's request. A configured dashboard, a passing
local test or an unattended email is not an acknowledgement.

## Start an incident

The first responder opens a private [incident record](incident-record.md), accepts
ownership and records environment, UTC detection/service-loss times, affected
streams, symptoms and evidence references. Confirm the actual project, host,
region, database and immutable image/configuration before any mutation. Use
read-only inspection first. The `platform_on_call` role is filled by a named
operator in the operating/change record, not an assumed staffed rotation. If
unavailable, escalate to `platform_owner` / the release manager (`joshuamyers22`
or an explicitly accepted delegate). Assign a recovery operator and data owner
when their boundaries are affected. Record handoffs with explicit acceptance.

Critical signals require acknowledgement/ownership within ten minutes of the
first critical signal; escalate to the platform owner and named backup at that
bound, earlier if no responder is available. Record actual receipt separately
from acknowledgement. While paging is unbound, use the existing agreed human
contact path and manual observation; delivery remains unqualified. Declare the
coverage gap and do not manufacture acknowledgement evidence.

Freeze discretionary changes to the affected path for exhausted budgets,
zero-budget breaches or unknown coverage. At 50% budget use, permit reliability
work only. Track each objective/stream independently under the
[service-objective policy](service-objectives.md). A missed deadline remains a
miss even if service later recovers. Reassess scope after each intervention;
record the next update time, owner and rollback decision before proceeding.
Incident/security fixes follow [release policy](release-policy.md) and existing
protected production approvals. This document grants no emergency bypass.

Market inputs, raw or derived, must come from approved cloud/local database
connections. An outage does not authorize vendor fallback, object-file inputs,
checkpoint skipping, bypassing contract/audit checks or changing historical pins.
Keep driver payloads, market rows, credentials and private endpoints out of
shared logs, public issues and PRs. Store controlled evidence privately; link
identifiers and sanitized counts/timestamps only. Do not collect sampling or
prospective-evaluation stores as incident evidence.

Read-only local/operator checks (select the approved environment configuration
first; these are not cloud recovery commands):

```sh
uv run --frozen ctl config check
uv run --frozen ctl status all
uv run --frozen ctl doctor all
uv run --frozen ctl logs control --service scheduler --lines 100 --no-follow
uv run --frozen ctl logs feed --service feed --lines 100 --no-follow
```

`doctor` performs bounded active checks; inspect private output before sharing.
Use [IAP access](operations.md#access) for GCP host inspection, keeping loopback
binds and existing identity boundaries. Avoid unbounded log streams during triage.
Do not print runtime env/secret contents. Host helpers below run on the affected
GCP VM, through the approved operator session.

## Routing index

Each catalog alert enters here; the table routes its concrete response. Warning
and critical recipients retain the [P6.3 routing contract](dashboards-alerts.md).

| Signals / condition | Procedure | Responsible role |
| --- | --- | --- |
| `control_failed`, `scheduler_stale`, `missing_control`, `missing_host_control` | [Scheduler or control down](#scheduler-or-control-down) | platform_on_call |
| `host_failed`, `container_failed`, `missing_host_feed` | [Host rebuild](#host-rebuild) for host loss; [control](#scheduler-or-control-down) or [consumer recovery](#consumer-gap-and-checkpoint-recovery) by affected role | platform_on_call |
| Metadata connection errors, SQL pressure or failed metadata backup | [Metadata database unavailable](#metadata-database-unavailable), [capacity and backups](#capacity-backups-and-operating-evidence) | platform_on_call, recovery_operator |
| `job_failed`, `worker_timeout`, `queue_old` | [Failed or stuck batch](#failed-or-stuck-batch) | platform_on_call |
| `publication_failed`, late/missing partition | [Missing or invalid partition](#missing-or-invalid-partition) | data_product_owner |
| `feed_disconnected`, `feed_lagged`, `feed_pending`, `feed_lag_unknown`; `missing_feed` / `missing_host_feed` | [Market database outage](#market-database-outage) | platform_on_call, source owner |
| `feed_gap`, quarantine, source epoch or receipt conflict | [Consumer gap and checkpoint recovery](#consumer-gap-and-checkpoint-recovery) | platform_on_call, source owner |
| Access denied to object/log/database/audit resources | [Permission regression](#permission-regression) | platform_on_call, resource owner |
| Credential expiry, authentication failure or suspected exposure | [Credential rotation](#credential-rotation) | secret/source owner, release_owner |
| Quota exceeded, admission rejection, budget or storage growth | [Quota and cost](#quota-and-cost) | platform_owner, research_owner |
| Digest/config drift or failed release | [Rollback](#rollback) | release_owner |
| `slo_unknown`, `slo_budget_half`, `slo_budget_exhausted`, `slo_guardrail_breach` | [Budget and integrity response](#budget-and-integrity-response) | objective owner below |
| `collector_failed`, `metric_rejected`, `missing_evidence_observer`; `ops_unknown`, `ops_warning`, `ops_critical` | [Capacity, backups and operating evidence](#capacity-backups-and-operating-evidence) | platform_on_call |
| `canary_failed`, any missing synthetic check | [Synthetic canary failures](#synthetic-canary-failures) | platform_on_call |

All 14 service objectives retain their existing thresholds/streams and owners:

| Objective | Accountable role | Response / acceptance |
| --- | --- | --- |
| `scheduled_freshness` | data_product_owner | [Missing partition](#missing-or-invalid-partition); validate each expected release |
| `scheduled_completion` | platform_on_call | [Failed/stuck batch](#failed-or-stuck-batch); six-hour bound from timetable release |
| `publication_integrity` | data_product_owner | [Budget/integrity](#budget-and-integrity-response); zero false success claims |
| `feed_freshness` | platform_on_call | [Market outage](#market-database-outage); 120-second publication-to-commit threshold |
| `feed_detection` | platform_on_call | [Market outage](#market-database-outage); 120-second failure-to-detection bound |
| `feed_gap_recovery` | platform_on_call | [Consumer gap](#consumer-gap-and-checkpoint-recovery); 1,800 seconds, report pauses separately |
| `control_availability` | platform_on_call | [Scheduler/control](#scheduler-or-control-down); private composite probe, not just API response |
| `metadata_recovery` | recovery_operator | [Metadata restore](#metadata-restore); 7,200-second incident-to-validated-cutover bound |
| `metadata_rpo` | recovery_operator | [Metadata restore](#metadata-restore); no more than 300 seconds acknowledged metadata loss |
| `published_data_recovery` | recovery_operator | [Published artifacts](#published-artifact-restore); 7,200 seconds and zero acknowledged publication loss |
| `rollback_recovery` | release_owner | [Rollback](#rollback); 900 seconds from authorization through validation |
| `critical_alert_acknowledgement` | platform_on_call | [Incident start](#start-an-incident); 600 seconds from first critical signal |
| `research_provenance` | research_owner | [Budget/integrity](#budget-and-integrity-response); every designated success resolves its immutable inputs/outputs |
| `remote_compute_attribution` | research_owner | [Quota/cost](#quota-and-cost); actor/project/environment/class before admission |

## Scheduler or control down

**Detect and diagnose.** Record the last good scheduler heartbeat, metadata/API
probe, host observation and queue age. Distinguish missing metrics from known
failure. On the control host inspect:

```sh
sudo systemctl status jarvis-compose@control.service --no-pager
sudo journalctl -u jarvis-compose@control.service --since=-30m --no-pager -n 200
sudo /usr/local/sbin/jarvis-compose health control
sudo /usr/local/sbin/jarvis-compose image-reference control
```

Check metadata connectivity, schema/pending migration, VM/disk pressure and
recent image/configuration changes. A deliberate migration stop must finish
with the exact migrated candidate, not the prior image.

**Recover.** Correct the identified dependency/configuration fault or follow
[rollback](#rollback) for a compatible release. Once the root cause is corrected,
a named operator may reset an exhausted systemd start budget and start the unit
using [service supervision](service-supervision.md). Systemd remains the lifecycle
owner; do not run a competing Compose project or repeatedly reset a crash loop.
A lost host follows [host rebuild](#host-rebuild). Stop if schema compatibility,
active migration ownership or the intended digest cannot be established.

**Close.** Require fresh scheduler heartbeat and private API/metadata probe,
healthy role JSON, retrievable remote logs, a progressing queued task and a
validated synthetic run where configured. Reconcile missed timetable releases
and already-running remote executions before unpausing work. Preserve boot/unit
IDs, digest/config references, outage interval and affected budget counts.

## Metadata database unavailable

**Detect and diagnose.** The metadata instance is separate from market sources
and admission/audit stores. Identify which connection failed before acting.
Inspect private Cloud SQL status, current operation, maintenance/failover state,
connections, CPU/memory/disk, backup status and recent rotation/migration. Use the
read-only [Cloud SQL inspections](cloud-sql.md#apply-and-verify); retain metadata,
not connection URLs or query text containing private data.

**Recover.** Limit new scheduling/dispatch while metadata state is uncertain;
existing remote jobs may keep running. For connectivity or credential failures,
repair the exact approved endpoint/TLS/identity/reference. For transient HA
failover, observe completion and reconnect within the incident deadline. A named
DB operator decides whether native failover is appropriate; do not launch repeated
failovers or alter public networking to regain access. Corruption, unrecoverable
loss or incompatible migration requires [metadata restore](#metadata-restore).

**Stop and close.** Keep control stopped on divergent/unknown schema or failed
restore validation. Close only after database checks, scheduler/API, remote logs
and controlled scheduling pass; reconcile live provider executions against
Airflow before retries. Measure metadata loss and full recovery time separately.
A RUNNABLE instance alone does not establish service recovery.

## Failed or stuck batch

**Detect and diagnose.** Record DAG/task/run ID, logical date, provider execution,
resource class, immutable image/configuration and source/input-plan references.
Check remote status/logs, queue age, admission outcome/lease and quota before
retrying. Distinguish a queued execution, a dead worker, a still-running worker
and a completed execution whose Airflow result was lost. Use provider readback;
clearing an Airflow task does not cancel remote compute.

**Recover.** Pause the affected DAG/manual submissions. If cancellation is needed,
the execution owner uses the provider's cancellation operation for the exact
execution, waits for terminal state and confirms no writer remains. Preserve
partial output/receipts and follow [backfill recovery](backfills.md) before a
retry. Admission leases and billed budget follow [resource classes](resource-classes.md);
never delete ledger rows or release a lease to manufacture capacity. Change class,
timeout, budget or source plan only through reviewed configuration.

**Stop and close.** Stop on concurrent writers, unresolved live execution,
missing retained inputs or invalid output evidence. A forced rerun needs approved
single-writer recovery; process exit zero alone is insufficient. Close with one
validated partition/result, correct provider terminal status, reconciled admission
state, downstream verification and no orphaned billable execution. Record whether
the six-hour release-to-completion bound was missed.

## Missing or invalid partition

**Detect and diagnose.** The data product owner records the expected timetable
release, logical date, publication deadline and downstream impact. Inspect upstream
DAG/provider state, source database publication manifest, contract version,
row counts/checksum, quarantine error codes and pinned inputs. Data grace periods
follow [P6.1](service-objectives.md); they do not move with a delayed task start.

**Recover.** Pause affected downstream publication. Repair the source through its
owner, or restore access to the approved retained database snapshot. Use
[contract validation](data-contracts.md), [derived replay](derived-jobs.md) and
[backfill recovery](backfills.md) for a bounded date range with one writer. Identify
and rebuild every affected downstream partition from the corrected database
publication; an object export is never a replacement source for derived jobs.
Preserve old immutable archives and the rejected candidate/quarantine reference.

**Stop and close.** Stop if source completeness, known-at cutoff, units/calendar,
provenance or a required snapshot cannot be proven. Do not create `_SUCCESS`,
edit a manifest/hash, drop bad rows or choose a newer snapshot to hide failure.
Close with complete contract/read receipts, validated output manifests and
required downstream reads. Record the original deadline miss even after repair.

## Market database outage

**Detect and diagnose.** Check the approved source endpoint, DNS/TLS/CA, source
read role, secret provider/location, connectivity and source-owner status. Identify
whether the source, state store, admission store or audit sink is unavailable.
Compare committed checkpoint/frontier, last successful poll, backlog, oldest
pending publication and retention horizon. Missing availability timestamps mean
lag is unobservable; they do not mean zero lag.

**Recover.** Engage the source owner immediately and agree a recovery estimate
before retained history is lost. The feed retries transient source failures within
its configured retry/restart budgets. Repair connectivity or credentials in the
same approved profile. For contract/state failures use the gap procedure instead
of restart loops. Pause affected scheduled/analysis publication if complete input
or audit receipts cannot be obtained. Do not substitute a vendor URL, local market
file or unapproved replica/profile. A reviewed alternate database source still
requires matching retained identities/contracts and owner approval.

**Stop and close.** Escalate when detection exceeds 120 seconds or retention
headroom threatens recovery. If history expires, enter checkpoint recovery. Close
with a fresh successful poll, stable epoch/frontier, validated committed progress,
backlog recovered, source timestamp coverage where available, and downstream
freshness restored. Preserve outage/detection/recovery timestamps separately;
source-owner downtime still counts against end-to-end objectives.

## Consumer gap and checkpoint recovery

**Detect and contain.** Stop the affected consumer via its lifecycle owner on
contract/gap failure. Preserve checkpoint/frontier/epoch, fingerprint, failed-range
receipt, quarantine reference and source retention limits. Quarantine may contain
market data and stays private. Determine whether the sealed source changed,
retention expired, a duplicate/conflicting version appeared or state is damaged.

**Recover.** The source owner may repair an unconsumed range only under the source
contract. Otherwise restore a consistent snapshot of **all** consumer state tables
and matching retained source history, or build a fresh reviewed consumer by full
replay from sequence 1. Current baseline/snapshot import is not implemented; a
fresh consumer cannot start on a truncated log. Restore source and state identities
as a matched set under [incremental consumption](incremental-consumption.md).
A fingerprint/epoch/schema change requires reviewed migration/rebuild, not manual
checkpoint edits. Serialize old and new consumers; keep the old state isolated.

**Stop and close.** Stop if matching history is absent, source identity is ambiguous,
a receipt conflicts or reconciliation cannot prove continuity. Never advance/rewind
a checkpoint manually, clear quarantine or delete receipts to regain health.
Validate replayed materialized state, receipt continuity, crash-safe restart and
checkpoint resumption before switching to one active consumer. Record applied,
duplicate and rejected counts without market rows. Measure the 30-minute recovery
bound and separately report pauses/end-to-end outage; missed/unfinished recovery
is a failed event. Arrange source/state backups explicitly: metadata PITR does
not back up an external source or a separate state database.

## Permission regression

**Diagnose.** Identify exact principal, resource, operation and denial time from
private audit metadata. Compare desired IAM/database grants, TLS/network policy
and recent changes. Distinguish expected denials (notebook file-market access,
backup access, cross-role secrets) from a regression. Include the analysis audit
writer and required log-view access in diagnosis.

**Recover.** The resource owner reviews the narrow missing permission or restores
the last approved grant/configuration through its normal infrastructure/database
change path. Do not grant project-wide admin, reuse an operator's credentials,
open public egress, disable TLS or switch to market files. Keep protected operations
paused while access is uncertain. See [identity](gcp-identity.md),
[data access](gcp-data-access.md) and [analysis boundaries](analysis-access.md).

**Close.** Test the affected operation with its real workload identity and a scoped
synthetic fixture/approved read, then confirm the prohibited cross-role operation
still fails. Verify health, log retrieval and database/audit receipts. Preserve the
reviewed diff and sanitized audit reference. A successful Terraform apply alone
is not effective-permission evidence.

## Credential rotation

**Triage.** Distinguish planned expiry, failed rotation and suspected exposure.
Engage the secret/source owner; exposed credentials follow [SECURITY.md](../SECURITY.md)
and [release-policy deadlines](release-policy.md) immediately. Record identifiers
and version numbers only. Database profiles choose their own secret provider and
location independently of the compute cloud; legacy vendor-header references are
not market-data recovery credentials.

**Rotate.** For a database reader/state/admission/audit account, use the source
owner's supported overlap/cutover procedure: issue the new least-privilege
credential, write a new secret version securely, update the approved reference
where pinned and restart/reconnect only its consumers. Verify actual new-version
use under attached identity before disabling the old version. Suspected compromise
may require immediate revocation and isolation rather than overlap. Use
[runtime secrets](runtime-secrets.md) and [database access](data-access.md) for
transport/format; never pass values through overlays, CLI arguments or logs.

Metadata database password and connection-secret generations must move together.
Fernet rotation requires a tested multi-key re-encryption sequence; merely
replacing the key loses encrypted metadata. Control JWT/UI secrets have separate
consumers. The synthetic canary's public sentinel proves only its own secret
boundary, never access to these credentials.

**Stop and close.** Stop if the new identity/secret cannot authenticate, encryption
keys are unavailable or safe overlap/recovery is unproven. Roll back a failed
planned rotation only to a still-valid, uncompromised version. Keep affected
services isolated if neither credential is safe. Close with validated database
reads/writes/audit as appropriate, healthy restarted consumers, denied old
credentials, observed expiry/inventory and a retained rollback disposition.

## Quota and cost

**Diagnose.** Identify project/region/service/quota labels and actual execution
inventory. Distinguish native quota exhaustion, admission concurrency/daily budget,
storage growth and billing alerts. Missing quota limits are unknown headroom;
billing forecasts are delayed and budgets are not spending caps. Inspect actor,
project, environment, class and cost-owner attribution for research allocations.

**Contain and recover.** Pause new optional submissions; the execution owner may
cancel exact unneeded executions and verify terminal state. Preserve required
work and retained data. Wait for legitimate quota/lease expiry or seek a scoped,
reviewed capacity/quota/budget change from the platform owner. Investigate failed
cleanup/lifecycle and backfill growth before deleting anything. Do not clear the
admission ledger, bypass class limits, raise all budgets or delete current data,
archives/backups to make an alert disappear. Missing attribution stops new
research admission until the owner can establish it.

**Close.** Verify real quota headroom and one bounded accepted execution with
proper attribution, no orphaned compute, expected storage/lifecycle policy and
updated cost forecast. Retain approved changes and actual incurred cost. Cloud
quota recovery cannot be inferred from a local admission success.

## Rollback

**Triage.** The release owner records authorization time, current/prior immutable
digests, configuration and schema heads. Freeze concurrent changes and confirm
all affected roles' prior slots agree. Use [transactional rollback](transactional-deployments.md)
and protected [production promotion](production-promotion.md). A same-digest
restart is not rollback evidence.

**Recover.** Inspect `ctl status all` / `ctl doctor all` and the accepted prior
release. After the existing production approval, the reviewed workflow performs
`ctl rollback all --yes` for a compatible schema, verifies health/logs and the
batch scratch probe, and checks digest convergence. If slots disagree, resolve
which role/configuration belongs to the accepted release before any individually
scoped rollback. Host-image rollback uses [host rebuild](#host-rebuild).
The dedicated P6.4 canary definition is Terraform-managed and must be checked
separately; business-job rollback does not roll it back automatically.

**Stop and close.** Stop on unknown/newer/divergent metadata schema. Keep control
stopped and use [metadata restore](#metadata-restore) with the prior image; never
force an older image onto upgraded metadata. Close only after schema, role/batch
digests, effective configuration, private health, remote logs and verified output
converge. Measure authorization-to-validation against 900 seconds; a later success
still records a missed bound. Preserve recovery capacity and migration marker
handling under [database migrations](database-migrations.md).

## Metadata restore

**Authorize and isolate.** The recovery operator and DB owner choose the last
known-good backup/PITR point, record failure time and acknowledged metadata loss,
quiesce control/dispatch and inventory already-running provider executions.
Preserve the original database and logs. Use the existing protected production
change path for a replacement private instance and intended configuration.
The [recovery-drill runner](recovery-drills.md) is restricted to dev/stage and
validates a clone; do not remove its environment guard to perform production
cutover. Production cutover requires an operator-reviewed provider restore plan.

**Restore and validate.** Restore to a new instance at the approved point, keeping
private connectivity, encryption, identity and recovery settings. Validate with
the intended immutable image: migration heads, provider migrations, Airflow DB
check and representative metadata consistency. Check that restored connection
records remain decryptable with retained Fernet keys. Record the durable restore
point and actual acknowledged loss against the 300-second RPO; a requested PITR
timestamp alone is insufficient to establish acknowledged-loss recovery.

**Cut over.** After validation and approval, update the database connection secret
and desired configuration through [runtime secrets](runtime-secrets.md) and the
migration-recovery procedure. Handle the pending migration marker only after
proving compatibility with the chosen image. Activate one control plane, reconcile
remote execution IDs with restored task state, and resume a bounded scheduling
check before opening normal dispatch. Do not requeue possibly completed jobs
without the single-writer/publication checks.

**Abort and close.** On failed validation or unsafe loss, leave writes stopped,
retain both instances and escalate; do not point services back to a corrupt or
schema-incompatible source. Returning to the original database is safe only after
its state and compatibility are proven and divergent writes are reconciled.
Close after scheduler/API, logs, schema and controlled scheduling pass, then
resume guarded dispatch. Measure service-loss-to-validated-cutover against
7,200 seconds, including approvals/secret updates, rather than clone time alone.
Retain original recovery points until the recovery owner approves disposal.

## Published artifact restore

**Contain.** The data owner stops affected writers/readers, inventories acknowledged
partition/artifact references, object generations and manifests, and identifies
the last good retained content. Preserve corrupt versions and quarantine references.
This covers publications and research outputs; upstream market databases require
separate owner-led restore and retained-snapshot validation.

**Restore.** Under a scoped recovery identity, copy the exact retained generation
to an isolated recovery prefix, verify bytes/checksum, manifest, code/image and
input database snapshot references, then review the promotion plan. Restore the
intended published object with a destination-generation precondition so a concurrent
writer cannot be overwritten. Recover all manifest/artifact dependencies as one
consistent publication; marker-only recovery is invalid. A reconstructed output
must use the approved retained database inputs and pass the normal publication
contract. Object copies cannot become source market-data inputs.

**Stop and close.** Stop on missing generations/inputs, conflicting writes or hash
mismatch; record any unrecoverable acknowledged publication as a zero-loss breach.
Validate the complete acknowledged inventory and required downstream/analysis
reads before restoring access. Record detection-to-recovery against 7,200 seconds
and confirm zero acknowledged publication loss, not just one recovered canary.
Retain old generations and staging copies through review. See
[storage policy](storage-classes.md), [research recovery](research-workflow.md) and
[isolated object drill](recovery-drills.md).

## Terraform state restore

**Contain and select.** The infrastructure owner stops all applies/imports/state
writers for the exact backend bucket and environment prefix, identifies any
in-flight operation/lock owner, and preserves the current object generation and
known-good historical generation privately. State is sensitive; do not place it
in incident logs or public artifacts. Do not force-unlock an active operation.

**Restore.** Follow the [bootstrap recovery boundary](../terraform/bootstrap/gcp/README.md#retention-and-recovery).
Read/validate the selected state in isolation: lineage, serial, Terraform version,
resource inventory and matching environment. Compare with actual cloud resources
and change records; older serial alone does not mean correct desired state.
After explicit recovery review and confirmed writer quiescence, the authorized
backend owner restores the selected generation using a destination-generation
precondition. The staging drill identity cannot write the live state object and
must not receive production access for convenience.

**Stop and close.** Stop if lineage differs, concurrent writers remain, the current
generation changes or actual resources cannot be reconciled. Do not use forced
state push to suppress these conflicts. Initialize the correct backend and review
a non-applying refresh/plan privately; it must account for resources created since
the restore point without unexpected deletion/replacement. Reconcile/import only
reviewed exact resources. Resume one writer after approval and preserve the old
state generations. There is no separately validated state RTO; report actual
elapsed time and resulting service impact.

## Notebook restore

**Contain and select.** The research owner stops Jupyter and confirms no other
writer, records private source commit, file manifest, data-disk identity/UUID and
last known-good snapshot/recovery point. An intentionally stopped notebook is
not a control-availability incident. Never let a missing data mount fall back to
the boot disk.

**Restore.** Follow [notebook replacement and restore](notebooks.md#replacement-and-restore):
restore to a new disk, validate it on an isolated private host and reconcile the
Terraform attachment through reviewed import/replacement. Verify the ext4 UUID
marker, ownership, mount options, recorded acceptance file/hash and research-file
manifest before starting Jupyter. Keep the original disk/snapshot. Host loss with
an intact data disk follows [host rebuild](#host-rebuild) and reattaches that disk.
AWS EFS recovery needs its separately qualified AWS Backup restore/new filesystem
and access-point path; Azure/local volume mode has no production restore claim.

**Abort and close.** Stop on UUID/source/hash mismatch, active writers, missing
snapshot or absent mount. Do not format an existing disk or copy live notebook
files over another active workspace. Close only after mount verification,
`ctl status notebook`, `ctl doctor notebook`, private tunnel access and representative
file/source validation. Record elapsed recovery and actual data loss; Git source
recovery alone does not restore uncommitted notebook files or generated results.
Do not invent a notebook RPO/RTO outside its approved recovery contract.

## Host rebuild

**Recover.** The platform owner records the exact previous host-image self-link,
application digest/configuration and durable mounts. Use the immutable
[host-image replacement procedure](host-images.md), one role at a time. Preserve
source disks/snapshots and stop old writers before activating a replacement.
Control needs the compatible metadata database; feed needs its complete durable
state and matching source history; notebook needs its independent data disk.
Do not patch host packages over SSH, rebuild using a floating image family or
start a second consumer/control plane to diagnose the first.

**Abort and close.** Stop when the host image, durable store or identity cannot be
verified. Revert the desired host-image self-link through a reviewed plan if the
replacement fails, retaining disks and schema compatibility. Close after mount,
role health, workload identity, remote logs, active application digest and
role-specific state/freshness checks pass. A healthy VM does not prove recovered
metadata, feed state or notebook files.

## Capacity, backups and operating evidence

**Diagnose and act.** SQL pressure uses actual connection/storage/CPU observations;
engage the DB owner before quota/capacity changes. Backup failure requires the
latest operation and last completed success, not an empty inventory interpreted
as success. Failed latest backup or age >48 hours is critical; >26 hours warns.
Find IAM, storage, maintenance or capacity faults, obtain a new successful backup
and validate restorability using a scoped staging restore. Preserve the failed
operation. Defer discretionary changes without usable recovery capacity.

Missing/stale operational evidence is unknown. Restore the approved collection
workflow and real source observations under [P6.3](dashboards-alerts.md); do not
refresh timestamps or set severity to zero by hand. For collectors inspect host
timer/Ops Agent, descriptor/filter scope and private source access. Verify actual
ingestion, not merely process startup. Rejected metric labels require a reviewed
catalog/emitter fix, not unbounded labels.

Dependency age warnings lead to a reviewed update under [release policy](release-policy.md);
overdue critical findings follow immediate security deadlines even when the
monthly review is current. Deployment drift leads to [rollback](#rollback) or an
approved roll-forward after comparing like image identities and configuration
hashes. Credential checks lead to [rotation](#credential-rotation).

**Close.** Require fresh authoritative facts for each affected check, the corrected
condition and delivered bounded metrics. A successful backup list or a revised
review timestamp cannot substitute for missing restore/security evidence.
Document unresolved coverage and keep release restrictions where required.

## Synthetic canary failures

**Diagnose and recover.** Follow [P6.4 activation and checks](synthetic-canaries.md).
Identify the failed/absent check, DAG pause state, current UUID's execution/object/
receipt, worker image and notebook forward. The test secret and scratch prefix
have separate grants; a passing canary does not prove production source-secret
access. Fix exact resource access or the provisioned loopback forward; do not
open public Jupyter or add privileged credentials to the canary worker.

**Close.** Validate a fresh scheduled run with all five checks and real result
metric ingestion. Confirm synthetic object cleanup and terminal remote compute.
For planned stopped notebooks/maintenance, record the intended warning disposition
and end time. Do not manufacture success by disabling a check or using an old
receipt. Missing-series warnings after 35 minutes are observation thresholds,
not guarantees of timely notification; live routing remains separately deferred.

## Budget and integrity response

**Budget.** The objective owner reviews the exact 30-day per-stream report and
missing/unknown obligations. At 50% restrict the affected path to reliability
changes; at exhaustion/unknown coverage stop discretionary changes and name a
repair owner. Route the underlying fault above. Count bad/unknown observations
without transferring budget between streams or rounding fractional allowances.

**Integrity.** A false publication success, unresolvable research provenance or
missing compute attribution is a zero-budget incident. Isolate the suspect
publication/result or stop further unattributed allocation, preserve immutable
receipts/manifests and identify affected consumers. The data/research owner
revalidates retained database pins, code/image/lock, parameters/seeds, output
hashes and required audit/attribution receipts using [research workflow](research-workflow.md),
[data contracts](data-contracts.md) and [resource classes](resource-classes.md).
Never repair provenance by inventing a missing receipt, relabeling a newer input
as the original or editing immutable history.

**Close.** Require validated replacement/recovered results or an explicit retained
failure disposition, downstream impact review, corrected access/admission guards
and complete current budget evidence. Resuming discretionary releases requires
owner approval and the policy's minimum 24 healthy hours after correction; elapsed
time alone cannot cure a zero-budget breach. Record any exception under the
service-objective/release policy, including owner, expiry and scope.

## Operating review handoff

Carry incidents, misses, unknowns and recovery follow-up into the
[P6.7 cadence](operating-cadence.md) and [private review record](operating-review-record.md).
A scheduled review never delays tighter acknowledgement/security deadlines.
Unassigned review ownership or incomplete evidence stays pending/overdue; do not
turn an untested route or a local drill into production acceptance.

## Close and hand off

The incident owner confirms recovery against the applicable section and records
UTC timings, actual/unknown loss, deadline misses, validated image/configuration,
remaining blind spots, temporary resource/permission disposition and the next
owner/update time. Recovery acceptance includes effective IAM, schema/mount/data
checks, remote logs and required reads, not just container health. Re-enable
paused work gradually with one writer and reconcile missing releases. Retain
recovery points until their owner approves cleanup. Never delete the only good
copy to close a ticket.

Complete the private [incident record](incident-record.md), link approved changes
and controlled evidence, and assign follow-up actions with deadlines. Retain
operational/release evidence for at least 90 days and longer where release,
recovery or data-retention policy requires. Link live drill evidence when it
exists; document untested production steps and unresolved service impact honestly.
P6.5 adds procedures; it performs no destructive drill, production restore,
notification or provider-parity qualification.
