# P7.4 initial Container Apps Jobs contract

Status: experimental contract implementation and offline tests, 2026-12-24.
No Azure resource has been created and no native job is qualified. Platform owns
the provider migration; Joshua Myers is the accountable maintainer for this
requested initial slice. Existing ACI execution remains the configured path.

## Implemented slice

`ctl.azure_jobs` provides a bounded ARM client and an accepted-definition
preflight for manual Container Apps Jobs. It uses the stable 2025-07-01 Jobs
API and an externally supplied workload-token callback; it adds no SDK/runtime
dependency and stores no credential. A caller supplies a reviewed `AcceptedJob`
containing the exact ARM resource ID, class, environment, immutable ACR digest and
configuration fingerprint. Never construct that acceptance from an unreviewed
live GET result merely to make a submission pass.

Preflight checks the full accepted identity, tags and relevant job configuration,
one manual replica, zero provider retries, the class deadline, fixed tini/role
entrypoint, exact CPU/memory, the accepted image and the governed shared PostgreSQL
admission profile. It rejects inline commands, unknown jobs/flags, malformed dates,
sidecars/init containers/volumes, secret-value environment entries, extra runtime
environment keys, password-based registry credentials and configuration drift.
The execution request copies the complete accepted template and changes only the
registered job arguments. It never resizes a job or substitutes a mutable tag.

The client returns an exact execution resource ID, checks status and requests a
stop of that specific execution. Stop acknowledgement is `cancelling`, not proof
of a terminal state. The pinned API's execution-list endpoint supplies status:
one bounded page is searched for the exact execution ID. A missing/duplicate row
or unknown status fails explicitly; the client never follows an arbitrary
`nextLink` or interprets omitted history as success. Reads and responses are bounded,
redirects are disabled, and
provider error bodies/token values are excluded from exceptions. Starts are never
automatically retried. A lost response, malformed reply or asynchronous 202 without
an execution identity raises `SubmissionUnresolved`; retain the pre-existing intent
and reconcile the native execution before another start. This initial client does
not implement operation-location polling or infer a missing execution ID.

The offline ARM fixtures exercise small, medium and large-memory shapes, definition
drift, rejected arbitrary execution, pinned templates, cross-job cancellation,
terminal status and ambiguous start outcomes. These are contract tests, not native
capacity, identity, network, timeout or admission-accounting receipts.

## Authority and remaining integration

Microsoft documents that `Microsoft.App/jobs/start/action` permits an execution
template to replace the image and consume the job's configured secrets/identities.
Omitting `listSecrets` does not remove that authority. Treat the dispatcher as a
trusted execution principal, not a harmless read/start-only role. Untrusted clients
must use the approved-run broker; they cannot receive direct start permission.
This Python preflight cannot restrict a principal that calls ARM directly.

The accepted-definition GET and start are not an atomic transaction. Before
enablement, use the existing serialized release/desired-state ownership contract
to prevent concurrent job/identity updates; native qualification must exercise
this race and detect drift. An application-side hash alone is not an Azure IAM
enforcement claim. Supply attached/federated authentication with bounded refresh;
do not persist a developer credential in control or job images.

Next P7.4 slices:

1. Add explicit dev/stage/prod roots, private managed environment/networking, ACR
   and scoped identities. Declare qualified workload profiles for all three
   existing shapes; do not silently fit 8 CPU/32 GiB into an unqualified
   consumption profile. Pin accepted image/configuration records in desired state.
2. Provision shared PostgreSQL admission, TLS/CA and secret references, approved
   database egress, remote logs and budget/capacity boundaries. Separate market
   inputs, Airflow metadata and admission state.
3. Wire the tested client into Airflow, manual CLI and research lifecycle adapters,
   retaining durable submission intents, reconciliation, cancellation/log/result
   semantics and serialized releases. Remove ACI only after the replacement passes
   its shared contracts; no new default selector is introduced by this slice.
4. Run the native six-case success/failure/retry/started-timeout matrix, every class,
   allow/deny, actual output/log verification, shared quota/concurrency and outage
   recovery. P7.5 then qualifies operating metrics, release, rollback and restores.

No Azure credential/account setup or paid rollout is implied. Provider maturity
remains experimental and P7.4/P7.5 remain incomplete.

## Sources checked

- [Container Apps Jobs and permission boundaries](https://learn.microsoft.com/azure/container-apps/jobs).
- [Jobs Get, 2025-07-01](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs/get?view=rest-resource-manager-containerapps-2025-07-01).
- [Jobs Start, 2025-07-01](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs/start?view=rest-resource-manager-containerapps-2025-07-01).
- [Execution List, 2025-07-01](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs-executions/list?view=rest-resource-manager-containerapps-2025-07-01).
- [Stop Execution, 2025-07-01](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/jobs/stop-execution?view=rest-resource-manager-containerapps-2025-07-01).

## Private deployment and integrated workflows — 2026-12-24

The private foundation and dispatch integration are implemented. This is an
experimental implementation, not native Azure acceptance. The existing ACI
service remains the default until a reviewed configuration explicitly selects
`RP_AZURE_BATCH_SERVICE=container-apps-jobs`; unknown selectors and missing
contracts fail. A selected Jobs failure never falls back to ACI.

`terraform/azure/jobs-platform` provisions a dedicated environment VNet, delegated
runtime/database subnets, private endpoints and DNS for Premium ACR, ADLS and Key
Vault, peering to the existing private controller network, an internal Container
Apps environment and a D16 workload profile bounded to two nodes. Default egress
is denied; the documented Microsoft platform service tags, private service
endpoints, admission PostgreSQL and explicitly approved narrow data endpoints
are allowed. No application ingress or public data endpoints are created.

Admission uses a separate PostgreSQL 16 Flexible Server with Entra-only auth,
verify-full TLS and no password in configuration or Terraform state. Production
adds zone HA, geo backup and a fourteen-day recovery window. Workers have distinct
user-assigned identities, private registry pull and container-scoped artifact/
scratch rights. A synthetic release probe has only scratch object rights and no
admission role. Optional research has its own image, identities and definitions
for all three resource classes. Backups are outside worker grants. No runtime
identity receives schema DDL, quota-charge update, attempt deletion or role grants.

The dispatcher role is assigned to each exact job, with read/start/execution-read
and the documented specific-execution stop action. It has no definition writes,
IAM grants or secret reads. **Start is trusted code-execution authority**: direct
ARM callers can override templates and use the job identities. The Python wrapper
is not an IAM restriction on another direct caller. Only the approved dispatcher
may hold that role. An optional publisher gets AcrPush on this registry only.

Use the explicit roots under `terraform/live/azure/{dev,stage,prod}` and their
backend/variable examples. Each environment has a different state key. State must
already use a private Azure AD authenticated account with versioning/soft delete
and restricted administrator access. These roots complement the existing Azure
controller/metadata deployment; they do not migrate or destroy legacy ACI state.
The private runner/operator must reach the peered endpoints before planning.

Deployment order:

1. Review real subscription, region, peering, address ranges, owner group, private
   publisher, backend and immutable image coordinates. Run `terraform init` with
   the selected backend, then save and review a plan with `enable_jobs=false`.
   Review the always-on PostgreSQL, Premium ACR, private endpoints, network, log
   ingestion and potential two-node D16 costs before any apply.
2. Provision the foundation through the normal approved infrastructure workflow.
   Mirror the reviewed images into this environment's private ACR from a private
   publisher. Export `terraform output -json admission_contract` to a private
   operator file. No application jobs or start grants exist at this point.
3. From the private network, sign in as the Entra owner group and run
   `python -m ctl.azure_sql --contract ADMISSION.json --ca-bundle CA.pem`.
   It binds worker object IDs in the `postgres` database, verifies ordinary role
   attributes/memberships, commits those roles, then initializes admission tables
   and exact DML grants in `admission`. Existing roles require explicit mapping
   review; a partial owner bootstrap requires inspection before retry. It never
   resets a password, automatically repairs a mapping or records a token.
4. Use the output worker names/client IDs to prepare approved reader, audit,
   quarantine and derived profiles. Their owners must grant the corresponding
   database privileges separately; the admission owner cannot grant market data.
   Where identities differ, use `runtime_environment_by_class` and
   `research_environment_by_class`; these reviewed profiles override shared
   defaults for that class. Controller profiles are never substituted for worker
   profiles by a run request. Azure PostgreSQL sources support `azure_identity=true` plus an explicit
   `azure_managed_identity_client_id`, with no password reference. Each new
   connection obtains a token using only that attached managed identity. Artifact
   I/O likewise selects the explicit identity through adlfs.
5. Plan/review `enable_jobs=true` with the final non-secret profiles and mirrored
   images. The definitions use immutable digest references, fixed entrypoint,
   exact class resources, one replica, class deadline plus termination grace and
   zero provider retries. Keep definition changes serialized with submissions;
   ARM does not provide an atomic GET-and-start acceptance transaction.
6. Export `terraform output -json job_inventory` and retain a GET snapshot of each
   exact job using the pinned ARM API. `python -m scripts.azure_jobs_contract
   --inventory INVENTORY.json --definitions SNAPSHOT_DIRECTORY --output CANDIDATE.json`
   makes a candidate fingerprint contract; it makes no cloud calls and does not
   approve or enable anything. Review every snapshot and candidate, including
   identities, environment, registry, image, resources, arguments and profiles.
   Research also needs an actual pinned request test before acceptance. Place the
   approved single-line JSON in `RP_AZURE_JOBS_CONFIG` in the reviewed runtime
   overlay, then render configuration through the existing controller Terraform
   outputs. The batch service selector and accepted contract enter its fingerprint.

The contract has `schema_version=1`, `log_workspace_id` and a `jobs` map containing
`small`, `medium`, `large-memory`, `probe` and optional `research-<class>` entries.
Each entry has `resource_id`, `definition_sha256`, `image` (`repository@digest`),
`class_name`, `environment`, `storage_uri`, `scratch_uri` and `kind` (`batch`, `research` or `probe`). Terraform
inventory is not an accepted contract: fingerprints bind observed ARM definitions,
not guessed provider serialization.

Scheduled DAGs select the local `AzureJobsOperator`. It templates arguments and
approved per-run parameters, persists intent in the control log volume before
one start, records the exact execution ID, polls bounded states and cancels that
execution on kill/deadline. Automatic resubmission is disabled. Even if a DAG requests a task retry, existing
intent blocks another start until an operator reconciles it. Known-failure retry
orchestration remains a native acceptance item. Existing intent also blocks a
manual replay until it is reconciled. CLI manual runs persist
intent under `.runtime/azure-intents` and print its path before the API call:

```sh
ctl run build_pnl --date 2026-12-20 --remote
ctl azure status EXECUTION_ID --resource-class medium
ctl azure logs EXECUTION_ID --resource-class medium
ctl azure cancel EXECUTION_ID --resource-class medium
```

A cancellation response means `cancelling`; observe terminal status separately.
Execution IDs must belong to the exact accepted job. Status reads one bounded
history page; missing/duplicate/unknown rows are unknown, never success. Logs use
the configured workspace, exact execution replica prefix, a one-day window and at
most one hundred bounded messages. They may lag ingestion; logs are not a success
receipt. `ctl research submit/status/logs/cancel` uses the same client and its
existing durable receipt workflow, with a dedicated research image/policy and
per-class accepted definition. Static policy, storage, identity and admission
configuration cannot be overridden by a request. Release image verification and
the synthetic scratch probe use Jobs too, without ACI fallback.

A timeout, lost acknowledgement, 202 response without an exact ID or a malformed
start response leaves a durable unresolved intent. Stop and reconcile the native
execution inventory and matching request with the operator; do not delete an
intent or replay a start merely because its ID is missing. No success, duplicate
safety, cancellation or quota refund is inferred from a client disconnect.

Offline evidence includes eight Terraform mock-provider contracts, validation of
all live roots, frozen Azure client tests, real Airflow adapter tests and the full
reference regression suite. Native network/DNS, identity refresh, image pulls,
class capacity, admission concurrency/fail-closed behavior, request provenance,
logs, failure/timeout/cancel/retry, PostgreSQL restore and cost/load evidence remain
P7.4 acceptance. No cloud apply or paid Azure execution was performed for this
implementation.

References: [workload-profile NSG requirements](https://learn.microsoft.com/en-us/azure/container-apps/firewall-integration),
[Jobs permissions](https://learn.microsoft.com/en-us/azure/container-apps/jobs),
[managed-identity PostgreSQL authentication](https://learn.microsoft.com/en-us/azure/postgresql/security/security-connect-with-managed-identity),
[object-ID role mapping](https://learn.microsoft.com/en-us/azure/postgresql/security/security-manage-entra-users),
[execution log queries](https://learn.microsoft.com/en-us/azure/container-apps/jobs-get-started-cli?pivots=container-apps-job-manual).

The storage resource has a narrowly scoped Trivy AVD-AZU-0010 exception: that rule
expects a trusted Microsoft-services bypass, while this account accepts private
endpoints only and disables public network access. The infrastructure tests retain
those boundaries; no global scan suppression or public bypass is added. Provider
lockfiles include signed-package hashes for all five host architectures, including
Linux CI's cached-provider verification.

Artifact roots are part of each accepted job identity and checked against its ARM
snapshot before starting. Batch classes must agree; the scratch probe uses scratch
only; research classes agree on their separate report root. Generated
`RP_AZURE_JOBS_*_URI` references route controller verification and notebook research
receipts to those roots. Feed placement keeps its existing configuration.
The existing controller receives Storage Blob Data Reader on only the new private
artifact and research containers, as approved on 2026-12-24. No additional operator
principals, backup access or write privileges are granted.

Deployed services explicitly select managed-identity authentication and use their
own role's client ID from the existing Terraform identity output. Native controllers
use the operator's noninteractive DefaultAzureCredential chain with managed-identity
probing excluded. `RP_AZURE_CONTROLLER_AUTH` is operator-only and never forwarded to
workers. An operator still needs separately approved Azure permissions; configuring
a client does not grant them. Worker database/storage auth has no developer fallback.


## Native qualification preparation — 2026-12-24

The official CLI is authenticated to the operator-selected tenant/subscription.
Initial read-only inventory found no existing resource groups, private controller VNet,
Jarvis Entra owner group or managed identities. Registering only `Microsoft.App`
changed the East US managed-environment quota from zero to one. Regional profile
inventory is not a successful job-placement receipt.

The large-memory class still requests exactly 8 CPU and 32 GiB. The dedicated
profile is now D16, leaving room for Azure's reserved platform resources. D8's
nominal 8 CPU/32 GiB is not fully allocatable to an application. See Microsoft's
[resource consumption contract](https://learn.microsoft.com/azure/container-apps/workload-profiles-overview#resource-consumption-and-scaling).
The two-node maximum is a proposed capacity ceiling requiring cost review before
apply; this change has not allocated nodes.

The [qualification bootstrap](../terraform/live/azure/qualification/README.md)
was applied to the initially empty East US subscription from a reviewed 78-create
plan, with no updates/deletes or jobs/start grants. The private network, registry,
storage, vault and identities were created; database/environment provisioning
encountered the native restrictions below. It creates the private foundation,
separate controller/publisher identities and a database-owner group containing
only the authenticated existing operator. Its two mock contracts verify this
scope and reject a different initial operator. Provider locks cover all five
host/CI platforms. The explicit publisher switch also permits an identity created
in the same plan without an unknown Terraform resource count.
Temporary runner access remains unapplied. The initial protected local state must
move to the private authenticated backend before jobs are enabled.

The operator approved a $250/month Azure ceiling. The qualification root reduces
the D16 maximum to one node, keeps its minimum at zero, and caps Log Analytics at
0.1 GiB/day. The [qualification policy](../config/operations/azure-qualification.v1.json)
reserves at most 20 node-hours/month and 12 temporary access hours, stops expansion
at an estimated $225/month, and enables no automatic workload schedule. These are
operator execution limits; Azure budget alerts are not a real-time hard billing
cap. Check accrued cost and committed baseline before each qualification run.
Persistent registry, database, private endpoints and management charges must fit
the ceiling independently of compute. Retire temporary access resources after
qualification and leave job nodes scaled to zero.

`azure_release_qualification` is a paused, manual-only staging DAG. It runs the
three accepted classes, controlled failure, one known-failure retry and timeout;
it serializes tasks and allocates 24 GiB in the large-memory probe. A timeout
receipt is valid only if ARM proves the worker started before cancellation and
later reached a terminal state. Expected failures leave the DAG red: overall DAG
success is not acceptance. Verify exact execution IDs, native logs, immutable
output checksums, worker identity/network allow/deny, charged quota without refund,
concurrency, outage/recovery and release/restore evidence independently.

The Airflow adapter defaults to zero retries and permits at most one opt-in retry.
A second durable intent requires a matching request/definition and an exact ARM
execution status of `failed`. A lost acknowledgement, submitting intent, running,
unknown, successful, cancelled or cancelling execution cannot be retried. The
first intent is retained; a repeated second attempt cannot submit again. Changes
in the synthetic retry attempt counter are the sole request-hash exception.

Native provisioning found that the Free Trial subscription has zero dedicated
D-series environment quota and PostgreSQL provisioning is explicitly restricted
in East US. The provider rejected the proposed dedicated profile and returned an
empty allowed PostgreSQL version list. These are provider acceptance blockers.
The initial DNS allow used a deny-only service tag; it now declares the Azure DNS
virtual IP on port 53. Foundation creates an empty v2 environment before its
16-core quota request. Enabled jobs still require D16; none uses Consumption.
The operator authorized scoped capacity/access requests under the $250/month
ceiling. No native execution, database bootstrap, image publication or
quota/concurrency qualification has occurred. P7.4 and
P7.5 remain open until the native evidence passes.

## Native qualification checkpoint — 2026-12-25

The recovered foundation contains 75 managed Terraform instances, including the
empty private Container Apps environment. The operator approved upgrading the
existing subscription to Pay-As-You-Go with included Basic support under the
$250/month operating ceiling. ARM confirms the new offer and removal of the
trial spending limit. Azure automatically provides 200 general-purpose cores;
qualification still permits only one D16 node, with current usage zero. No job or
dedicated node is enabled. PostgreSQL server, database and
Entra administrator provisioning remain blocked by the regional access restriction.
The provider-confirmed state is retained locally with directory mode 0700 and
state/backup files mode 0600; retain that authoritative state through recovery.

The operator approved two scoped requests: sixteen general-purpose environment
cores and East US access for PostgreSQL 16/B1ms/32 GiB. Both Support API operations
were initially accepted asynchronously, then failed with `InvalidSupportPlan`
because the subscription had Free support. No support cases were created by
those operations. The approved offer upgrade satisfied the core requirement
without a quota increase request. PostgreSQL remains explicitly region-restricted
after provider registration refresh; its portal access request is still pending.
Retain actual case numbers or approval readbacks privately. Included Basic support
does not satisfy the Support REST API's paid-plan prerequisite. An accepted HTTP
response is not a quota grant. Further billing/support-plan changes require a
separate reviewed decision.

The [temporary access root](../terraform/azure/qualification-access/README.md)
provides separate private controller and publisher runners, their existing
identities, Bastion-only SSH and a reviewed retirement deadline within twelve
hours. Three mock contracts check identity separation, private ingress and the
lifetime bound. This root is deliberately unapplied while capacity is blocked;
no idle Bastion or VM charges are needed to wait for Azure. Its TTL tag does not
automatically destroy resources. Once prerequisites pass, review cost and the
saved plan, migrate persistent state, provision temporary access, publish the
exact scanned image, bootstrap the private admission ledger, then collect the
native Airflow/CLI/research, network/identity, failure/cancel/retry and restore
receipts. None of those live acceptance rows is inferred from offline tests.
