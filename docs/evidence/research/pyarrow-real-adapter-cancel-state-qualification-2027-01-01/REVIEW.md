# Explicit terminal cancellation: one isolated GCP qualification phase

**Prepared; a fresh owner/cost decision and all fifty exact-head checks are required before acquisition.**
The previous one-start approval is consumed. No cloud resource, IAM membership,
key registration or workload has started for this proposal. Its local key is
unregistered. [Previous actual result](../pyarrow-real-adapter-package-recovery-qualification-2027-01-01/ACTUAL-RESULT.md).

## Confirmed cause and tested correction

The preceding approved phase at source5cff5d82 completed all three native
connections, twelve native actions, fixed-version checks, one image-preserving
job PATCH/submission and intentional worker SIGKILL. All roles reported
Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1 in isolated version containers while
application units remained masked. The independent watcher detected the expired
worker heartbeat, stopped all three roles and actually canceled the owned queued
execution, with the Completed/CANCELLED transition50.429916 seconds after creation.
No startTime was reported; this was not running-task cancellation or probe success.

**That phase failed qualification.** Cloud Run omitted completionTime while
reporting an explicit terminal cancellation. The frozen active() predicate treated
missing completionTime as active, so the watcher timed out and returned
containment_verified=false, observation=null. Its result remains failed; no
180-second independent GCE containment window completed. All known operations
were DONE/error-free. Two complete trace parts/1,896 records preserve the failure.
A separate corrected-reader observation255.126619 seconds/ten samples was manual
cleanup evidence only, not a replacement for the failed frozen verifier.

Candidate `b8f264ec0cc80ebcc4b18b50e6ffdc9024e83aa5` accepts cancellation only with matching current
positive generation/observedGeneration, no reconciliation, exactly one Completed
condition FAILED/CANCELLED, zero running/succeeded/failed counts and all desired
tasks canceled. Unknown, partial, stale, duplicate, malformed or active evidence
remains active. Ownership UID/token/image and operation checks remain; a canceled
probe still cannot satisfy the successful-probe gate. The recorded actual response
reproduces old active=true/new active=false. Google documents terminal FAILED and
CANCELLED in [Condition](https://docs.cloud.google.com/run/docs/reference/rest/v2/Condition)
and the generation/counters in [Execution](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions).

**150 focused source tests**, including **27 cancellation regressions**, and Ruff
pass. The tests include the actual minimal response,23 corrupted states,
successful-probe refusal and independent containment with a fake clock. These are
local tests, not new GCP qualification. Both production entry gates stay closed.
The helper's101 base lease tests,15 package recovery tests and three cleanup backoff tests (**119 total**),
Ruff and **41 frozen assets** pass. Fake-clock cleanup tests prove a quota error discards four prior passing samples, requires ten new complete samples, and that other HTTP errors and exhausted observation time cannot pass. All nine package GETs in the preceding actual
phase used attempt1; timeout recovery remains locally fault-tested.

The bounded SDK bodyless-GET recovery and bootstrap pinned-GET recovery retain
their existing same-request, remaining-budget and failure rules. No mutation,
native authentication, worker or phase replay is permitted. Ten-second heartbeat
freshness, five-second lookup acceptance and post-read mutation reserves remain.
Neither historical network timeout's underlying cause is claimed resolved.

CI snapshot: **50/50 passing, 50 registered, 0 failing**.
[Receipts](CI-RESULT.json). Require all fifty exact-head checks before acquisition,
regardless of budget approval. All twelve workflows passed on their first attempts
([workflow evidence](SOURCE-WORKFLOWS.json)). No assertion or browser denial deadline changed.

## Requested resource and cost authority

Approve one new **90-minute phase**, **USD 1.50 phase cap**, and cumulative ceiling
**USD 20.50 to USD 21.00**, including reviewed manual delegation and shortened
notice. All earlier worst-case reservations **19.3326468650** remain retained;
the new full reservation **1.211232940** gives **20.5438798050**. No amount is
reclaimed, discounted, credited or presented as a final bill. The present ceiling
cannot reserve this run. [Cost model](COST-MODEL.json).

Start **04:00–08:00Z January 1** (11 p.m. December 31–3 a.m. January 1 Indianapolis).
Creation finishes within twenty minutes of immutable phase begin, reserving the
full 120-second initial reply window before each of the four exact VM inserts.
The separate manual transport retains 45 seconds elsewhere and no mutation replay.
Absolute role STOP is begin+3,600 seconds; watcher DELETE and all cleanup are
begin+5,400 seconds. Cleanup and its independent observation must finish within
ninety minutes and by **09:30Z January 1** (4:30 a.m. Indianapolis). Other scoped
IAM expires at09:30Z. The original security deadline is unchanged.

| Resource/action | Bound |
| --- | --- |
| Fresh private VMs | four n1-standard-1, pinned clean Debian; 30/30/30/20 GiB boots, 110 GiB total |
| Identity/state | three new keyless accounts, four exact roles, private bucket and job |
| Starts/entry | seven VM starts maximum; one one-hour task key registration; three strict native IAP authentications, no reconnect |
| Probe/fault | one 120-second, 1 CPU/512 MiB task, retries zero; one submission/durable receipt, then own-worker SIGKILL |
| Watcher | separate bound GCE VM/metadata credential; scoped STOP and actual owned-execution cancellation; no operator key/PID dependency |

Use the existing immutable staged F460 digest in [PUBLIC-PLAN.json](PUBLIC-PLAN.json),
Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1. Application source/image is unchanged;
the operational harness source is the candidate above. Retain the protected
staging consumer's signature/integration/recovery evidence in
[trusted-stage-subject.json](trusted-stage-subject.json); no fresh local signature
verification, image copy, publication or promotion is claimed or authorized.

The same two **repository-only unconditional** Artifact Registry readers on
**qtr-jarvis-stage/research** are included: the new keyless host account and the
positively verified **existing production Cloud Run service agent**. These have
**no automatic IAM expiry** and can persist if cleanup fails. Remove only members
positively added by this phase, with fresh etags and before/after receipts;
preserve preexisting/unrelated members, audit configuration, the managed account
and its service-agent role. Never create, impersonate, disable or delete that
managed identity. No project-wide artifact reader or production-repository grant.
Other grants are the exact frozen project operation-metadata reader, new-bucket
create/view, new-job run/cancel/read and new-role-VM STOP/boot read permissions.
[Authorizer](lease_policy.py), [runbook](MANUAL-RUNBOOK.md).

## Admission, required proof and cleanup

Before begin, refresh exact source/tree/assets/all fifty CI, original stopped/
protected/unchanged identities/configuration and idle batch, seventeen new names
absent, primary identity/unregistered task key, four CPU/110 GiB/four VM headroom,
public N1 quote within USD0.10/hour, exact staged manifest/operator permissions
and managed-reader baseline. Latest preparation quote is USD0.04749975/hour.
Successful read-only preparation grants no resource or IAM authority.

The retained nonpersisting schema prototype keeps original source775c7c3f/time and
receipt hashes; explicit applicability binds this unchanged normalized CreateJob
request to the new harness source. It is not relabeled as a new RPC or future
account qualification. After the new probe account exists, fresh exact validateOnly
and full-request hash within120 seconds must precede the one real CreateJob.
Require its actual operation DONE/error-free, same-UID template/image readiness
and zero executions before starting any VM. No second real creation on failure.

Require actual three-role bootstrap source/image/ten-mask/zero-container proof,
watcher identity, initial role STOPs and the exact source scope constructor before
one key registration. Arm the watcher and prove a fresh heartbeat before the single
worker launch. Require all role preparation before activation, actual fixed-version
checks with application units still masked, then one job PATCH/submission and
durable fault receipt. The separate watcher must actually cancel the owned
execution before natural expiry, stop all roles, resolve all known operations,
export complete private trace parts and verify at least180 real seconds/ten samples.

On the first required failure stop forward work; bounded GET recovery is part of
the candidate request contract, not permission to repeat a worker, action, write
or authentication. Unknown writes remain unknown until read-only reconciliation.
Cleanup removes the two positively task-added readers first, then other grants,
only newly owned VMs/boots/job/terminal owned execution/state/accounts/roles and
local/key access. Preserve managed and unrelated identities. Require a separate
read-only cleanup observer for at least180 real seconds/ten fresh samples within
the phase. Its sixty-second spacing reduces read load; read429 resets the entire
stable window and waits at most sixty seconds, then repeats every check. Its
maximum1,800-second allowance stays inside the original absolute phase deadline.
Other errors remain terminal; no quota change or mutation/workload replay. Deleted custom roles remain inactive in provider retention. Cleanup of an
actual submitted/canceled probe must validate UID/token/image/terminal state;
the old pre-submission empty-history cleanup assertion cannot be reused for it.

No automatic retry/replacement phase, source merge, original production boot/write,
offline repair/application activation, deployment or full DASH-006 acceptance.
The staged control-path proof does not qualify production-registry availability,
original physical repair/restore or the patched browser matrix. Windows remains
held/required and Safari's full Hub journey remains separate. Finding **OPEN**;
original deadline **2027-01-02T01:19:15Z** unchanged.

Private plan: `/Users/josh/jarvis-maintenance-adapter-cancel-state-qualification-20270101/plan-private.json`.
