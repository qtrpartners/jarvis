# AWS operations, releases and recovery

P7.3 is complete for the approved synthetic staging scope: all eighteen native
gates were accepted on 2026-12-24 and integrated in [PR #131](https://github.com/qtrpartners/jarvis/pull/131).
The private evidence covers scheduled observations, signed exact-revision
promotion/rollback and isolated restores. The procedures below retain their
qualification requirements. AWS remains experimental. Existing real-market approval, paging
and MFA deferrals are unchanged; no notification delivery is implied by an alarm
configuration or forced alarm state.

## Operating configuration

The explicit operations roots are
`terraform/live/aws/{dev,stage,prod}/operations`. Each has its own fixed state key,
account guard and environment names. Apply only a saved reviewed plan with the
accepted platform outputs. Operations adds private log delivery, a dashboard,
bounded alarms, a dedicated canary identity/definition, a parameter-free notebook
status document, an isolated SQL recovery security group and daily notebook EBS
snapshots with seven retained. Source SQL retains its managed PITR configuration.
No runtime identity gains backup-bucket or database-owner-secret access.
The platform providers ignore only `JarvisNotebookBackup`; the operations root
owns that volume tag, preventing the two states from removing each other's tag.

Use `compose/<role>.aws.yml` with the normal role configuration. It sends events
through the attached host identity into the Terraform-owned private log group;
application containers receive no Docker socket. The reviewed host observer
reports only memory/disk aggregates and fixed Compose service state. Install its
stdlib metric module/catalog alongside it in the exact reviewed host bundle.
Use mode 0600 for environment files and retain the qualified host/image checks.
Airflow wraps task stdout before the container log driver sees it. The control
host observer relays only wrapped `canary_result` events from its fixed scheduler
tail, with bounded reads, exact catalog validation and deduplication. It preserves
the original event timestamp/value and discards all other log content/context.
Unwrapping existing events does not create a missing observation or substitute
for actual canary execution. Relay failure leaves canary delivery unavailable.
The relay sorts the delivery batch by the original timestamps before publishing;
CloudWatch rejects batches that append older task events after new host events.
The AWS metrics service receives `AWS_REGION` and `AWS_DEFAULT_REGION` from
`RP_REGION`, so its Secrets Manager backend can initialize with attached identity
even when an older Airflow binding omits this service.

`jobs.common.metrics` emits CloudWatch embedded metric format only for AWS, with
one bounded catalogue dimension set. Run identifiers, fingerprints, symbols,
queries and credential values are never metric dimensions. EMF can deliver an
observation more than once; counters support operations, while PostgreSQL remains
the accounting authority. See the [AWS EMF specification](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Specification.html).

`scripts.verify_aws_operations` requires actual current datapoints. An empty API
success, partial/truncated result, stale sample or future timestamp cannot qualify
delivery. Native acceptance separately records dashboard/alarms and observed
failure, missing-data and recovery transitions. Dashboard configuration alone is
not an ingestion receipt.

## Scheduled synthetic checks

`aws_synthetic_canaries` starts paused, runs every 15 minutes when approved, permits
one active run, never retries a submission automatically and pauses after its first
failed run. The fixed small synthetic worker has a 90-second execution deadline
and an isolated IAM role. It can access only its owned scratch prefix and public
test-sentinel secret, with no business database profile or market-data grant.
The observer correlates actual Batch completion with a private CloudWatch receipt,
then checks the notebook through the fixed SSM document. The document accepts no
caller command parameters and emits only readiness, not tokens or notebook rows.

Failure alarms evaluate actual zero results. Missing alarms use `SampleCount`
across seven five-minute periods, so a reported failure is distinguished from an
absent observation, including a never-created series. Record real detection and
recovery timings; do not substitute `SetAlarmState` for a missing-data exercise.
Notification actions default off with no destination. Paging stays unqualified
until an approved destination receives a correlated delivery/acknowledgement test.

After failure, inspect the owned native job and retained receipt, restore the
reviewed sentinel/configuration if needed, verify a successful manual run, then
explicitly rearm the schedule. Drain only owned jobs. Do not restart a paused
canary automatically while cleanup or its submitted job is unresolved.

## Release and rollback ownership

Terraform owns Batch registration. `batch_job_definition` exports its exact
account/region/revision ARN; rendering passes `RP_BATCH_JOB_DEFINITION` to Airflow.
Dispatch rejects a family name or mutable latest lookup. Deployment verifies the
selected revision and immutable image instead of registering a competing revision.
Accepted older revisions remain active for reviewed rollback.

`ctl.aws_release.Coordinator` holds an S3 conditional lease across **both** platform
and operations Terraform work and application deployment. Acceptance binds both
encrypted state versions/hashes, the exact business/canary revisions, one signed
image digest and all three observed host configuration fingerprints. State or
definition drift, missing host proof, a competing lease and a stale parent release
fail closed. Immutable receipts precede a compare-and-swap active pointer.
An interrupted lease never expires or steals itself: stop/recover its exact owner
and use its recorded ETag for conditional release. See
[S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html).

An unhandled deployment or verification error retains the lease. Recover or stop
the exact owned operation and verify source protection before conditionally
releasing it; a failed deployment cannot silently unlock a competing operator.

The protected AWS publication workflow accepts `standard`, `baseline` or
`candidate`. Qualification variants change only an OCI label; each digest still
requires its own clean build, role smoke tests, vulnerability scan, signature and
provenance. This permits real image promotion/rollback without unrelated runtime
changes. Require passing exact-source and resulting-main CI before publication.

The manual `aws_release_qualification` DAG runs a normal small-class probe through
the exact selected definition. It acquires the PostgreSQL admission reservation,
writes/reads only owned synthetic scratch output, verifies its marker, emits
bounded metrics and retains the whole charge on success or failure. Native proof
must inspect actual definition/image/configuration, logs/output and ledger rows.
Time promotion and rollback, verify schema compatibility without an unreviewed
migration and prove a newer unselected family revision cannot replace the pin.

## Isolated recovery

`scripts.aws_recovery_drill` supplies bounded, probe-owned recovery primitives.
The operator uses the exact reviewed source, configuration and approval window;
no live source is a restore target. Require these independent receipts:

- Metadata PITR: select the actual managed automated-backup restore window,
  restore into a uniquely named private instance with the original CA/TLS
  parameters and isolated security group, and verify the current schema and six
  exact accepted histories through `verify-full` TLS. Source credentials/routing
  are unchanged. Record restore point, observed RPO and end-to-end RTO.
- Admission PITR: compare all reservation/scope fingerprints and complete charged
  aggregates by original UTC day, including failed and unfinished attempts.
  Reconcile the exact owned native job inventory. Never restart jobs, refund
  charges, reset quotas or carry yesterday's usage into today's budget.
- Object recovery: create and overwrite only the unique synthetic key, retrieve
  its exact original version, restore with a conditional write and compare bytes.
- State recovery: copy the exact accepted KMS-encrypted state version to an
  isolated protected key and verify bytes, lineage and serial. Never write the
  active state key. State contents stay private and out of receipts/logs.
- Notebook recovery: observe the actual scheduled DLM snapshot and separately
  restore an owned encrypted notebook snapshot. Mount the restored volume read
  only on an isolated qualified host and verify a fsynced workspace canary.
  EFS requires its own actual shared-storage/restore qualification when deployed;
  EBS evidence does not qualify EFS.

For PostgreSQL, omit `ManageMasterUserPassword` from the PITR request: the
[restore API supports that parameter only for Oracle](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_RestoreDBInstanceToPointInTime.html).
After restoration, verify the clone's exact identity, ownership tags, private
network, encryption and deletion protection. Before connecting, enable managed
credentials on that clone using
[`ModifyDBInstance`](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_ModifyDBInstance.html),
with no supplied password. This is a new change and must occur before the approved
change cutoff. Wait within the same two-hour end-to-end RTO for the clone to be
available and its distinct managed secret to be active, then repeat isolation
checks before SQL validation. Reject any clone that references the source master
secret. An ambiguous request error retains cleanup intent and never triggers an
automatic retry. Source credentials remain unchanged.

Cleanup verifies exact probe tags, source exclusions and detached state before
removal. Interrupted creation is discovered by exact names/tags, never by retrying
a create blindly. Override protection only on owned temporary SQL/compute, keep
source SQL/host protection, and wait for actual deletion. Retain protected backup
evidence and source history. Check source health, zero-change plans, state locks
and ownership again after cleanup. A failed or incomplete cleanup stays open.

The DLM role trusts only its service in the reviewed account/region. Its policy
targets the tagged notebook volume; application roles cannot assume it. See
[AWS DLM service-role guidance](https://docs.aws.amazon.com/ebs/latest/userguide/service-role.html).

## Acceptance and cost record

Native work needs its own exact reviewed window, rollback/cleanup scope, named
operator/delegation and cost ceiling. Record selected source/image/configuration,
observed metrics and alarm transitions, two scheduled canary cycles, lease/race
negatives, promotion/timed rollback, isolated restores, actual cleanup and protected
idempotent state. Billing estimates remain provisional until provider attribution
is complete. Retained alarms with empty actions prove no paging delivery. Bounded
staging evidence does not imply continuous availability, production maturity or
closure of the separate Phase 6 operating review.
