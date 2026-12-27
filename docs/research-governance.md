# Research observability and data governance

REX-004 implements production-plan section 12 items 12–13. The accountable roles
are platform/runtime for implementation, source/security owners for classifications,
grants and export approval, and operations for telemetry and audit recovery.
Engineering verification does not substitute for those owners' production approval.

## Verification contract

| Blocking outcome | Evidence required |
|---|---|
| Useful research status | CLI displays publication freshness, run/queue state, resource use, estimated/reserved cost, declared/failed quality, storage and upstream health; absent/stale/future observations remain explicit |
| Individual authority | PostgreSQL-authenticated login binds one enabled principal, project, environment and purpose; wrong identities, mappings and revoked grants fail closed |
| Classified access | Owner-maintained dataset/field classifications, exact mapping hashes, native reader views/column permissions and bounded grants; unknown classification is denied |
| Exports | Explicit export grant, native read-only source role, exact destination/query-bound expiring owner approval for bulk, restricted, production or cross-environment exports; licensing prohibitions remain hard denials |
| Audit integrity | Row-free append-only receipts precede access, completion rechecks revocation, denied actions are recorded, audit outage blocks success, runtime cannot rewrite/read another user's receipts |
| Recovery and cost | Audit restore into an empty isolated database preserves every record and trusted checksum; estimated cost is compared with measured labelled allocations and documented tolerances |

Work is isolated from the accepted notebook pilot and production deployments.
Existing legacy analysis policies retain their trusted single-user compatibility;
new individual-governance and export commands require the PostgreSQL authority.
No live source classification or approval is inferred. Tests use owned synthetic
database inputs. No new paid cloud resource is provisioned without a concrete
review of its cost and cleanup scope.

The verification loop stops when the focused/native access, fault/restore and
observability gates plus full regression, static analysis and CI pass. Any missing
source approval, identity boundary, terminal receipt, measurement or cost input is
a visible open gate, never repaired into a successful observation. Roll back by
selecting the prior reviewed runtime/configuration; preserve all audit records and
admission charges. Broader provider, tenancy and production acceptance stay in P8.8.

## Individual authority and native boundaries

Enable the optional `governance` field of the existing complete
`RP_ANALYSIS_CONFIG` with an authority Source. It must use PostgreSQL. Give each
person/environment/purpose its own authority LOGIN and independently delivered
credential. Its database row supplies the principal, project, environment, purpose
and exact approved source bindings; notebook variables do not confer authority.
Production remains read-only through the API and native source grants. A production
export additionally requires an explicit owner approval.

The authority Source uses the same verified-TLS/cloud-secret reference contract as
other database profiles. Give every individual a distinct source reader and legacy
query-audit writer. Never put administrative profiles or other people's credentials
in that person's environment. Individually scoped secret IAM and native network
rules are required; a shared service account able to retrieve everybody's secrets
is not individual identity isolation. Per-user notebook provisioning remains P8.6.

The database owner bootstraps a dedicated governance database with the packaged
[schema](../jobs/common/research/governance-schema.sql). Use an owner/NOLOGIN owner
group for durable ownership. The explicit owner-maintenance policies bind to the
bootstrap CURRENT_USER; use the intended owner role when executing the bootstrap.
They deliberately allow owner maintenance under FORCE RLS. Runtime rejects owner
membership, maintenance-role membership, elevated/inherited system roles, schema
CREATE and mutable authority grants. Review effective PUBLIC/inherited privileges
and revoke unwanted schema CREATE/database TEMP access in dedicated databases.
Do not change a shared database's PUBLIC privileges as a shortcut.

Each runtime authority LOGIN receives only schema USAGE; SELECT on its RLS-filtered
identity, dataset policy/grant, approval and observation tables; INSERT on governance
receipts and observations; and SELECT on the safe `research_quality_status` view.
It receives no raw governance-event SELECT, UPDATE, DELETE, TRUNCATE, policy DDL or
ability to approve itself. The safe aggregate view joins the original session_user,
even while using its owner's privileges. Operations uses a separate LOGIN with
purpose `operations`, identity SELECT and observation INSERT, without market grants.

The owner populates these facts:

- Identity: enabled principal/project/environment/purpose plus `source_logins`.
  Each binding contains the actual LOGIN and SHA-256 of the exact Source model's
  JSON. Bind market source names and `audit`; bind `admission` if that view is used.
- Dataset policy: explicit revision, exact mapping SHA-256, dataset classification,
  every mapped field's classification, licensing flags and destination roots by
  destination environment. `unknown` is a denial, never guessed from a column name.
- Dataset grant: explicit `query`/`export` operations, allowed mapped columns, hard
  row ceiling and smaller bulk threshold. Filter/order/symbol/time references and
  every column needed by full contract validation must be granted too. Provide a
  separately contracted native projection when a reader cannot see the full mapping.

Use native SELECT on only the approved source views/columns and publication
metadata. Do not grant writers, owners, BYPASSRLS, privileged role membership,
unapproved schemas/tables/functions, cloud data-file reads, or broad outbound access.
The API checks profile hashes before dialing a source/audit endpoint and verifies
its native session identity afterward. Native source grants independently reject
writes or private datasets when the application interface is bypassed.

These Python checks govern maintained API workflows. They do not sandbox arbitrary
hostile Python or prevent a person from copying data they are already allowed to
read. Native grants, per-user secret delivery, egress/object IAM, external database
auditing and controlled workspace access remain mandatory. Neither this work nor
a single-user notebook proves full tenancy, DLP or production acceptance.

## Query and export approvals

`Query.approval_id` optionally identifies a separately provisioned owner approval.
Bulk queries require it above the grant's bulk threshold. Exports require an
explicit export grant; bulk, restricted, production or cross-environment exports
also require approval. An approval cannot override the hard row ceiling, column
classification or `no_export`/`no_cross_environment` licensing prohibitions.

The owner reviews the actual bounded Query and exact destination/environment in a
private workflow, then inserts the approval row through the owner path. Compute
`request_hash(query, operation, destination, destination_environment)` and the
current server-owned `Rule.digest` using
[`governance.py`](../jobs/common/research/governance.py). Bind the target LOGIN,
request hash, rule hash, maximum rows, UTC expiry and actual distinct approver.
Keep query values out of public approval records and audit artifacts. Changing a
query, row limit, destination, mapping, grant, classification, license, rule revision,
expiry or revocation invalidates the applicable authorization. The runtime cannot
insert/update this table. Database-principal separation does not itself establish
independent human review; use the normal accountable source/security review path.

```sh
ctl research export prices /private/research/exports/prices.parquet \
  --destination-environment stage --max-rows 500 --approval reviewed_export_123
```

Only private local filesystem and GCS outputs are supported in v1. The approved
parent/root must already exist; local parents must be owned/private and contain
no symlinks. Local publication uses an exclusive hard link. GCS uploads use
[if_generation_match=0](https://docs.cloud.google.com/python/docs/reference/storage/latest/google.cloud.storage.blob.Blob)
and rollback targets only the generation created by this operation. No overwrite,
startup package install or market-file input path is added. Exports are bounded to
16 MB of Arrow buffers and encoded Parquet, as well as the query's row/time limits.

A `started` receipt precedes access; `read_completed` describes retrieved export
input, `prepared` records the output hash/size before publication, and `completed`
follows publication and final authorization. A failed terminal check removes only
the owned inode/generation. An ambiguous cloud upload or failed cleanup is explicitly
unresolved: do not blindly retry/delete or treat it as a published success. Reconcile
the tagged generation and private owner records. Filesystem/object writes and SQL
receipts do not form a distributed atomic transaction. Private provisional artifacts
must not be shared before a completed receipt. Retention/immutable published-report
operations remain REX-005.

Normal reads return only after the terminal audit and revocation checks. Streamed
batches are provisional until the context exits successfully; already authorized,
previously delivered data cannot be recalled by a later revoke. An unavailable
authority/audit fails closed; it cannot create its own missing failure receipt.
Native database authentication/auditing covers unauthenticated/out-of-interface
attempts. No SQL text, query values, market rows, credentials or driver exception
messages are written to application governance receipts.

## Native revocation and audit recovery

Run owner commands from a separate administrative environment. Do not mount the
following owner variables or credentials in a research kernel:

- `RP_RESEARCH_GOVERNANCE_ADMIN_CONFIG`: owner-capable authority Source.
- `RP_RESEARCH_NATIVE_ADMINS`: Source owner/admin profiles by logical source name,
  including `audit` and optional `admission`, bound to the exact approved endpoints.
- `RP_ANALYSIS_CONFIG`: the reviewed target individual's complete policy.

```sh
python -m jobs.common.research.governance_admin revoke --environment stage
python -m jobs.common.research.governance_admin backup --environment stage --path /private/audit.json
python -m jobs.common.research.governance_admin restore --environment stage \
  --path /private/audit.json --expected-sha256 '<separately retained trusted digest>'
```

Revocation disables the authority first, then disables each independently bound
native LOGIN and terminates its existing sessions. It does not delete source data,
grants, historical receipts or resource charges. Shared reader roles and privileged
targets are refused. If native revocation fails partway, the authority stays disabled,
a failed administrative receipt is attempted, and the operation reports incomplete.
Reconcile with each source owner and resume; never report complete native revocation
while a source remains accessible. The separate individual's logins stay unchanged.

Audit snapshots contain only typed row-free governance events. Files are private,
created exclusively, bounded to 10,000 records/16 MB and hashed. Restore requires
an empty isolated target and an independently trusted file hash; it checks environment,
row identities/digest and exact readback before commit. The owner temporarily removes
FORCE RLS inside the same bounded transaction and restores it before commit; other
sessions never observe an unprotected committed policy. Owner/configuration facts,
credentials and expired approvals are not silently recreated from an audit backup.
Keep native privileged-administrator auditing and protected backup retention; no
application table is tamper-proof against its database owner.

## Observe research and capacity

```sh
ctl research observe --start 2026-12-20 --end 2026-12-28 --receipt /private/run.json
```

The CLI uses `RP_RESEARCH_OBSERVABILITY_CONFIG`
([example](../config/research/observability.example.json)) and the same authenticated
individual authority. It exposes publication freshness in the requested window,
declared catalog quality and audited failures, durable run state, native queue and
execution timing, measured container use, reserved units/cost estimates, storage
capacity and upstream incidents. Declared validation is not proof that every source
row passed every check. No events is coverage information rather than success.

Native create-to-container-start time includes provisioning; it is not pure scheduler
wait. GCP uses the successful `Started` condition, not execution.start_time. Local
Docker/AWS expose their native timestamps; missing Azure/native timestamps remain
unknown. Requested allocation is independently checked against the exact GCP execution
and request/image. Foreign receipts, missing manifests and inconsistent/future/naive
timestamps cannot become a healthy zero or successful publication.

A dedicated own-charge observer receives SELECT only on the optional
[admission view](../jobs/common/research/admission-view.sql), never the worker writer
or the whole resource table. Its exact profile/login is bound under `admission` in
the authority. The view binds session_user to project/principal/environment; the CLI
also scopes its window. Reader mutation privileges are refused. Every original
reservation remains unchanged. Legacy rows lacking provider/region are shown as
pricing scenarios rather than attributed provider bills.

The managed supervisor observes cgroup CPU deltas, native CPU/memory limits and
container-lifetime peak memory. GPU utilization stays unknown without a measurement.
A measured CFS quota can be smaller than requested provider CPU; neither is rewritten
as the other. Measurements/metric export are best effort and cannot change a job's
result or refund a reservation. The bounded metric catalog contains no actor/project/
run ID labels. The authority can retain the exact per-user operational observations.

Only the separate operations identity can publish storage, dependency, pricing or
billing observations. For example:

```sh
python -m jobs.common.research.observability --kind storage --key shared_workspace --ttl 300
python -m jobs.common.research.observability --kind pricing --key gcp_usc1 \
  --payload /private/reviewed-rate-card.json --ttl 86400
```

Use its `RP_RESEARCH_OBSERVATION_WRITER_CONFIG` Source outside kernels. The storage
collector checks the declared mount and actual filesystem space/inodes; a missing
mount never becomes healthy underlying-root storage. Filesystem capacity alone does
not establish EFS throughput, connections, recovery or durable-storage acceptance.
Unknown facets remain null. Upstream incident codes and references are bounded;
collectors do not copy upstream responses or exception text. An operations billing
observation needs an explicit subject and is visible only to that individual.

Every observation has an explicit time/expiry. Future, invalid, expired, unavailable
and missing evidence remain unknown/stale; expired healthy payloads are not returned
as current facts. A latest-per-key query prevents routine collector updates from
exhausting the view; the unique-signal/row ceilings are explicit coverage limits.

## Cost evidence and operating limits

[Example price card](../config/research/gcp-rate-card.example.json) values were checked
against [Cloud Run pricing](https://cloud.google.com/run/pricing). Operations must
review/publish the current provider/region card with a version and expiry. No rate,
region, missing GPU allocation or invoice amount is inferred. Use Decimal arithmetic,
minimum billable lifetime and upward billing quanta. Reserved CPU/memory/GPU units
are capacity accounting; CPU actually consumed is utilization, not allocated CPU time.

A cost comparison uses an independently measured process estimate and complete
native container lifetime under the documented job pricing contract, native
allocation, matching project/user attribution and the same reviewed rate card.
The engineering threshold is relative error <=10%, allowing short container
lifecycle/reporting overhead; outside tolerance remains visible and cannot qualify
a workload. Zero-priced fixtures do not qualify accuracy. This is allocation-priced
estimation, not invoice reconciliation, discounts, taxes or billing export acceptance.
A managed session meter excludes earlier startup/import work; record its coverage
instead of treating it as complete billable lifetime.

The bounded CPU qualifier is `python -m jobs.common.research.cost_evidence`. It
requires one successful execution/task/attempt, a pinned accepted image/source,
native CPU/memory limits, exact cost attribution, a native Started condition and
the matching system container-exit event. The meter and exit must belong to the
same container instance and occur inside that complete native window. It rejects
provisioning timestamps as fallback, incomplete/truncated/foreign/ambiguous logs,
retries, sidecars, CPU boost, idle billing, GPU and unsupported billing quanta.
The native window ends at container exit, before control-plane completion.
`Billing.source=gcp_run_container_lifecycle` carries typed lifetime and evidence
identity; `compare_cost` labels both prices as estimates and their coverage explicitly.

Cloud Run exposes job
[billable instance time and allocation metrics](https://docs.cloud.google.com/monitoring/api/metrics_gcp_p_z).
The delta counter is sampled every 60 seconds and can take 120 seconds to appear.
Scope a unique job, one task, zero retries and a single execution when the metric
lacks an execution label. Wait through the documented visibility window and retain
actual sample intervals; missing/partial counters never become a zero charge.
CPU allocation is in CPU-seconds and memory allocation in GiB-seconds. The generic
startup/request-time counter cannot be multiplied by the requested shape to invent
either quantity. Duration-only `gcp_cloud_monitoring` observations are preserved
but return unknown (`counter_not_full_lifetime_evidence`), never an accuracy pass.

The [2026-12-27 native qualification](research-governance-qualification-2026-12-27.md)
passes the access/recovery gates and the corrected lifetime-priced cost gate:
**0.6071% against the unchanged 10% limit**. The original clean CPU counter-based
comparison remains failed at 13.6%; pricing its separate raw allocation counters
also disagrees (13.2%). Late readback confirms the totals are stable but unsuitable
as full container-lifetime billing evidence. The
[reconciliation](evidence/research/rex004-cost-reconciliation-2026-12-27/README.md)
retains the complete native window, units and discrepancy without fitting an
offset, inferring missing usage or rewriting the original failed receipts.

GCP component staging qualification is complete. Actual source-owner approval,
native AWS/Azure expansion, external source auditing, alert operations, per-user
workspaces and the integrated P8 operating/production review remain separate gates. The frozen
JPR-030 subject is not upgraded by this feature branch.

## Threat and verification boundaries

| Threat | Prevent/detect control | Retained limit |
|---|---|---|
| Forged notebook actor/environment or source endpoint | Native LOGIN binding, exact profiles/mappings, pre-dial checks, RLS, native per-user source grants | Trusted bootstrap/secret/network delivery required |
| Sensitive field/filter or bulk bypass | All referenced/contract columns classified and granted; hard ceilings and exact owner approvals | Hostile Python uses native grants/egress boundaries |
| Cross-environment/unauthorized export | Approved roots/environment, owner approvals, licensing hard denials, conditional publication and native object IAM | Broader provider/cross-project moves need independent native acceptance |
| Audit failure, rewrite or another user's data | Mandatory start/terminal checks, INSERT-only writer, safe scoped view, native RLS and owner-only recovery | Privileged owners require external audit/retention |
| Revoke race or stale cached evidence | Fresh final authorization, native NOLOGIN/session termination, explicit unresolved stream/failure state | Already delivered authorized bytes cannot be recalled |
| False healthy telemetry or misleading costs | Typed operations-only facts, time/expiry, missing-as-unknown, actual counters, scoped versioned rates | Coverage/price estimates do not establish an invoice or production SLO |
