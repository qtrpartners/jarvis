# Bounded GET recovery: one isolated GCP qualification phase

**Prepared; budget approval and all fifty exact-head checks required before acquisition.**
The owner requested a fix and rerun. No cloud resource, IAM membership or key
registration has started for this proposal. The previous phase is consumed and
[independently cleaned](../pyarrow-real-adapter-heartbeat-qualification-2027-01-01/ACTUAL-RESULT.md).

## Tested correction and unresolved risk

Candidate PR #174 source `5cff5d82a5fd035af8729c470478221896e61c15` handles the observed failure mode:
one bodyless GET may recover from one transport timeout within a single
30-second acceptance budget. It sends the same request/bearer; the second socket
gets only the remaining time. There are at most two transport attempts, both
captured privately with attempt linkage, exception/cause type, errno and TLS
phase. Arbitrary error text is excluded. A late result is rejected; this is an
acceptance deadline, not an OS-level socket hard stop.

Writes, HTTP failures, certificate failures, redirects, other network errors,
native authentication and immutable state publication are never retried.
Heartbeat freshness remains ten seconds, lookup acceptance five seconds;
post-read mutation reserves are rechecked. A recovered read cannot extend those
limits. Both production gates remain unconditionally closed.

The recorded 18.852846-second timeout fails against the old code and recovers in
the new regression using only the remaining 11.147154 seconds. All **123 focused
source tests**, including **17 read-recovery regressions**, and Ruff pass.
The tests cover exhaustion, repeated timeouts, late successes/404s, mutation and
certificate refusal, bearer reuse/redaction and heartbeat refusal after recovery.
Both heartbeat and recovery suites are now explicit in Ubuntu host CLI CI.
All **101 lease/operator/schema/registry/transport/cleanup tests** and Ruff pass,
with **forty frozen assets**. These are local tests, not a new GCP pass.

The underlying earlier TLS-handshake network cause remains **unresolved**.
Later matching child/root reads and eight strict TLS endpoint probes passed;
they do not establish the historical failed peer or cause. This policy tolerates
one observed transport timeout; it does not claim to repair the network route.

CI snapshot: **38/50 passing, 50 registered, 0 failing**.
[Receipts](CI-RESULT.json). Require all fifty exact-head checks before acquisition,
regardless of budget approval. No assertion or browser denial deadline changed.

## Requested resource and cost authority

Approve one new **90-minute phase**, **USD 1.50 phase cap**, and cumulative ceiling
**USD 17.50 to USD 19.00**, including reviewed manual delegation and shortened
notice. All earlier worst-case reservations **16.9101809850** remain retained;
the new full reservation **1.211232940** gives **18.1214139250**. No amount is
reclaimed, discounted, credited or presented as a final bill. The present ceiling
cannot reserve this run. [Cost model](COST-MODEL.json).

Start **03:00–07:00Z January 1** (10 p.m. December 31–2 a.m. January 1 Indianapolis).
Creation finishes within twenty minutes of immutable phase begin, reserving the
full 120-second initial reply window before each of the four exact VM inserts.
The separate manual transport retains 45 seconds elsewhere and no mutation replay.
Absolute role STOP is begin+3,600 seconds; watcher DELETE and all cleanup are
begin+5,400 seconds. Cleanup and its independent observation must finish within
ninety minutes and by **08:30Z January 1** (3:30 a.m. Indianapolis). Other scoped
IAM expires at08:30Z. The original security deadline is unchanged.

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
read-only cleanup observer for at least180 real seconds/ten samples within the
phase. Deleted custom roles remain inactive in provider retention. Cleanup of an
actual submitted/canceled probe must validate UID/token/image/terminal state;
the old pre-submission empty-history cleanup assertion cannot be reused for it.

No automatic retry/replacement phase, source merge, original production boot/write,
offline repair/application activation, deployment or full DASH-006 acceptance.
The staged control-path proof does not qualify production-registry availability,
original physical repair/restore or the patched browser matrix. Windows remains
held/required and Safari's full Hub journey remains separate. Finding **OPEN**;
original deadline **2027-01-02T01:19:15Z** unchanged.

Private plan: `/Users/josh/jarvis-maintenance-adapter-read-recovery-qualification-20270101/plan-private.json`.
