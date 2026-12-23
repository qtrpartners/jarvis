# AWS staging contracts (P7.2)

The [versioned cases](../config/operations/aws-staging-contracts.v1.json) define
native acceptance. Local SDK fixtures, Terraform mocks, role tests on disposable
PostgreSQL, host-recipe validation and image smoke tests are preparation evidence.
AWS remains experimental until actual native results and ownership are accepted.

## Protected image publication

The manual `aws-staging-publication.yml` workflow runs only from this repository's
main branch after CI passes for that exact commit. It uses the protected
`aws-staging` environment and its scoped OIDC publisher role. Before an approved
publication, set `AWS_STAGING_ACCOUNT_ID`, `AWS_STAGING_REGION`,
`AWS_STAGING_IMAGE` and `AWS_STAGING_PUBLISH_ROLE` as non-secret environment
variables. The workflow requires the exact regional `jarvis-stage/base` ECR
repository and `jarvis/stage/jarvis-stage-publisher` role for that account.
Bootstrap trust must use the repository's observed OIDC `sub_claim_prefix`,
including immutable owner/repository IDs when enabled. Preserve that setting
and the exact staging environment; an authentication failure does not authorize
switching subject formats, accepting wildcards or broadening publisher access.

It builds one Linux x86_64 AWS image, smokes every runtime role by digest, enforces
the vulnerability policy, then signs and attests that digest. The release manifest
records `image.cloud=aws` and requires AWS smoke success; GCP smoke output cannot
qualify an AWS release. Keep the release artifact and verify the exact publisher
workflow identity and provenance before consuming the candidate. A publication
does not deploy the platform or qualify native contracts; AWS acceptance still
requires the gates below. Existing GCP workflows retain their own boundaries.

## Execution and evidence

Record an approved window, operator, account/region, source commit, signed image
digest, exact Batch definition revision and rendered configuration fingerprint.
Review cost, rollback, private operator access, source-fixture ownership and
cleanup. Use only approved cloud/local database connections for raw or derived
market inputs. A separately scoped synthetic database fixture may qualify staging
contracts but cannot stand in for approved real market data or close Phase 6.

Environment-owned credential containers can be declared with
`data_access_secret_names_by_role`. They are constrained to the environment's
`data-access/` namespace and exact reader roles; Terraform contains metadata and
exact secret grants only. The approved database owner creates distinct read-only
source and isolated admission-test users, then publishes credential values outside
Terraform. Keep quota-exhaustion exercises in an isolated database so the actual
staging ledger's remaining daily budget is unaffected. Runtime overlays can bind
the approved source profile; controller dispatch carries it into each worker.

For operator SQL initialization through SSM remote-host forwarding, retain the
contract's RDS hostname and `verify-full`; libpq `PGHOSTADDR=127.0.0.1` selects the
local TCP route. `ctl.aws_sql --operator-port` and `--operator-ca-bundle` bind only
the operator connection. Published application secrets retain the runtime RDS
hostname, port 5432 and image CA path. Never disable hostname or CA validation to
make a forwarded connection work.

Managed RDS owners are not PostgreSQL superusers. Runtime-role initialization
creates an ordinary role, rejects existing administrative attributes or role
memberships, then sets only the permitted login/password/non-inheritance flags.
It verifies every administrative flag remains false afterward. Explicit
NOSUPERUSER/NOREPLICATION clauses can themselves require superuser rights even
when the requested value is false; do not grant broader owner privileges to
make those clauses work. Qualify initialization with a non-superuser database
owner, not only a disposable PostgreSQL superuser.

The metadata migration writer needs TEMPORARY on its metadata database as well
as CREATE on its existing public schema: the locked Airflow migration graph
uses a session-local pg_temp function. Grant TEMPORARY only for metadata, keep
database CREATE/role administration denied, and keep admission writers without
temporary-object permission. Qualify the full PostgreSQL migration graph and
resumption after a denied temporary-object step without resetting the database.

Secrets Manager automatically assigns AWSCURRENT to a secret's first version,
even when AWSPENDING is requested, and cannot completely remove AWSCURRENT.
Keep all consumers stopped during bootstrap. For an empty container, prepare the
credential in operator memory, commit its SQL role/grants, then publish the first
version. If publication fails before a version exists, an approved retry may
reinitialize the still-unpublished role. Reuse any retained current/pending value
from interrupted older initialization; reconcile SQL before clearing AWSPENDING.
Reject concurrent secret replacement. See [PutSecretValue](https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_PutSecretValue.html)
and [UpdateSecretVersionStage](https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_UpdateSecretVersionStage.html).


Control, research, notebook and Batch identities must read the same admission
writer secret. These grants exclude the managed owner credentials. The admission
database accepts all four actors' security groups; the notebook permits PostgreSQL
only to the accepted private subnets. Read back the actual notebook egress rules
and prove both the writer-secret read and TLS connection before native dispatch.

The six `provider_contract_*` DAGs are manual and initially paused. Temporarily
unpause only the current case, trigger it through the control API with a unique
safe `probe_id`, retain the DAG/task/try IDs and restore its paused state. Keep
business schedules paused. Read native Batch job IDs from task/provider evidence
and match the command run ID and probe environment to that exact DAG run.

| Case | Required observation |
|---|---|
| success small/medium/large-memory | real worker and downstream verification succeed using the catalog CPU/memory/timeout, exact image/role/profile and retry-layer policy |
| large-memory | native request is 8 vCPU/32 GiB and the actual synthetic process touches 17408 MiB; output records that allocation |
| failure | one controlled failed native attempt; downstream verifier does not succeed and no completion marker appears |
| retry | first native attempt fails, second succeeds; provider retry attempts stay 1 and both admission charges remain |
| timeout | a started worker sleeps; the 120-second controller deadline invokes provider termination, native terminal state is failed and no completion marker appears |

The timeout case tests controller cancellation, not the full 30/60/120-minute
class work deadline. A queued job that never starts is insufficient timeout-work
evidence. Missing/late terminal state, uncertain job association or missing
admission receipt fails the case. Retain cancellation reservations until the
ledger's normal reconciliation/expiry rules apply; never refund failed work.

For every case, read back `DescribeJobs`: account/queue, exact definition revision,
image, attached role, resource requirements, attempt timeout, retry settings,
environment/class/cost labels and non-secret admission profile must match the
accepted deployment. Record start/stop times, terminal status and exit reason.
Read the actual CloudWatch stream and correlate its `RESOURCE_ATTEMPT` identifier
with PostgreSQL. Preserve raw private logs only in the approved evidence store;
publish only bounded results/identifiers, never secret values or market rows.

Success requires actual `_SUCCESS` and `result.json` bytes under the unique
`integration/provider_probe/dt=<date>/probe_id=<id>` partition, valid metadata,
nonempty output and the downstream verifier result. Failed/timeout cases require
confirmed marker absence, not an object-store access error mistaken for absence.

## Additional native gates

- Prove each role's intended storage and secret reads/writes, then demonstrate
  denied cross-environment dispatch, backup/market-file access and unapproved
  secret access. Submission tagging must work without allowing relabel/cancel of
  another environment's jobs; qualify AWS's actual tag-on-create context. Do not
  broaden cancellation/tag permissions to make a failed gate pass.
- Confirm worker/control image pulls, remote S3 Airflow logs and CloudWatch Batch
  streams traverse the reviewed private paths. Confirm default routes and public
  workload addresses are absent. Check RDS is private/encrypted/protected.
- Verify PostgreSQL hostname/CA validation and reject a wrong hostname, wrong CA,
  missing credential, unavailable database and missing admission schema. Confirm
  all classes share one environment ledger and the writer cannot administer it.
- Exercise concurrent admissions, aggregate CPU/memory and daily quotas, a real
  outage and retry/recovery. Compare every attempt's immutable reserved envelope
  with the catalog; failed/timeout charges must remain. The existing shared
  admission conformance suite defines those state transitions.
- Use an owned synthetic PostgreSQL fixture to test approved data-access profiles
  and database consumption from native identities. Retain query/provenance and
  source approval references without copying rows into operational evidence.
- Verify host architecture, AMI manifest, CA file and accepted container digest,
  control/schema health, replacement behavior and an idempotent Terraform plan.
- Keep the ledger's `rds.force_ssl=1` apply method explicit. AWS can report
  `pending-reboot` for a dynamic parameter in a newly attached group even when
  its instance is already `in-sync`. Match that native method and prove the next
  plan has no parameter change; the metadata alone does not establish that a
  running database needs a reboot. Never apply repeated method-only updates to
  conceal a failed idempotence gate.
- Finish with actual costs and owned-resource cleanup readback. State, protected
  SQL, backup/EFS retention and continuing endpoint/storage/key charges need an
  explicit disposition. No implicit deletion-protection override or production
  promotion is authorized by a staging test.

Record each gate as passed, failed or unqualified, with native resource IDs,
timestamps and limitations. Close P7.2 only when all required native gates pass;
local preparation alone cannot change provider maturity. P7.3 adds release,
observability and isolated recovery acceptance.
