# Corrected policy-verifier real-adapter qualification lease

**Prepared, unapproved and unstarted — January1 UTC / December31 Indianapolis.**
[The consumed approved phase](../pyarrow-real-adapter-staged-qualification-2027-01-01/ACTUAL-RESULT.md)
stopped before job/VM creation because my operator helper treated reordered IAM
member lists as a permission mismatch. All applied grants were semantically exact;
no provider failure is observed. Cleanup independently passes; the phase stays
stopped and its failure marker is retained. No forward mutation was repeated.

## Confirmed operator correction, tested before acquisition

`policy_readback.verify` normalizes only binding/member order and server etag/
unconditional version representation. It still checks every role/member/condition,
audit content and condition-bearing version3; permission additions/removals fail.
All four actual private request/readback pairs pass read-only replay. Pure tests
exercise changed members,roles,conditions,audit config,missing etag and wrong
conditional version. A read-only existing-job check confirms successful Cloud Run responses omit default-false
reconciling. The helper accepts that omission only with positive readiness and
matching observed generation. The exact setup helper has an end-to-end local fixture:
reordered responses complete account/role/bucket/IAM/schema/one-job setup; injected
permission drift stops before job creation. No GCP call occurs in those tests.

The **operator helper, comparator, tests and cleanup helper are frozen before
approval**, closing the previous32-asset bundle's operator-helper gap.85 local
lease tests and Ruff pass with37 assets. The actual runtime candidate remains
unchanged at775c7c3f/169 focused source tests/50CI. These are not GCP runtime proof.

Fresh authority is requested for **one additional90-minute phase**, USD1.50 phase
cap **within the existing USD14.50 cumulative ceiling, with no increase**. All prior
worst cases13.2764821650 plus1.211232940 reserve total14.4877151050. No reserve
is reclaimed and no further automatic/replacement phase is authorized. All new
approval flags are false and no resource/grant/key registration/phase intent exists.

## Exact artifact and source correction

Use the existing immutable staging digest, **us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d**.
Its application source remains b36741c, Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1.
Fresh read-only registry metadata confirms its presence. The old protected staging
consumer's signature/integration/physical-recovery evidence is retained in
[trusted-stage-subject.json](trusted-stage-subject.json); it is **not a newly run
local signature verification** or new adapter qualification. No protected image
publication, copy or promotion is authorized or performed by this plan.

PR174 at `775c7c3fbbf190446de65ea92933a6d0c82e1764` now permits the exact stage/prod research registry
digest syntax only for isolated jarvis-forward qualification subjects. Production
research-job still requires the original tagged production reference; production
entry gates remain closed.169 focused source tests and Ruff pass;85 separate
lease/bootstrap/schema/registry/price/cleanup tests and Ruff pass, with37 frozen assets.
[Validation](VALIDATION.json), [bundle](BUNDLE-INDEX.json).
Current exact-head CI: **50/50 passing** after one unchanged-head native retry.
[Snapshot](CI-RESULT.json). The initial native-route timeout remains documented
in [CI-INITIAL-FAILURE.json](CI-INITIAL-FAILURE.json); its cause is unresolved.
No assertion/deadline changed. All50 must still pass on fresh phase admission.

## Fresh owner decision: phase, staging access and cost

Approve **one new90-minute phase**, **USD1.50 phase cap** and cumulative ceiling
**USD14.50 unchanged**, including the reviewed manual delegation/shortened notice.
All prior/full failed-phase worst cases13.2764821650 remain retained; new reserve
1.211232940 yields14.4877151050, with no reclaimed reserve, discount or free-tier
credit. This is a conservative reservation, not a final bill or provider billing
kill switch. [Cost model](COST-MODEL.json).

This also needs the **same explicitly approved access scope, for this new phase**: repository-only unconditional
Artifact Registry Reader membership on **qtr-jarvis-stage/research** for the new
keyless host account and the **existing production Cloud Run service agent**.
The latter's managed identity/role is positively verified; its direct reader is
currently absent. Cross-project image access needs the service-agent permission
([provider guidance](https://docs.cloud.google.com/artifact-registry/docs/integrate-cloud-run)).
These two memberships have **no IAM auto-expiry** and could persist if cleanup
fails. Grant with fresh etag, preserve unrelated members/audit configuration, and
remove only positively task-added memberships during cleanup. If a reader was
preexisting, preserve it; changed admission baseline refuses the frozen plan.
Never create, impersonate, disable or delete the existing service agent. No
project-wide reader fallback; no production-repository IAM change in this phase.
The host account is deleted at cleanup; the managed account remains. Other task
grants retain03:30Z expiry. [Authorizer](lease_policy.py), [runbook](MANUAL-RUNBOOK.md).

Start **01:00–02:00Z January1** (8–9p.m. Indianapolis December31), after all
admission gates pass. Provision within20minutes of immutable phase begin; absolute
role STOP begin+3600seconds, independent watcher DELETE begin+5400seconds. Cleanup
and independent observation finish within90minutes and by **03:30Z January1**
(10:30p.m. Indianapolis). The prior phase is consumed. No retry/replacement phase,
source merge or production release is included; all approval-template flags remain false.
Private plan: `/Users/josh/jarvis-maintenance-adapter-policy-qualification-20270101/plan-private.json`.

| Resource/action | Bound |
| --- | --- |
| Private VMs | four fresh n1-standard-1, pinned Debian;30/30/30/20GiB boots,110GiB total;no original copies/data/config |
| Identity/state | three new keyless accounts,four custom roles,private bucket and one private job |
| Starts/entry | seven VM starts,one one-hour task-key registration,three strict native IAP authentications;no reconnect |
| Job/fault | one120-second1CPU/512MiB task,retries0;one submission then durable receipt and own-worker SIGKILL |
| Independent supervisor | separate GCE VM/metadata credential,parallel exact-role STOPs and owned execution cancellation;no operator SSH/key/PID dependency |

The watcher operation-reader is project-scoped for operation metadata only;
frozen code selects this namespace. New instance/disk get/STOP,job get/run/cancel/
list and bucket create/view grants remain scoped. Job cancellation role contains
both run.executions.cancel and run.jobs.run because published provider documents
differ; watcher code never submits. Original VM/disk/job IAM remains untouched.

## Admission, required live proof and cleanup

[Read-only preparation](PREPARATION.json) checks original stopped/protected and
unchanged identities/attachments/network/tags/metadata,same idle batch,17 new
names absent,4CPU/110GiB/4VM quota,primary identity and task key unregistered.
Direct public pricing uses four known SKU/price reads: current N1 hourly quote
USD0.04749975 is belowUSD0.10 allowance. Repeat all source/CI/state/registry/price
checks immediately before acquisition; registry image presence,exact operator
repository permissions,existing service-agent role and frozen reader baseline
must be freshly verified. No grant is implied by successful read-only checks.

The stage-image non-persisting prototype receivedHTTP200 with jobGET404 and
synthetic-operationGET404. Its optional task serviceAccount was omitted; implicit
default identity was used **only for validation**, not execution. This prototype
does not qualify future task IAM. After the new probe account exists, a fresh
exact validateOnly/full-request-SHA receipt within120seconds must precede the
one-use real CreateJob intent. Actual create then requires **real operation DONE
without error,matching UID/template and image-import readiness before any VM is
created/started**. No second real creation or changed payload on failure.

Guests install pinned Docker packages,prefetch only the fixed digest and leave
ten masks; zero bootstrap containers. The adapter must establish one measured,
GCE-host-key-pinned native entry per role,start inhibited,prepare every role before
activation and verify actual fixed versions in isolated containers. Application
units remain masked; no production configuration/data is loaded.

One job PATCH/submission then own-worker SIGKILL must leave the independent watcher
alive,actually cancel the owned execution before natural expiry,stop all three
roles,resolve all known operation receipts and export complete private provider
trace chunks/manifest. Require real180seconds/ten observations of containment.
Stop forward work on the first required failure; unknown replies/state do not
prove success and never allow mutation replay. Cleanup revokes the two positively
task-added repository members first,then other grants,deletes only new resources/
accounts/roles and local access,and independently observes original containment
and task absence for another real180seconds/ten samples. DELETE once; bounded
GET reconciliation for readback lag. The frozen separate read-only cleanup observer
also verifies fresh primary-profile OSLogin key absence,owned master argument
absence,and managed-reader baseline/service-agent role preservation. Deleted custom roles remain inactive in
provider retention rather than physically erased.

Staged-image control-path proof does not qualify the later production-registry
route,full-engine success,original offline repair/mount/migration/business or
application activation,production physical restore,or patched browser matrix.
Production remains contained, finding **OPEN**, original deadline
**2027-01-02T01:19:15Z** unchanged. No source merge,original write/boot/deployment
or full DASH-006 acceptance. Windows held/required and Safari full Hub journey
remain separate gates. Separate production review follows the remaining evidence.
