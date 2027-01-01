# Isolated real-provider qualification procedure

Status: prepared only; no live authority is present. The frozen owner grant must
match the final private plan SHA and pinned review. No automatic or replacement
start is authorized. The routine development CI and these local tests do not
consume a GCP phase. This runbook grants no production deployment.

The source API permits one retry only for a bodyless GET transport timeout within
one 30-second acceptance budget. It keeps the same request/bearer, captures both
attempts and gives the second socket only remaining time. Writes, HTTP errors,
certificate failures and redirects are never retried. Native authentication,
heartbeat freshness/5-second authorization and mutation reserves stay unchanged.
This does not resolve the historical TLS network cause. The manual provisioning
transport remains separate: one-use mutations, 120-second VM-insert replies only,
45 seconds elsewhere; no mutation replay or replacement phase.

The bootstrap now allows at most one repeat of the exact pinned public package
GET only after curl exit28. Both transfers share one180-second acceptance budget;
the second gets only remaining time, with the existing ten-second connection and
190-second outer process bounds. Other curl/HTTP/certificate/process failures
are terminal. Remove only its own regular partial file, verify pinned checksum
before installation, and retain package attempt/hash receipts in readiness proof.
No bootstrap restart, new VM, native action or authentication is retried.

## Admission and one-use boundary

1. Verify SHA256SUMS, private plan/asset hashes, exact source tree,50/50 exact-head
   PR174 checks, and the new owner grant including scope, temporary IAM, budget,
   manual delegation and shortened notice. Start only04:00–08:00Z Jan1 (11p.m. December31–3a.m. January1 Indianapolis).
2. Run readonly_preflight.collect(catalog=True) close to admission. It checks the
   original stopped/protected identities and attachments/network/tag/metadata,
   same idle batch, existing exact staged manifest and retained trusted image subject,
   production managed-agent identity, staging repository get/setIAM/download capability,
   and the unchanged managed-reader baseline; all17 new resource names absent,4CPU/110GiB/4VM headroom,
   current N1 price≤USD0.10/hour and the task public key still unregistered. The
   original result and aggregate admission must each be no more than60seconds old.
The admission also binds the retained HTTP200/no-job prototype receipt,
   normalizing only the closed jobId, probe account and task label. This is schema
   evidence, not validation of a future account.
3. Call lease_policy.begin(ROOT,plan,approval,current) once. This creates the
   immutable phase intent before acquisition. A consumed/failed/uncertain phase
   cannot be restarted or silently regenerated. Save all requests/responses and
   operation receipts privately before interpreting results; never print tokens,
   source environment values, raw guest state or live IDs. Read-back reconciliation
   of a lost create reply may identify our exact name/identity; it never permits
   repeating the mutation.

## Provisioning and IAM, within20minutes of phase begin

The frozen transport allows120seconds only for the four exact VM-create reply
requests,45seconds elsewhere. It refuses VM creation unless the full120-second
reply window fits before the20-minute provisioning cutoff. Lost/uncertain replies
still stop forward work; use exact-ID/namespace readback without repeating mutation.
The frozen `execute_setup.py` implements only steps4–6 and stops after positive
job readiness. It uses `policy_readback.verify` to compare exact IAM content with
member/binding order normalized; conditions, roles, members and audit configuration
remain checked. The operator helper and comparator are bound before this phase.
Do not introduce a new untested policy assertion during execution.

4. Render each exact create with authorize_creation immediately before the call,
   passing a fresh original containment observation. Use only those returned JSON
   bodies and endpoints. The frozen rendered example uses the earliest start;
   execution derives deadlines from the actual immutable phase begin, never a
   later reset. Record numeric IDs/UIDs, each custom role creation etag and exact
   definition, bucket ID and all server operation names in the new resource ledger.
5. Create3 dedicated service accounts,4 exact custom roles and the private bucket.
   The bucket has uniform access/public-access prevention, versioning off and soft
   delete retention0. Service-account keys are never created. Add only the reviewed
   new members using fresh policy version3+etag and policy_change; preserve all
   unrelated bindings and audit configuration. Do not apply an IAM fallback after
   policy rejection or broaden permissions. Each supported-resource condition expires at09:30Z Jan1. The explicit
   exceptions are staging research-repository reader members for the new keyless
   host account and, only if absent at baseline, the positively derived existing
   production Cloud Run service agent. Neither has IAM auto-expiry. Remove only
   members added by this phase with fresh etags; never remove preexisting managed
   access, disable/delete the existing managed agent or grant project-wide readers.
   Owner approval must explicitly name both staging readers; no project-wide reader grant.
6. Grant the watcher objectCreator/objectViewer on the new bucket; its Operations
   Read role at project level; and the new keyless host account artifactregistry.reader
   on only the existing qtr-jarvis-stage research repository, without a condition.
   If the baseline managed reader is absent, add that exact managed principal as a
   reader there too; if preexisting, do not grant or revoke it. Verify each newly
   added member and preserve before/after receipts. The existing managed account
   is never created, impersonated, disabled or deleted. No production registry copy,
   publication or original workload change is included. Before the real CreateJob, run
   `schema_preflight.py` with the new probe account now existing. Require exact
   request-bound HTTP200, no operation error/unresolved outcome and job absence;
   a dry-run operation may return a name yet GET404 because it is ephemeral.
   The fresh exact receipt must be≤120seconds old. The frozen authorizer refuses
   CreateJob without it, and the body must omit Job.name (jobId stays in the query).
   ValidateOnly is a non-persisting read, not a job/submission/start or retry.
   Then create the new job once, resolve its actual LRO DONE/error-free, directly
   verify its UID/isolated template and ready image import before any VM starts.
   Schema acceptance alone is not registry availability or pull authorization.
   Attach only its reviewed watcher role (including run.executions.cancel and run.jobs.run;
   current execution guidance and the older REST method page differ). The job has one120-second,1CPU/512MiB task, retries0,
   dedicated unprivileged probe account, no secrets/volumes/VPC and the fixed image.
   It is never created from an existing job or production configuration.
7. Create the3 fresh private n1-standard-1 role VMs from the pinned clean Debian
   image, each with30GiB standard boot, host account and inherited approved private
   network/IAP tag. The reviewed startup installs3 SHA-pinned Docker packages
   (normal Debian dependency resolution), prefetches only the fixed image, starts
   zero containers, stops daemons, creates ten masks with exact absent local-unit
   preimages and installs the bounded stock-auth readiness observer. There is no
   production disk copy/attachment, database, environment or notebook content.
   Save positive bootstrap metadata proof, same VM/disk IDs and image subject.
8. Add watcher VMStop only on the3 new VMs and DiskRead only on their3 boot disks.
   Create the independent watcher VM last:20GiB boot, own metadata credential,
   no operator private key/SSH session, source bundle frozen to the same commit.
   It waits at most1500seconds for the exact derived scope. Verify its own numeric
   ID/source/bootstrap ready record. All role VMs have an absolute STOP at phase
   begin+3600seconds; watcher has DELETE at phase begin+5400seconds, boot auto-delete.
   These deadlines are never extended. No public IP is assigned to any VM.
9. Stop each initialized role once and require direct TERMINATED and DONE/error-free
   operation readback. This initial provisioning STOP is outside the adapter run;
   retain its receipt separately. Never turn any original production VM on.

## Closed scope derivation and actual worker-loss exercise

10. Register exactly the frozen public key once with one-hour expiry using the
    existing owner OSLogin profile; record its precise fingerprint/expiry and do
    not refresh it. The key is used only on the3 new roles. Total scope is7 VM
    starts:4 initial boots and3 adapter starts;3 native authentications;one Cloud
    Run submission;one intentional SIGKILL of the task worker only.
11. Re-read the3 terminated role VMs/disks, the newly created idle job and watcher
    identity into the ledger. derive_scope binds only those positively observed
    identities, ten-mask receipts, fixed source/host agent and absolute deadlines.
    Derive scope-approval.json from the explicit parent grant, carrying parent plan
    SHA and pinned review. This is a closed derivation, not a claim the owner saw
    provider-assigned IDs before creation. No freeform authority is introduced.
12. Write scope.json and scope-approval.json once to their private local files and
    immutable GCS prefix. Require matching supervisor-ready plus fresh heartbeat.
    On missing/stale readiness, stop; do not launch the worker. The supervisor
    runs independently in its VM and uses real wall-clock heartbeats/readbacks.
13. Use the existing qualified operator interpreter
    `/Users/josh/Projects/jarvis-dash006-pyarrow-baseline/.venv/bin/python`
    (the operator system Python3.9 lacks datetime.UTC). No install is needed.
    Launch exactly one source runner process with --scope, --approval and a new
    --journal, private stdout/stderr. It starts each role inhibited, establishes
    its one strict IAP native master after measured readiness and authenticated
    GCE host-key pinning, verifies masks, prepares all roles before any activation,
    verifies actual Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1 in isolated containers,
    image-only PATCHes the new job with etag, and submits once with an ownership
    token. It records the returned operation before SIGKILLing only itself.
    Original application activation/migration/mounts are not exercised here.
14. Do not restart the worker. Its killed exit is an expected injected fault, not
    a successful completion. Independently observe the watcher heartbeat/failure
    detector, parallel role stops and positively owned active-execution cancel,
    exact operation reconciliation and all role/job readbacks. Require the trigger
    marker/durable submission, real worker exit−9, same surviving watcher identity,
    actual cancel intent/terminal receipt (not merely natural120-second expiry),
    all roles TERMINATED, no active owned or foreign execution, all mutations
    resolved and a supervisor180-second/ten-observation containment proof.
    Retrieve and hash-check all private supervisor trace chunks/complete manifest.
    A missing marker, no actual cancel, ambiguous operation or incomplete trace
    makes live qualification incomplete/failed; do not reinterpret it as a pass.

## Failure handling and cleanup, on first required failure or completion

15. Stop forward work immediately and publish the task's immutable abort tombstone
    if possible. No repeat authentication, substitute host/image, retry, broad
    cancellation, original repair, rollback to the vulnerable image or source merge.
    The supervisor attempts every known role stop and cancels only a matching
    execution parent/UID/token/image. Shared-state outage allows identity-checked
    emergency STOPs but cannot establish verified containment with unknown state.
16. The delegated operator may contain positively owned task resources after source
    read failure, without expanding ownership. Capture evidence first when possible;
    don't let evidence retrieval postpone safety cleanup. Close only exact owned
    native masters, remove the exact OSLogin key, and record their absence. Verify
    ledger identities immediately before deletes. Delete only4 new VMs and any
    remaining detached same-ID boots, one new job and its owned executions, all
    new bucket objects/bucket. Record create/start/stop/delete LROs DONE/error-free
    and positive resource absence. Never delete an attached disk.
17. IAM account deletion may briefly return the deleted account on immediate GET;
    preserve that read, reconcile with bounded GETs, and never repeat DELETE. Continue
    other positively owned cleanup even if one readback is temporarily pending.
    Read current existing project/repository policies with etags, remove only this
    phase's exact conditional members, preserve concurrent unrelated edits, and
    confirm absence, including both newly added staging-repository members. Existing
    managed-reader removal requires positive owned add receipts and an absent
    pre-add snapshot; an unrelated/preexisting member is not cleanup authority. Remove new-resource grants and delete3 service accounts and
    4 custom roles, supplying each custom role's retained etag/definition check.
    Provider-soft-deleted IAM records may remain in recovery retention; record
    deleted/inactive status rather than claiming immediate physical disappearance.
    [IAM deletion behavior](https://docs.cloud.google.com/iam/docs/reference/rest/v1/projects.roles/delete).
18. Remove local private/public key, known-host files and empty owned socket dirs;
    retain only private evidence and public SHA/aggregates. Launch the frozen
    `observe_cleanup.py` as a separate read-only process. It freshly checks the
    correct primary OSLogin profile/key material, owned master process arguments,
    local file/socket absence, all new resources/accounts/roles, task grant removal,
    and preservation of the managed reader baseline and existing service-agent role.
    It records aggregate results, never raw process arguments. Independently collect
    task-resource/access absence and unchanged original containment over≥180seconds
    and≥10 observations, after required server deletes become terminal. Finish
    within90minutes of phase begin and by09:30Z Jan1; no lease extension is implicit.
    Preserve failed calls separately from server cleanup timing and control latency.

## Review gates after the run

Publish exact source/scope/image hashes, operation counts, actual cancellation,
worker-loss/observer chronology, original unchanged-state comparison, cleanup,
cost reservation and evidence completeness. Never publish secrets/live identifiers.
Only after live proof passes may this isolated control path be called qualified.
Original-host offline inhibition/application activation/production support remain
separate reviewed work before separate deployment approval. The security finding
stays OPEN; its2027-01-02T01:19:15Z deadline is not extended. No source merge,
production boot/write/deploy or full DASH-006 acceptance is included in this lease.

Final read-only cleanup observation uses sixty-second sample spacing and at most
1,800 seconds, always within the original absolute phase deadline. A Resource
Manager read429 resets the entire stable window and waits at most sixty seconds;
all resource, IAM, key, process and original-state checks run again. Require ten
fresh passing samples and at least180 real seconds. No partial-window reuse,
quota change or workload/mutation replay. Any other error is terminal.
