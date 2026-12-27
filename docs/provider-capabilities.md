# Provider capabilities and qualification

Status reviewed 2026-12-27. Phase 7 engineering is authorized in parallel with
Phase 6 live acceptance. The current [project plan](../PRODUCTION_PLAN.md) is the
delivery authority; this matrix records evidence boundaries.

`experimental` means implementation and local contracts exist. `staging` requires
native execution and operational evidence in a named staging environment.
`production` requires independent acceptance against production-plan section 5,
including operations, access, recovery and release controls. A working adapter or
Terraform module alone does not qualify a provider.
AWS retains its experimental label under the approved bounded staging reviews;
an independent provider/production maturity decision remains open.

| Capability | GCP | AWS | Azure |
|---|---|---|---|
| Provider maturity | staging; full production acceptance open | experimental | experimental |
| Mandatory research/IDE expansion (P8/P9) | REX-002/003/004 staging component engineering, REX-005 native PostgreSQL and REX-006/007 managed Linux components qualified; [REX-008 integrated acceptance](research-integrated-acceptance-plan.md) in progress, dashboard prerequisite and native expanded P8/P9 remain open | planned; native expanded qualification required | planned; native expanded qualification required |
| Native environment evidence | private staging control, notebook, synthetic jobs and recovery exercises; limited earlier production release/rollback receipts | P7.2: six native cases and 13 additional gates; P7.3: all eighteen bounded staging gates accepted with private receipts | no Phase 7 native qualification receipt |
| Batch service | Cloud Run Jobs, three named classes | Fargate Batch, one definition with per-class overrides | ACI; Container Apps Jobs replacement/qualification pending |
| Locked research profiles / managed compute | [REX-003 staging engineering qualified](research-profiles-qualification-2026-12-27.md): core/quant/ml/gpu, native CPU/high-memory/L4 reproduction, idle/TTL/cancellation and retained shared charges; temporary cohort removed | core/quant/ml recipe and SDK CI only; native managed lifecycles pending, GPU v1 rejected | core/quant/ml recipe and SDK CI only; native managed lifecycles pending, GPU v1 rejected |
| Research governance / cost observability | [REX-004 GCP staging component engineering qualified](research-governance-qualification-2026-12-27.md); native synthetic access/recovery and corrected native-lifetime cost estimation (0.6071% against unchanged 10%); original failed counters retained, temporary resources removed, original charges/grants preserved; invoice/integrated production acceptance separate | PostgreSQL/runtime contracts in CI; provider-specific native qualification pending | PostgreSQL/runtime contracts in CI; provider-specific native qualification pending |
| Runtime contract tests | local contracts and native staged success/failure | all three classes execute natively; controller-driven success, failure, retry and started-worker timeout pass; output bytes/markers and native logs verified | local dispatcher fixtures; native reliability and service migration pending |
| Shared admission | private PostgreSQL staging ledger; isolated backup restore/reconciliation completed | protected RDS ledger; native TLS, concurrency/quota, outage denial/recovery and isolated PITR pass; all eighteen attempts and original-day charges reconciled unchanged | runtime supports shared profiles; provider provisioning/qualification pending |
| Data access | generic cloud/local database plugins; real source/model approval open | generic database plugins qualified against an owned synthetic PostgreSQL source; real source/model approval open | same generic database plugins; native source access pending |
| Storage and identity | distinct storage boundaries; native environment configuration and recovery evidence | native storage/secret allow-deny across five runtime roles and control dispatch negatives pass; owned object and isolated state restores pass | Terraform storage/identity mocks; native allow/deny and restore pending |
| Hosts and image | pinned qualified staging host and signed application digest | qualified account-owned x86_64 AMI and signed ECR digest; native worker architecture and temporary control replacement pass | host and image qualification pending |
| Secrets | attached identity and versioned private staging references | native attached-role allow-deny, owner-secret denial and pinned CA delivery pass; rotation/key-policy exercises remain separate | attached identity/key-vault implementation; native qualification pending |
| Observability | live custom metrics, dashboards and scheduled synthetic canaries; critical paging deferred | thirty current metric series, dashboard/35-alarm readback and scheduled healthy/fault/absence/recovery pass; notification actions disabled and critical paging deferred | native metrics, dashboards, alerts and scheduled canaries pending |
| Releases | GCP staging publication, signed image and recovery workflows | protected signed publication, serialized exact-revision selection, native promotion and timed rollback pass in bounded staging | native publication/promotion/rollback pending |
| Recovery | isolated managed SQL, object, state, notebook disk and ledger exercises recorded privately; full-service acceptance remains bounded | metadata/admission PITR with verified TLS and matching contents, owned object/both-state restores, scheduled notebook backup and notebook EBS checksum pass; EFS unqualified | native SQL, object, state, notebook and ledger recovery pending |
| Environment guardrails | explicit dev/stage/prod roots and reviewed GCP guardrails | 138 retained managed resources; both final plans zero-change, unchanged state versions, original hosts stopped/protected and owned temporary resources/clone secrets removed; billing attribution pending | legacy provider root; explicit live roots, budgets and native guardrails pending |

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
legacy name-based deployment path is superseded by P7.3's exact accepted revision
and serialized release/configuration ownership in the qualified staging path.
Native baseline/candidate promotion and timed rollback now have private receipts;
this does not accept production release operations.
See the [AWS migration guide](../terraform/aws/README.md).

P7.2 is complete in the approved synthetic staging environment. The private
operating ledger records six actual cases, all 13 additional gates, the signed
image/qualified host, current SQL schema, role/TLS negatives, shared admission,
temporary control replacement and final cleanup/state checks. It preserves earlier
failed attempts, immutable quota charges and the disclosed operator receipt
serialization exception. Originals are stopped/protected; temporary compute is
removed. Cost estimates remain provisional pending complete provider billing.
P7.3 [operations, exact-revision releases and isolated recovery](aws-operations.md)
completed its approved synthetic staging scope at 16:16 UTC on 2026-12-24, with
all eighteen native gates accepted under explicit solo-operation/engineering
delegation. Earlier attempts, failed charges, actual observation times and the
protected-stop gap remain visible in the private ledger. The metric and PostgreSQL
recovery corrections are merged with all eleven main checks passing. Metadata
and admission PITR verified full TLS and matching contents in about 24/27 minutes;
all eighteen admission rows and original UTC-day charges remain unchanged.
Actual scheduled recovery returned both failed/missing alarms to OK. Six canary
jobs across the reviewed attempts are retained as evidence; operational schedules
are paused with the original hosts intentionally stopped/protected after cleanup.
Both owned clones and their managed secrets are absent, source SQL is protected,
both final plans have zero changes and accepted state versions are unchanged.
The combined conservative upper is USD 9.35 within USD 10; invoice attribution
remains pending. AWS stays experimental. Independent maturity/production acceptance,
paging, MFA, real-market source/model approval and expanded research/EFS
qualification remain open. Further paid changes require their own reviewed scope.
