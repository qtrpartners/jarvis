# Dashboard publication and release management

Status: publication/release management and the native ten-viewer component gate
pass at `a87e7f6`; full service/provider/pilot acceptance remains open. Reuses the
dashboard registry, individual Hub authentication, sealed
research releases, governed read-only app data identities and shared admission.
See the [dated native qualification](dashboard-release-qualification-2026-12-28.md)
for exact passing and failed source boundaries.

For the retained private GCP deployment, use the current
[operations guide](dashboard-gcp-operations.md) for viewer reopening, 403/429/503
triage, native quota scope, paired snapshot/restore policy and bounded cleanup.
Its [result review checklist](dashboard-gcp-result-review-2026-12-30.md) separates
exact-candidate evidence from the remaining owner acceptance decisions.

## Owner workflow

Use the existing individual `RP_ANALYSIS_CONFIG` and private credential projection
for preparation and review. `RP_WORKSPACE_URL` is the trusted HTTPS Hub origin;
`RP_WORKSPACE_TOKEN_FILE` contains the caller's private, scoped Hub API token.

```sh
ctl dashboard prepare PROJECT --manifest MANIFEST_URI --configuration app.json --retention POLICY_ID
ctl dashboard review RELEASE_ID
ctl dashboard publish APP_ID REVIEW_ID --expected-version 0 --request-id REQUEST_ID
ctl dashboard status APP_ID
ctl dashboard open APP_ID
ctl dashboard publish APP_ID UPDATED_REVIEW_ID --expected-version 1 --request-id NEW_REQUEST_ID
ctl dashboard rollback APP_ID RETAINED_RELEASE_REVIEW_ID --expected-version 2 --request-id ROLLBACK_REQUEST_ID
ctl dashboard unpublish APP_ID --expected-version 3 --request-id UNPUBLISH_REQUEST_ID
ctl dashboard cancel APP_ID REQUEST_ID
```

The reviewer uses a distinct native database login/principal with review authority.
The author cannot self-review. Configuration includes the closed
`readiness_parameters` and SHA-256 of canonical JSON of the expected deterministic
metrics in `readiness_metrics_sha256`. They are sealed with source, input pins,
image/profile/lock, resource limits, data bindings, disclosure and audience. Changing
them requires a new release and exact independent review. A legacy release without
this contract cannot be retroactively marked ready.

Choose a fresh 32-character lowercase hexadecimal request ID before each change
and retain it. A retry uses the same ID, review and expected version. A lost HTTP
response is unresolved: inspect status or retry the same operation. In-flight
duplicates cannot start another probe. Completed retries return their original
result without reactivating an old release. Conflicting reuse is denied.

`grant` and `revoke` take `APP_ID HUB --user SUBJECT` or `--group GROUP_ID` and use
the owner's native authority. Group membership is maintained by the existing
owner-controlled group source. Expanding a sealed audience or disclosure requires
a new exact review; a view grant never supplies owner management permission.

## Transaction and session behavior

One native candidate lease per Hub serializes readiness work. A trusted controller
checks the reviewed image profile, reconstitutes sealed source and starts an
isolated candidate with the approved app's read-only data identity. It has no
published port, mutable author home, Docker socket or controller credentials. Its
root watchdog bounds the whole check to the remaining cold-readiness lease. The
app process runs as the registered native UID with CPU/memory/PID/scratch limits,
read-only image/source and existing allowlisted egress.

The candidate tests anonymous denial and authenticated native Marimo run-mode
readiness, executes the sealed notebook and compares the declared governed query
with the reviewed expected metrics hash. Native probe authorization binds the
short-lived candidate to the exact app data login and current authority. It is
not a simulated Hub permission or a user-selected executable.

After the probe stops, the controller verifies container removal, removes projected
secrets and unused candidate network/source cache, and closes its admission
attempt without refunding retained charges. Only then may SQL record readiness.
Activation checks that the review, source/data policies, identities, audience,
groups, resource policies and expected app version still match. Readiness expires
after 30 seconds. An unhealthy, cancelled, expired or stale candidate never
changes the accepted release.

The sealed `limits.max_starting` bounds cold sessions to at most two. A native
claim holds that slot until a governed query finishes, not merely until the
container starts. Excess cold requests receive a busy response. The ten-viewer
active capacity and 120-second cold/two-second warm targets are unchanged.

Deployment uses an explicit reset policy. Existing viewer sessions lose authority
for the previous release/version and reconnect through the stable app URL. Their
widget/Python state is ephemeral. The gateway denies old routes immediately and
the existing watchdog/reconciler removes old sessions. Rollback requalifies retained
source under current data/audience authority; it cannot restore revoked grants.
Unpublish immediately denies routing and reconciles owned viewer resources while
retaining release/source/audit history under policy.

Status exposes bounded candidate states/failure codes and operation IDs. No source,
tokens, database credentials, query rows or notebook outputs enter this interface.
If a controller dies, the candidate watchdog stops its processes; subsequent
reconciliation removes expired containers/bundles and closes retained attempts.
An interrupted cleanup remains nonterminal until it is reconciled.

The managed query worker may reuse up to eight matching PostgreSQL connections
within one governed evaluation. Login, endpoint, TLS configuration and current
credential material form the connection key. Busy connections are never shared;
each return rolls back and discards session state. Every native authorization
check still executes, and all physical connections close before the final fresh
permission check and result disclosure. No SQL connection or authorization decision
survives to the next widget evaluation. Other workloads retain their existing
connection lifecycle.

Native scope reads run off the Hub event loop while its ORM writes stay on it.
Backend query/activity events verify the exact current account/viewer and audit
in one native transaction. HTTP authentication and proxy preparation share the
same request's native check; each new request and active socket recheck authorizes
freshly. This introduces no audience/session cache across requests.
The worker's HTTP transport is bounded to one connection; each event still sends
its credential and receives a new native authority decision. Governance safety
predicates execute together in one current SQL statement, with every original
role, schema, RLS, table-write and maintenance-membership denial retained.

## Migration and qualification

The schema owner applies `jobs/common/dashboard/migrations/0002_release_readiness.sql`
once after the original dashboard schema, using `dashboard.admin.upgrade_readiness`.
Reapply `grant_controller` for each registered controller. The migration removes
controller execution of the previous unchecked activation/unpublish functions;
publishers and app data identities cannot attest readiness or mutate registry rows.
Existing app data accounts receive only the narrow probe authorization function.
Do not apply this migration to a live environment without its normal reviewed plan,
backup/rollback and exact runtime/configuration selection.

Local SQL tests cover missing readiness, direct primitive bypass, contention and
idempotency, wrong result/authentication, cancellation, expiration, current grant/
group/source drift, precise app-login binding and cleanup-before-commit. SQL-only
test attestations are fixture setup, not evidence of an actual image run. The
Linux CI lane runs the actual candidate transaction, unhealthy update, update,
current-grant rollback and unpublish in the frozen image, alongside real browser
viewer isolation. Retain each run's exact source/image/configuration and original
failures; skipped or missing native cases do not count as a pass.

The declared ten-viewer component trial and registry/controller recovery pass in
the dated qualification. Technical provider host/registry recovery, bounded operations and explicit owner
acceptance remain mandatory. Both five-day pilot requirements were withdrawn on
December 28; see the [current acceptance procedure](dashboard-pilot.md).
The current shared `small` admission default is four concurrent jobs, with an
eight-CPU environment ceiling and two attempts per cost owner. Do not bypass those
controls or silently raise production capacity to make a load test pass. The
ten-viewer host/admission allocation and viewer cost attribution must be qualified
explicitly. JPR-030 technical acceptance and its qualified runtime remain separate.

### Explicit capacity and recovery configuration

The optional owner migration `0003_capacity_and_recovery.sql` creates a read-only
shared capacity record. `dashboard.admin.capacity` provisions a reviewed environment
allocation with catalogue identity, CPU/memory/small-concurrency bounds and an owner.
With no record, existing admission defaults apply. Runtime roles cannot write it.
This is the same environment ledger and lock used by batch, notebooks and candidates;
the global allocation affects that shared pool, so review all workloads when sizing
the host. Daily CPU/memory charges, GPU limits and individual owner limits remain
in force. No record is provisioned in a real environment by installing this code.

Dashboard ledger labels now identify the actual native human viewer; the app SQL
principal remains its separate disclosure identity. Candidate checks charge the
native app owner. A fully occupied pool may deny an update's probe, preserving the
accepted service; do not bypass admission for maintenance.

Before starting a controller against a restored registry, restore it **offline**
and invoke schema-owner `recovery_block`. It invalidates active session versions,
blocks routing/publication and protects the retained source hold. Reconcile current
identity/group/audience/data policy from its authoritative records, including changes
newer than the backup. `recovery_reconcile` leaves the app unpublished; a current
independent exact review and a complete new readiness transaction are still required.
Rebuild routing at the same app URL only after that transaction. Widget memory and
private author workspaces are not service backup authorities.

The native fixture destroys only its uniquely named synthetic authority schema,
restores an independent PostgreSQL dump, blocks stale restored access, reapplies a
post-backup revocation, discards the old controller root and reproduces retained
source/query identity on a replacement root. It checks retained admission charges
and measures restoration plus readiness against the 15-minute target. This is
local native registry/controller recovery; provider VM, managed SQL/PITR, production
backup custody and complete host provisioning require their separate native rollout
receipts. No real cloud migration, capacity increase or paid pilot is launched here.

### Concurrent unpublish cleanup

A native controller lock coordinates periodic and owner-triggered dashboard
reconciliation across processes. A terminal session is never destructively cleaned
twice. Container removal must be confirmed before ephemeral resources, projected
credentials and the admission lease are released. An in-progress removal is
allowed five seconds to converge; an unrelated Docker error remains a failure.
Unpublish closes routing immediately and waits up to 30 seconds for the app's live
sessions to disappear. If cleanup remains unresolved, retry the same request ID;
the committed release version remains stable.

Failed viewer preparation remains `stopping` while cleanup is interrupted. The
periodic reconciler retries it immediately, including sessions without a container.
It does not release admission or write terminal `failed` until specialized resource
and credential cleanup succeeds. Native session authorization combines current
binding, running state, active release and live audience/data predicates in one
SQL snapshot; human identity/policy validation and controller/RLS checks remain fresh.
