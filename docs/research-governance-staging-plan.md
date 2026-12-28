# REX-004 bounded staging qualification plan

Status: user approved execution on 2026-12-27 with the USD 5 ceiling. The original
execution stopped on a **13.6% counter-based discrepancy against 10%**. Subsequent
authorized read-only reconciliation corrected the measurement method to complete
native container lifetime; **0.6071% passes the unchanged 10% gate**. Original failed
receipts remain unqualified, and all owned resources are removed. See the
[qualification record](research-governance-qualification-2026-12-27.md). Scope is component engineering
in `qtr-jarvis-stage/us-central1`, using owned synthetic publications only. The
accepted notebook image, configuration and hosts remain unchanged. Both mandatory
five-day pilots and their schedules were withdrawn on December 28; technical and
owner acceptance remain required.

## Resource and authority scope

| Temporary resource/action | Boundary and cleanup |
|---|---|
| One frozen GCP core candidate | Build the exact reviewed commit with the existing lock/recipe in Cloud Build; required signed provenance, SPDX and existing HIGH/CRITICAL fixable-vulnerability/secret gate; remove candidate after evidence preservation |
| Build services/identity | Temporarily enable Cloud Build/Container Analysis only if initially disabled; one builder SA with logs, repository write and own source/evidence object-prefix permissions; no database/secret access; restore baseline API state and remove all bindings/identity |
| Three Cloud Run Jobs / three workload SAs | One trusted controller plus independent Alice/Bob actors; one task, no retries, 1 CPU/2 GiB each, pinned exact candidate, existing approved private network; actor deadline 300 seconds, controller 900 seconds; remove jobs/bindings/SAs |
| Three owned PostgreSQL databases | Unique `rex004_` authority, synthetic source and isolated audit-restore target on the existing staging SQL instance; no new SQL instance, production source or baseline database replacement; drop owned databases only |
| Temporary owner LOGIN | Separate throwaway owner-capable login for the reviewed bootstrap, read projection, restore/revocation and cleanup; credentials remain in operator memory over the existing IAP/verified-TLS path, never in a workload or repository; remove afterward; existing passwords unchanged |
| Individual SQL roles and secret versions | Separate authority, read-only source, append-only legacy audit and optional own-charge observer roles; an operations-only observation role; random per-role passwords, actor-specific secret IAM, no keys; remove all owned roles/secrets/bindings |
| Optional actual admission projection | Add only the packaged own-charge identity map/view and per-user SELECT grants, if names are absent; use the existing owner role; preserve every original reservation, scope policy and worker grant; remove only temporary projection objects/observer grants |
| Own object prefixes | Source/build reports and approved/denied export probes under unique `rex004/` prefixes in existing staging scratch/registry; condition grants to exact source/evidence/individual-export boundaries; delete only owned objects/packages after hashes/receipts are retained |

No administrative SQL credential is delivered to an actor, controller or builder.
The controller alone can use the existing admission-writer reference through a
reviewed temporary secret grant; individual actors cannot retrieve it or each
other's secrets. Controller run/view grants are scoped to the two owned actor jobs.
It cannot override their configuration. Actor export access is limited to its own
owned output prefix. Source and audit IAM are additional to native SQL grants/RLS.

## Acceptance sequence

1. Record initial API/IAM/resource state, exact source/lock/image references and
   live shared capacity. Stop on a name collision, unexpected privilege, unavailable
   trust chain, unreviewed source, active incompatible work or insufficient quota.
2. Build/scan the candidate, retain full provenance/SBOM/scan hashes and native
   profile/UID smoke checks. No runtime installs or accepted-runtime promotion.
3. Create the isolated authority/source/restore databases and individual roles.
   Seed only the maintained synthetic publisher, classified projections, explicit
   per-user grants, licensed denials and exact reviewed fixture approvals.
4. Start the trusted controller and acquire full shared reservations before each
   owned execution. Never retry an ambiguous submission or refund a failed/short
   attempt. Preserve unresolved leases until actual native state is reconciled.
5. Actor checks: verified-TLS published queries and source/actor/environment/field
   denial; native write/private-view denial; real approved GCS export, bulk and
   changed-destination denial; actual other-secret/other-export-prefix IAM denial;
   corrupted-publication quality rejection; scoped freshness/quality/storage and
   actual own-charge observability. Bob's separately classified source is allowed
   only to Bob's native identity.
6. Alice holds a source session after emitting a safe ready marker. The operator
   uses the tested owner revocation path; verify existing session termination,
   NOLOGIN/new-query denial, immutable receipts and continued Bob functionality.
7. Back up row-free audit to a private operator file, retain its trusted hash,
   restore into the empty owned target and verify every row/digest/RLS. Prove
   tampering, wrong environment and nonempty targets are rejected.
8. Retain native per-job create/Started-condition/completion and exact allocation,
   actual cgroup measurements and authentic Cloud Monitoring delta billable time.
   Each temporary job has a unique name and single execution: the native metric
   lacks a per-execution label. Wait at least the documented 60-second sample plus
   120-second visibility period and retain actual intervals. Sampled counters must
   reconcile to complete container coverage before supplying billing units; never
   infer missing intervals or convert one duration into unreported resource units.
   The corrected CPU qualifier uses native Started plus a matching system exit
   event, exact native allocation/image/attribution and a complete single-attempt
   window under the documented job instance-lifetime pricing contract. Compare the
   independent process allocation estimate with that native lifetime estimate;
   relative error <=10% qualifies, missing/partial data does not. Estimates are
   not invoices. No GPU, probability, outcome label or source classification is inferred.
9. Read back all retained original/new charges and terminal states, preserve safe
   evidence, then remove every temporary job, account, binding, database, role,
   secret, projection, source object and image. Verify baseline hosts, original
   SQL users/passwords/grants/policy keys and the frozen pilot are unchanged.

## Cost and stopping rules

Approved ceiling: **USD 5 total incremental GCP cost including cleanup**. This is
separate from the prior REX-003 budget. Cost accounting includes failed setup and
execution work; the corrected candidate retains a new source/image identity.

One E2_HIGHCPU_8 image build capped at 30 minutes costs at most USD 0.468 at the
[listed USD 0.0156/minute rate](https://cloud.google.com/build/pricing); a separate
20-minute scan cap is USD 0.312. Three CPU job deadlines total 1,500 seconds at
1 CPU/2 GiB each, roughly USD 0.033 before tiny startup allowances under the
[us-central1 allocation schedule](https://cloud.google.com/run/pricing).
Reserve additional headroom for failed/preflight work, temporary secret versions,
registry/object storage, logs/network and cleanup. The existing SQL/VM baseline
is unchanged; do not provision an instance or paid accelerator. Billing remains
provisional until provider attribution settles.

Three successful small reservations retain **5,490 CPU-seconds and 10,980
GiB-seconds**, irrespective of short execution. The live ledger is authoritative;
check it before launch. Do not reset quotas, delete policy keys or reduce charges.
The first native controller failed on location-wide operation polling; its two
reservations remain charged at 3,660 CPU-seconds and 7,320 GiB-seconds. The corrected
controller polls the owned job's execution, retaining the original narrow IAM scope.
Per-user views must include this real history rather than assuming a fresh ledger.
The corrected functional cohort and two isolated CPU meters completed. In total,
seven new reservations retain 12,810 CPU-seconds and 25,620 GiB-seconds. Neither
meter's failed qualification refunds its actual completed worker's charge. The
clean meter kept its identity until confirmed termination and missed the unchanged
cost gate. No further compute was launched after that result.
Stop before the ceiling, on an unexplained billing mismatch, failed isolation,
missing audit/provenance/security evidence, or incomplete cleanup. A failure stays
visible and cannot be relabelled accepted. Source/operations/security owners retain
their independent production gates; expanded providers and the integrated P8
scenario remain P8.8.
