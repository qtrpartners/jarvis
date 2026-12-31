# Corrected repository IAM and fresh real-adapter qualification lease

**Prepared, unapproved and unstarted.** This is a separate proposal after the
[approved setup failed and was independently cleaned](../pyarrow-real-adapter-qualification-2026-12-31/ACTUAL-RESULT.md).
The first required failure was a rejected conditional Artifact Registry repository
policy. No VM/disk/job, registration, authentication, worker or supervisor ran.
The consumed phase cannot be reused. PR174's source remains unchanged at
`9fa9d823fdcbf125386b1734e305a238676806d6`; [all50 CI checks pass](CI-RESULT.json).

## Exact correction and decision

Approve one new phase with a **USD1.50 phase cap**, cumulative ceiling
**USD10.00→USD11.50**, scoped temporary IAM, manual delegation/shortened notice,
and the following explicit **single repository expiry exception**:

- The new keyless host service account receives `roles/artifactregistry.reader`
  unconditionally on only the existing research repository. Its exact member is
  removed with a fresh policy etag during cleanup, and the account is deleted.
- **This binding has no IAM auto-expiry.** If cleanup fails, the binding persists
  until removed. Provider VM STOP/DELETE deadlines do not revoke IAM. The account
  gets no service-account keys, and no project-wide reader grant is permitted.
- All other grants retain their supported-resource time conditions expiring at
  **03:30Z January1**. Existing unrelated bindings/audit configuration remain
  preserved. Unexpected repository conditions cause refusal, not stripping.

The prior conditional repository request was rejected with HTTP400 and read back
absent. [Google's service-support table](https://docs.cloud.google.com/iam/docs/resource-types-with-conditional-roles)
excludes Artifact Registry for conditions in resource allow policies;
[repository-specific standard roles](https://docs.cloud.google.com/artifact-registry/docs/access-control#granting-repository-specific-roles)
are documented. The correction preserves repository/principal scope and removes
only the unsupported condition. It is locally validated, not live-applied/proven.
A new owner flag explicitly authorizes this exception; the private approval
template remains false and there is no phase intent.

[Forty pure lease/bootstrap controls and Ruff pass](VALIDATION.json), including
repository-member preservation, no project-wide fallback, refusal to rewrite
unexpected conditions and refusal without explicit exception approval. The
retained164 source tests use a loopback provider and accelerated clock; their
actual local SIGKILL/separate-process proof is not live GCP qualification.
[All21 frozen assets/source bindings](BUNDLE-INDEX.json), including the actual
private manual REST transport used for the preceding phase, are reviewable.
Private plan: `/Users/josh/jarvis-maintenance-adapter-iam-corrected-20261231/plan-private.json`.

## One bounded phase

Start **23:15Z December31–02:00Z January1** (6:15–9p.m. Indianapolis December31).
Create within20minutes of immutable phase begin. Absolute role STOP at begin+
3,600seconds, watcher DELETE at begin+5,400seconds; never extend them. Complete
cleanup/independent observation within90minutes and by **03:30Z January1**
(10:30p.m. Indianapolis December31). No automatic retry/replacement.

| Scope | Bound |
| --- | --- |
| Private VMs | four n1-standard-1, fresh pinned Debian;three30GiB role boots plus20GiB watcher;110GiB total;no original copies/data attachments |
| New identities/state | three service accounts without keys,four custom roles,one private bucket and one private probe job |
| Starts/authentication | seven VM starts;one one-hour OSLogin task-key registration;three strict native IAP authentications with no reconnect |
| Job/fault | one120-second1CPU/512MiB task,retries0;one submission with ownership token;durable operation receipt then worker-only SIGKILL |
| Observer | separate GCE VM/metadata identity,real wall clock,parallel scoped STOPs and exact execution cancellation |
| Cost | USD1.211232940 new reserve;USD10.8540162850 total;all prior failed-phase reservations retained,no credits/reclaimed allocations;not a final bill |

[Cost model](COST-MODEL.json), [public scope](PUBLIC-PLAN.json),
[guarded manual procedure](MANUAL-RUNBOOK.md) and [pure lease implementation](lease_policy.py).
The only additional existing-policy writes remain the exact project operations
member and the exact repository reader member, both removed during cleanup.
No original VM/disk/job IAM change, plan upgrade, paid runner or deployment.
The project operations role reads operation metadata project-wide; its frozen
code selects only the task namespace. The new-job cancel grant includes both
`run.executions.cancel` and `run.jobs.run` because the current guide and older
method reference differ; the frozen watcher never submits.

## Admission, pass criteria and failure handling

[GET-only preparation](PREPARATION.json) confirms original stopped/protected
identities/attachments/network/tag/metadata and same idle batch, all17 new names
absent, full quota,50/50 exact-head CI, matching primary identity and new key
unregistered. Refresh within60seconds before acquisition; quote must remain within
the allowance. No new resource/grant/registration exists for this proposal.

Bootstrap installs the3 [SHA-pinned Docker packages](docker-packages.json) with
ordinary Debian dependency resolution, prefetches only the fixed image, starts
zero containers and masks all ten units with exact absent local-unit preimages.
The actual adapter must start inhibited, authenticate once per role after measured
readiness/GCE key pinning, prepare all roles before activation and verify actual
Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1 in isolated no-network/no-mount containers.
Application units stay masked. Only the new job is image-only PATCHed with etag.

After one recorded submission and worker SIGKILL, require surviving independent
watcher identity, an actual positively owned cancellation (not natural expiry),
all scoped roles stopped, all mutations resolved/terminal, complete private trace
manifest/export and real180seconds/ten observations containment. On the first
required failure stop forward work; unknown reply/operation, foreign identity or
missing state cannot establish a pass. Never blindly replay a mutation, reconnect,
broaden IAM or restore a vulnerable image.

Cleanup must revoke the exact unconditional repository member as well as the
conditional project/new-resource members using fresh etags, then delete the new
resources/accounts/roles, remove task access, and independently observe cleanup
and unchanged original containment for another180seconds/ten samples. Preserve
an immediate account-GET readback lag and reconcile by bounded GETs; do not repeat
DELETE or abandon cleanup of the remaining positively owned objects. Provider
soft-deleted roles remain inactive in recovery retention, not physically absent.

This is a live provider/native-container control/fault case, not full-engine
success, original application activation/migration/mount/business validation,
production physical restore or browser acceptance. Existing protected production
gates remain closed. Original repair/backend review and any remaining control
qualification precede separate production approval. No source merge, original
boot/write/deploy or full DASH-006 acceptance is included. Finding **OPEN**;
original **2027-01-02T01:19:15Z** remediation deadline unchanged. Windows stays held
and required; patched-image clients/Safari's full Hub journey remain separate.
