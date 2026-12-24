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
