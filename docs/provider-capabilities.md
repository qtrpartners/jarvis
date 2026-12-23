# Provider capabilities and qualification

Status reviewed 2026-12-22. Phase 7 engineering is authorized in parallel with
Phase 6 live acceptance. The current [project plan](../PRODUCTION_PLAN.md) is the
delivery authority; this matrix records evidence boundaries.

`experimental` means implementation and local contracts exist. `staging` requires
native execution and operational evidence in a named staging environment.
`production` requires independent acceptance against production-plan section 5,
including operations, access, recovery and release controls. A working adapter or
Terraform module alone does not qualify a provider.

| Capability | GCP | AWS | Azure |
|---|---|---|---|
| Provider maturity | staging; full production acceptance open | experimental | experimental |
| Mandatory research/IDE expansion (P8/P9) | planned; existing P5.8 local functionality credited | planned; native expanded qualification required | planned; native expanded qualification required |
| Native environment evidence | private staging control, notebook, synthetic jobs and recovery exercises; limited earlier production release/rollback receipts | no Phase 7 native qualification receipt | no Phase 7 native qualification receipt |
| Batch service | Cloud Run Jobs, three named classes | Fargate Batch, one definition with per-class overrides | ACI; Container Apps Jobs replacement/qualification pending |
| Runtime contract tests | local contracts and native staged success/failure | actual locked Airflow operator/hook with SDK fixtures: all three classes, timeout envelope, retries, tags, shared profile, terminal success/failure | local dispatcher fixtures; native reliability and service migration pending |
| Shared admission | private PostgreSQL staging ledger; isolated backup restore/reconciliation completed | protected RDS module, owner initializer, verified profile and exact secret permission; native database/network/CA tests pending | runtime supports shared profiles; provider provisioning/qualification pending |
| Data access | generic cloud/local database plugins; real source/model approval open | same generic database plugins; native source access pending | same generic database plugins; native source access pending |
| Storage and identity | distinct storage boundaries; native environment configuration and recovery evidence | Terraform storage/IAM mocks; submission, tagging and cancellation constrained to environment resources/tags; native allow/deny and restore pending | Terraform storage/identity mocks; native allow/deny and restore pending |
| Hosts and image | pinned qualified staging host and signed application digest | ECR digest and account-owned exact AMIs; pinned offline x86_64 host recipe; native image/host qualification pending | host and image qualification pending |
| Secrets | attached identity and versioned private staging references | attached worker role, exact ledger secret ARN and optional KMS conditions; native rotation/key-policy/CA delivery pending | attached identity/key-vault implementation; native qualification pending |
| Observability | live custom metrics, dashboards and scheduled synthetic canaries; critical paging deferred | native metrics, dashboards, alerts and scheduled canaries pending | native metrics, dashboards, alerts and scheduled canaries pending |
| Releases | GCP staging publication, signed image and recovery workflows | image-only revision preservation tested; exact accepted-revision selection, OIDC and native promotion/rollback pending | native publication/promotion/rollback pending |
| Recovery | isolated managed SQL, object, state, notebook disk and ledger exercises recorded privately; full-service acceptance remains bounded | native SQL/PITR, object, state, notebook/EFS and ledger recovery pending | native SQL, object, state, notebook and ledger recovery pending |
| Environment guardrails | explicit dev/stage/prod roots and reviewed GCP guardrails | explicit bootstrap/live roots, protected state, private endpoints and budget monitor implemented; native qualification pending | legacy provider root; explicit live roots, budgets and native guardrails pending |

All raw and derived market inputs must come through an approved cloud or local
database connection. Provider parity introduces no vendor API or market-file input
fallback. Object storage remains an output, artifact, log and recovery boundary.
The operational admission ledger is capacity state, separate from market data and
Airflow metadata.

All research-roadmap additions, per-user collaboration, and desktop/browser IDEs
are mandatory for full project completion as of 2026-12-22. See the
[research delivery matrix](required-research-delivery-plan.md) and
[IDE version survey/delivery plan](ide-integration-project-plan.md). Each provider
must qualify the expanded contract independently; this scope update changes no
provider maturity or retained acceptance receipt.

## Evidence needed to advance AWS

1. Record a non-secret private staging configuration: account, region, operator and
   GitHub OIDC roles, remote-state location, approved VPC/subnets/endpoints, budget
   owner/ceiling, immutable host/image references and architecture, CA distribution,
   admission database profile and secret/key references. No passwords or access
   keys belong in a repository or approval reply.
2. Review a concrete staging plan with spending, replacement, rollback and cleanup
   scope. Qualify private image pulls, logs, secret reads and PostgreSQL TLS from
   every enabled worker identity; demonstrate denied cross-environment access.
3. Run the shared contracts natively. Verify actual output bytes/markers, job
   success, controlled failure, timeout, retry, large-memory execution and shared
   admission accounting. Retain failed-attempt charges and prove outage denial.
4. Qualify release selection, rollback, canaries, alerts and isolated recovery.
   Record exact commit, image, configuration, job/resource identifiers, UTC times,
   measured targets, costs and cleanup in the private operating ledger.
5. Have owners accept the evidence and update this matrix. Staging qualification
   does not waive any production operating-review requirement.

## Current limits

GCP's approved real market-data database/source/model, critical paging receipt,
accepted backup coverage and 30-day review remain open. The notebook canary path
uses an operator-owned local tunnel and depends on that operator machine remaining
online. It is bounded staging evidence. Previously recorded release and component
recovery receipts do not imply full production acceptance.

AWS P7.1 uses SDK fixtures and Terraform mocks with no native provisioning. Normal
worker profiles require a CA file in the accepted image. P7.2 now bundles a pinned
public us-east-1 RDS CA and defines a signed-image/host qualification gate. The
optional research worker retains a separate reviewed runtime profile and identity;
its native admission and data entitlements are part of P7.2 qualification. The
latest active AWS definition is still selected by name during legacy deployment;
an exact revision and serialized release/configuration ownership remain P7.3 work.
See the [AWS migration guide](../terraform/aws/README.md).

P7.2 remains active. Its manual DAGs and initializer are preparation tooling;
successful native execution, role/TLS negatives, a database-backed synthetic
source, shared quota/concurrency/outage checks and final cleanup must be recorded
before acceptance. MFA is deferred and AWS work remains preparation only until
the owner approves a concrete paid rollout scope.
