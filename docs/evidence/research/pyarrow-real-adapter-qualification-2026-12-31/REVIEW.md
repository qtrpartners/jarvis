# Real cloud adapter and independent-supervisor qualification lease

**Prepared, unapproved and unstarted — December31 UTC.**

[Draft PR174](https://github.com/qtrpartners/jarvis/pull/174), stacked on PR173,
implements real Google REST operations, immutable GCS intents, one native IAP
entry per fresh role and a supervisor on its own GCE VM/metadata credential.
The frozen source is `9fa9d823fdcbf125386b1734e305a238676806d6`. [All50 CI checks pass](CI-RESULT.json);
[164 source regressions and36 lease/bootstrap tests pass](VALIDATION.json), plus
Ruff. The local worker is actually SIGKILLed and supervised by a separate process,
but its provider is a loopback fixture and its policy clock accelerated. No live
GCP claim follows from that test. [Source scope and limitations](https://github.com/qtrpartners/jarvis/blob/9fa9d823fdcbf125386b1734e305a238676806d6/docs/maintenance-cloud-adapter-qualification.md).

## Requested owner decision

Approve exactly one isolated phase, temporary scoped IAM, guest package installation,
manual delegation/shortened notice and ceiling **USD8.50→USD10.00**, with a **USD1.50
phase cap**. Previous starts are consumed. [The private plan hash and all20 frozen
asset hashes](BUNDLE-INDEX.json) bind the exact local scope and bundle; approval
is absent and every authority field in the private template remains false.
The private plan is available on the operator Mac at
`/Users/josh/jarvis-maintenance-adapter-qualification-20261231/plan-private.json`.
No unknown future IDs are preapproved independently: the grant permits only the
closed derivation from these exact new names and positive provider readbacks.

Start **23:00Z December31–02:00Z January1** (6–9p.m. Indianapolis December31).
Provision within20minutes of the immutable phase begin. Roles have absolute
STOP at begin+3,600seconds, watcher DELETE at begin+5,400seconds. Finish cleanup
and independent observation within90minutes and by **03:30Z January1**
(10:30p.m. Indianapolis December31). No deadline refresh/replacement run.

| Resource/action | Exact bound |
| --- | --- |
| Fresh private VMs | four n1-standard-1, clean Debian;3roles30GiB each, independent watcher20GiB;110GiB total |
| Starts and entry | seven VM starts:four initial boots plus3adapter starts;one one-hour task key registration and3strict native authentications |
| Cloud Run | one new private job;one120-second1CPU/512MiB task;retries0;one submission;dedicated probe account;no VPC, volumes, secrets or production config |
| Independent supervisor | its own VM ID and metadata credential;no operator key, PID/session or SSH dependency |
| Fault | one SIGKILL of only the task worker after durable submission receipt;no worker restart |
| Additional new objects | three service accounts, four custom roles, one private state/evidence bucket;no service-account keys |
| Cost | USD1.211232940 new worst case;USD9.6427833450 total, retaining every earlier reservation;no credits/free tier/reclaimed reservation |

[Full cost model](COST-MODEL.json), [public plan](PUBLIC-PLAN.json),
[manual guarded procedure](MANUAL-RUNBOOK.md) and [pure authorization/rendering
implementation](lease_policy.py). The model is a conservative reservation rather
than a final bill or automatic billing cutoff. Current N1 quote isUSD0.04749975/hour;
USD0.10/hour per VM is reserved. No paid larger-runner action is included.

## IAM boundary requiring explicit approval

Every new member has a03:30Z January1 expiry. Fresh version3 policies and etags
preserve concurrent/unrelated bindings. No broad IAM fallback is permitted.

| Principal | Permission scope |
| --- | --- |
| New host account | Artifact Registry reader on the existing research repository;this permits reading that repository, not only the pinned image |
| New watcher account | custom VM get/stop on only3new role VMs;disk get on only their3new boots |
| New watcher account | compute zone-operation get/list and Cloud Run operation get at project level;this permits project operation-metadata reads, while frozen code selects the task namespace |
| New watcher account | job get/run and execution cancel/get/list on only the new job;this also permits running that job, though the frozen watcher never submits |
| New watcher account | objectCreator/objectViewer on only the new private bucket |
| New probe account | no project API roles;only identity for the new bounded job |

Thus the existing **project and repository IAM policies** receive only the two
new expiring principals above. Original VM/disk/job IAM is unchanged. Cleanup
removes only task bindings with current etags, deletes service accounts and custom
roles, and records their provider soft-deleted/inactive state honestly.
The current [execution guide](https://docs.cloud.google.com/run/docs/execute/jobs#cancel_job_execution) specifies run.executions.cancel, whereas the older [REST method page](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions/cancel) lists run.jobs.run. Read-only actual role definitions contain both; the job-only grant includes both and no original-job permission.

[custom-role deletion/retention and etag](https://docs.cloud.google.com/iam/docs/reference/rest/v1/projects.roles/delete).

## Passing criteria and failure handling

Fresh [GET-only preparation](PREPARATION.json) confirms all17 proposed resource
names absent, original stopped/protected identities/attachments/network/tag/metadata
unchanged, same idle original batch, full quota, primary POSIX identity and task
key unregistered, plus50/50 exact-head CI. Repeat admission reads immediately before
acquisition. Package installs use the3 SHA-pinned [Docker packages](docker-packages.json)
with ordinary Debian dependency resolution, only inside new guests. Role bootstrap
prefetches the fixed image, starts zero containers, leaves all ten application/
daemon masks and records exact absent local-unit preimages. The source capsule
checks its own GCE name AND ID before operation.

The actual adapter must start inhibited, establish each measured/pinned native
entry only once, prepare all3roles before activation and verify actual isolated
container versions Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1. Application units stay
masked. It image-only PATCHes the new job with etag, submits once with a token,
records the server operation, then kills only itself. The independent watcher
must survive, detect heartbeat loss, stop all3roles concurrently and cancel the
positively owned active execution. Require the actual cancel receipt, not merely
natural job expiry; all owned operations must resolve terminal/error-free.

Require real wall-clock180seconds/at least ten independent containment observations,
complete bounded supervisor provider traces exported/hash-checked, exact new
resource/access/IAM cleanup and another180-second/ten-observation absence proof
with originals unchanged. Stop on first required failure; no retry or vulnerable
image rollback. Lost replies are reconciled read-only, never blindly replayed.
Missing state, foreign IDs/executions, incomplete inventories, ambiguous operations
or missing trace manifests cannot establish a pass. Shared-state outage still
permits separately recorded, identity-checked emergency STOPs; it does not prove
containment. Capture failed control calls separately from server operation timing.

## Evidence boundaries and remaining release gates

This case tests the real provider/native-container control path and hard-worker-loss
containment. It does not establish successful full-engine completion or production
application activation, mounts, migration, business behavior, original physical
restore or browser acceptance. A single passing fault case must not be relabeled
as those results. Existing [native inert-copy preservation](../pyarrow-cold-native-mask-lease-2026-12-31/ACTUAL-RESULT.md)
remains dated evidence at its frozen source, separate from this new adapter.

The new entry points independently reject production scope; the existing protected
production gate remains closed. Original repair/activation/backend review and any
remaining control-path qualification precede separate production approval. Source
PR173/174 merges are not granted. The security finding stays **OPEN** and its original
**2027-01-02T01:19:15Z** remediation deadline is unchanged. Patched-image browser cells,
Safari's full Hub journey, held/required Windows and explicit full DASH-006 owner
acceptance remain separate gates. No new resource/key/IAM mutation has occurred.
