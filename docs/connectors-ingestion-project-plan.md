# Reusable SaaS connectors, market-data APIs, warehouses and file ingestion

Status: required, planned; added 2027-01-01 at the project owner's request.
Authority: P13 / CONN-001–012 in the [production plan](../PRODUCTION_PLAN.md).
This amendment expands project scope; it does not claim implemented adapters,
change runtime permissions or qualify an external service for production use.

Local/shared-file amendment 2027-01-01: required CONN-009–012 adds client uploads,
approved local/SMB/NFS roots and CSV/TSV/Parquet/JSON/JSONL/Excel data ingestion.
The [file delivery plan](file-ingestion-project-plan.md) defines stable capture,
schema/workbook policies, grants, recurring sync and independent qualification.
Existing CONN-001–008 keep their identifiers and shared implementation credit.

Scope amendment 2027-01-01: required
[ES-01–07 / SS-01–07](efficiency-security-project-plan.md) supplies shared deadline,
validation, transport/credential and resource controls. SS-07's destination,
redirect, proxy/TLS, response/decompression, OAuth, private-warehouse and budget
checks are technical dependencies of each CONN-004/005/006 source enablement and
CONN-008 closeout. Shared connector foundations can proceed before those adapters
or their UI are complete; the new gates do not imply delivered support.

## Outcome and scope amendment

Make a connection reusable across notebooks, IDEs, plain Python jobs, scheduled
Airflow workflows and managed batch runs. Users select an authorized connection
and dataset, test access, preview a bounded sample, and run or resume an ingestion
without writing authentication, pagination and checkpoint handling for each job.
New services supply small, versioned adapters over a shared connector runtime.
Service-specific semantics and unsupported capabilities remain explicit.

Required source families are:

- SaaS REST APIs, with shared API-key/bearer and OAuth2 connection handling;
- market-data vendor REST/SDK APIs, bulk-download APIs and streaming feeds;
- Snowflake, BigQuery, Amazon Redshift and Databricks SQL warehouses/lakehouses;
- client-uploaded files, approved local filesystem roots and registered shared
  folders, including SMB/NFS mounts, with explicitly qualified format parsers;
- existing PostgreSQL and SQLite database access, retained with its current
  conformance and compatibility guarantees.

This replaces section 2 decision 4's database-only target architecture. Jarvis
must be able to acquire market data directly from an approved vendor, including
backfills, live updates and corrections, without requiring another system to
populate a database first. Approved raw landing, quarantine and immutable dataset
publications may use object storage or database/warehouse destinations with an
explicit write contract. Research reads use governed, versioned datasets and
current entitlements. Direct acquisition does not permit arbitrary URLs or
unregistered vendor clients to bypass those controls.

Current implementation remains database-only until the new paths pass their
gates. P5 and existing source/provider acceptance retain their original scope.
A database outage must still fail explicitly; choosing another source is an
audited configuration/run decision, never an automatic vendor fallback. The
original database-only statements in operating guides describe existing behavior,
not an exclusion from this expanded delivery plan.

Local/shared market-data files enter through the same governed acquisition and
publication boundary. Raw notebook reads or an unregistered shared-drive mount
do not become alternate source authority. Required file formats and Excel/VBA
handling are specified in [CONN-009–012](file-ingestion-project-plan.md).

P11 owns the project hub, agent/GitHub broker and notifications; P13 supplies
reusable connection/authentication and ingestion infrastructure to those features.
It does not duplicate their authorization or release APIs. SaaS writes, when
exposed, require separately declared actions and grants; connecting or syncing
a service does not authorize sending messages, changing memberships or deploying.

## Shared connector and connection contract

Define a versioned connector protocol and an explicit reviewed registry. Keep
connectors independent of Airflow and compute-cloud selection. Do not dynamically
execute uploaded adapters or import arbitrary modules from connection settings.
Pin maintained SDKs/transports in qualified runtime profiles and document their
license, upgrade and compatibility policy.

Separate the connector type/version, environment/project-bound connection profile,
dataset mapping and ingestion specification. Non-secret configuration includes
endpoint/account, region, approved objects/streams, capability flags, resource
limits and secret references. A profile never contains token/password values.
Permissions cover discovery, test/preview, read, ingest, destination writes,
backfill and any external mutation independently. Sharing a profile must not share
another user's credential or enlarge their upstream authority.

Capabilities include discovery, schema/sample, bounded reads, pagination, full
snapshot, incremental cursor, historical window, deletion/tombstone support,
stream/reconnect, pushdown, bulk export, cancellation and explicit mutations.
Declare only capabilities the adapter implements and qualifies. The existing
portable database query is a supported subset, not a promise that every SaaS API
supports SQL, snapshots or server-side filters. Negotiate capabilities before a
run and reject unsupported requests with actionable typed errors.

Normalize connection/access failures, throttling, retryable transport failures,
schema violations, expired cursors and permanent upstream errors. Apply bounded
timeouts, request/byte/row/concurrency limits, cancellation and redacted logs.
Retry transient failures within a deadline; honor rate-limit/reset information
where supplied and share quotas across workers using the same upstream account.
Do not blindly retry permanent errors or non-idempotent external writes.

## Authentication and authority

Reuse cloud secret resolvers and workload identities where supported. Add scoped
API-key/bearer and OAuth2 authorization/refresh flows for upstream services;
workspace sign-in alone does not authorize a SaaS connection. Qualify the selected
service's authentication method, consent scopes, token lifetime, refresh-token
rotation/revocation and concurrent refresh behavior. Tokens belong in a protected
credential store; CLI arguments, URLs, logs, manifests and Terraform values contain
no credentials. Callback state/PKCE and origin validation apply to interactive
OAuth flows where appropriate to the selected client.

Warehouse profiles declare account/project/catalog/schema, role, compute resource,
network policy and query/cost limits. Prefer supported short-lived or federated
authentication; document any necessary scoped key/secret and rotation procedure.
Do not claim a single authentication mechanism works across every warehouse.
Separate source-reader and destination-writer identities. Apply source licenses,
classification, retention/export rules and current user/project grants to samples,
raw captures, indexes, published datasets, dashboards and agent disclosure.

Disabling a connection blocks new requests and stops/revokes active work within
a declared interval. Recheck queued work at execution and publication. Imported
content is untrusted data and cannot change permissions or authorize actions.

## Ingestion, publication and reproducibility

Support an initial full sync, resumable incremental sync, explicit date-window
backfill, bounded preview, cancellation and reconciliation. Persist checkpoints
and leases in durable state, scoped to connection, dataset, mapping version,
partition/window and run identity. Fence concurrent writers. Commit validated
output and its publication manifest before advancing the checkpoint; test crashes
at each boundary. Use at-least-once acquisition with deterministic deduplication
and idempotent publication where possible. Do not promise exactly-once upstream
delivery or an atomic transaction spanning independent systems.

Handle pagination boundaries, duplicate/out-of-order records, source updates and
deletions, late corrections, cursor expiry and upstream retention limits. State
which sources cannot expose deletes or historical changes. Expired cursors trigger
an explicit reconciliation/backfill decision; they cannot silently skip data.
Check schema compatibility, canonical types/units and partition completeness.
Quarantine invalid or partial results; publish no success marker for incomplete
data. Coordinate dataset-ready events with existing Airflow readiness contracts.

Retain immutable input versions and safe provenance: connector/SDK and mapping
versions, logical source/object identifiers, approved request/window/query identity,
source revision/snapshot when available, extraction/publication times, cursor
range, row/byte counts, content hashes, license/entitlement reference and destination.
Never store credentials or signed download URLs in provenance. Raw payloads are
optional under source licensing, retention and encryption rules; a hash cannot
substitute for recoverable inputs. If replay/snapshot access is unavailable,
record the reproducibility limitation rather than inventing a historical snapshot.

Market data additionally records event time, source publication/availability time,
ingestion time and revision identity. Preserve corrections, venue/instrument IDs,
units, calendars, time zones, corporate actions and historical universe membership
where applicable. Reuse point-in-time helpers and contracts; reject future-known
inputs, unexplained gaps and incompatible mappings before research publication.
Streaming reconnect must detect sequence gaps, reconcile from a supported history
source and expose lag. This is data ingestion; low-latency trade execution remains
outside project scope.

## Required reference adapters

The matrix specifies delivery targets, not current service capabilities or support.
Choose actual SDK/API/authentication versions during implementation and publish
per-source limitations. A mock-only adapter does not qualify a matrix row.

| Source | Required ingestion and integration | Source-specific verification |
|---|---|---|
| GitHub SaaS | Approved repository/issue/PR metadata discovery and incremental ingestion; reuse TEAM-003's scoped broker for any writes | Installation/user/repository scopes, pagination, rate limits, edits/deletes where exposed, revoke and no implicit PR/merge authority |
| Slack SaaS | Authorized workspace/channel content ingestion using the same runtime and an independent adapter | OAuth refresh where applicable, channel/private-content grants, pagination, retention/deletions where exposed, revoke and no implicit message sending |
| Market-data vendor APIs | One named licensed reference vendor for historical OHLCV/backfill and a streaming feed, using multiple vendors if needed for those capabilities; shared extension guide | Actual request/SDK/download transport, entitlements, quotas, corrections, point-in-time fields, gap recovery and no silent source substitution |
| Snowflake | Discover approved tables/views, governed query access and materialized full/incremental ingestion into Jarvis datasets | Account/role/warehouse grants, type/time/decimal mappings, snapshot consistency or declared limits, query cancellation, bounded compute, resumable extraction and scoped export locations |
| BigQuery | Discover approved datasets/tables, governed query access and materialized full/incremental ingestion | Project/location and dataset grants, parameterized filters, scan/cost limits, nested-type policy, cancellation and consistent resumable extraction |
| Amazon Redshift | Discover approved schemas/tables, governed query access and materialized full/incremental ingestion | Cluster/workgroup/database grants, selected SQL/auth transport, snapshot/cursor limits, type mapping, cancellation and authorized bulk-export staging |
| Databricks SQL | Discover approved catalogs/schemas/tables, governed query access and materialized full/incremental ingestion | Catalog/schema/warehouse grants, selected SQL/auth transport, complex-type policy, snapshot/cursor limits, cancellation and resumable extraction |
| PostgreSQL / SQLite | Preserve existing readers and register compatible profiles in shared connection discovery; extend materialization through explicit destination contracts | Existing real-database conformance, query provenance, read-only source grants and no regression in checkpoint/recovery behavior |
| Local/client uploads | Bounded upload or registered local-root capture with CSV/TSV/Parquet/JSON/JSONL/Excel parsing and governed dataset publication | Exact original bytes/hash, native client/remote path boundaries, explicit schema, partial/concurrent-write detection, parser budgets and current grants |
| Shared filesystem folders | Registered SMB/NFS roots and bounded recurring inventory/import/reconciliation through an approved runtime or source agent | Actual share ACL/revoke and native mount behavior, root/link confinement, source version consistency, rename/replace/delete policy, interruption/replay and no implicit cloud visibility |

Warehouse ingestion must move data into a governed Jarvis dataset, not merely
return a connection string or run an ad hoc query. Support explicit column/filter
selection and partitioned bounded extraction. Prefer supported pushdown/bulk paths
when measured to help. Any object-backed export needs approved staging, encryption,
scoped access, cleanup and completeness checks. Document snapshot isolation and
resume behavior when the upstream table changes during extraction; without a
stable snapshot, restart or report a non-atomic extraction explicitly. Incremental
ingestion requires a proven source watermark/change contract with corrections and
deletions handled, or an explicit full-snapshot reconciliation mode. Arbitrary
warehouse writes and schema migrations require their own reviewed contracts.

## Delivery and technical acceptance

Platform/data engineering coordinates P13. Identity/security owns credential and
disclosure boundaries; source/data owners own semantics, licensing and mappings;
operations owns resource budgets, monitoring and recovery. Assign named
implementers/reviewers before implementation. All rows are **required, planned**.

| ID / dependencies | Deliverable and accountable owner | Required acceptance |
|---|---|---|
| P13.1 / CONN-001; existing P5 contracts | Platform/data: connector protocol, reviewed registry, capabilities, connection/dataset/sync schemas and compatibility rules | Two different service adapters use the same runtime without changing consumer jobs; unknown capabilities/configuration fail; existing database conformance passes |
| P13.2 / CONN-002; CONN-001, existing identity/secrets | Identity/security: scoped profiles, OAuth/API-key and warehouse authentication, credential renewal, rotation and revoke | Real supported auth paths plus cross-user/project/environment denials, concurrent refresh, expiry/revoke, redaction and source/destination role separation |
| P13.3 / CONN-003; CONN-001/002, P5 publication/state | Data/runtime: rate limits/retries, pagination, snapshots, cursor state, leases, deduplication, backfill, quarantine and manifests | Crash/restart at publication/checkpoint boundaries, duplicate/out-of-order/deleted data, expired cursor, quota sharing, mapping drift and incomplete-partition denial |
| P13.4 / CONN-004; CONN-003; TEAM-003/006/007 for their integrations | Platform/integrations: GitHub and Slack reference SaaS adapters and authoring guide | Actual bounded discovery/read/full/incremental ingestion with authorized test resources; shared framework handles transport/auth/state; current grants and separate mutation scopes verified |
| P13.5 / CONN-005; CONN-003, P5 contracts and point-in-time helpers | Market data + source owner: direct vendor historical/bulk/stream ingestion and licensed dataset publication | Named vendor(s), genuine source metadata, corrections/backfill, entitlement denial, stream gap/reconnect/reconciliation and repeatable point-in-time research inputs |
| P13.6 / CONN-006; CONN-003, existing data-access readers | Data/warehouse: Snowflake first, then BigQuery, Redshift and Databricks SQL adapters for query and materialized ingestion | Each named service independently passes real-endpoint schema/type/filter/snapshot/cancel/limit/materialization/incremental-or-reconciliation/recovery checks; one warehouse does not qualify another |
| P13.7 / CONN-007; available CONN-004/005/006 adapters and CONN-009/010 file adapters, P9/P12 APIs | Developer experience + scheduling: connection discovery/test/preview, ingest plan/run/status/cancel/backfill/reconcile, Python/notebook and optional hub views | Same authorized connection/spec works in notebook, CLI and scheduled batch; previews bounded, dry-run costs visible, durable IDs reusable, current-grant/readiness and production restrictions enforced; integrate each adapter as it qualifies |
| P13.8 / CONN-008; CONN-001–007, existing provider/release controls | Operations/release: compatibility matrix, source health/freshness/lag/quota/cost monitoring, credential and state recovery, runbooks and staged rollout | Retain per-adapter real-endpoint and affected compute-provider evidence, corruption/outage/rotation/restore/replay drills, upgrade/rollback and client compatibility; unqualified cells stay explicitly unsupported |
| P13.9 / CONN-009; CONN-001/002/003, ES-03/04, SS-04/05/07 | Platform/integrations: client upload and scoped local/shared-root connections with stable capture | Qualify actual upload/local/SMB/NFS paths, ACL/revoke, native path/mount/link confinement, partial/concurrent writes, credential isolation and resource/deadline bounds; see the [file plan](file-ingestion-project-plan.md) |
| P13.10 / CONN-010; CONN-009, existing dataset contracts, ES-02 | Data/runtime: required format parsers, explicit schema/workbook mapping, immutable originals and dataset publication | Qualify CSV/TSV/Parquet/JSON/JSONL and `.xlsx`/`.xlsm` independently, including formula-cache semantics, disabled active content, bounded parsing, provenance and completeness |
| P13.11 / CONN-011; CONN-009/010, CONN-007, UX-004 and AF readiness | Developer experience/scheduling: common file selection/upload/preview/map/import and recurring folder scans | Verify user-facing progress/conflicts, separate original/preview/dataset grants, add/change/rename/delete reconciliation, deduplication, replay and publication-before-readiness |
| P13.12 / CONN-012; CONN-009–011, existing CONN-008 operations | Operations/release: file/share/parser/native/provider qualification and recovery | Real required-format/access-path matrix, parser isolation, source outage/revoke, original/state/dataset restore, crash/replay, cleanup and upgrade/rollback; unknown cells remain unsupported |

Proposed interfaces include `ctl connections list/add/test/disable` and
`ctl ingest plan/run/status/cancel/backfill/reconcile`, plus equivalent Python/API
operations. These commands are not implemented. Reuse current setup/login,
project/environment context, resource classes, run IDs and scheduling controls;
users must not pass secrets on a command line or learn the upstream transport to
perform an ordinary sync. Implement backend/API access before requiring a hub UI.
Production inspection stays read-only; new ingestion runs use registered,
reviewed workload definitions and explicit source/destination grants.

Start CONN-001/002 with existing database fixtures, then demonstrate CONN-003 with
one SaaS source, one vendor and Snowflake. File-source foundations may proceed
alongside those adapters, proving one uploaded/local CSV before shared-folder and
Excel compatibility. Extend to the other reference rows,
qualifying each independently. P13 foundations can proceed alongside P8–P12;
the phase number does not require waiting for completed frontends. Reuse P5/P8
contracts, lineage, retention and point-in-time controls, P11 authority and P12
run/scheduler UX. Count shared implementation once.

Full P13 completion requires every declared reference row, current-grant denial
checks, durable publication/recovery and supported client/compute-provider matrix
evidence. Adapter access and compute-provider acceptance are separate facts;
Snowflake or another warehouse can be independent of the compute cloud when
networking, identity and cost policies permit it. Cross-cloud egress is budgeted.
Do not infer parity from generic HTTP/SQL code or existing PostgreSQL tests.

No incremental effort estimate is approved yet. Re-estimate after connector,
authentication, vendor entitlement/transport and warehouse snapshot/cost spikes,
including file parser/source-agent/mount and large-file/workbook compatibility.
Identify source accounts and test fixtures before scheduling live qualification.
This plan authorizes scope and documentation changes, not purchase of service
accounts, external messages or production deployment. It adds no pilot duration.
