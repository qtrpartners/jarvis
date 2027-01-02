# Cloud and local data-access plugins

Planning amendment 2027-01-01: required
[P13 / CONN-001–012](connectors-ingestion-project-plan.md) expands the target
architecture with reusable SaaS connectors, direct market-data vendor ingestion
and Snowflake/BigQuery/Redshift/Databricks SQL query and materialized ingestion.
CONN-009–012 adds [local/shared-file ingestion](file-ingestion-project-plan.md),
including CSV/TSV, Parquet, JSON/JSONL and Excel data through approved capture,
schema mapping and governed publication. These are planned source paths; direct
notebook filesystem reads do not become a supported bypass of current controls.
The database-only rules below describe the current P5 implementation; new source
paths remain planned and unavailable until independently qualified. P13 supersedes
the earlier database-only scope exclusion, not existing runtime enforcement.

`jobs.common.data_access` supplies a version-one, read-only database interface for
market data and other datasets. Consumer code uses a logical dataset name and a
portable `Query`. Configuration selects the database source and maps physical
columns to canonical names/types. Database placement is independent of compute
placement; approved network access and identity are still required.

Raw and derived market data comes through database connections. No plugin calls a
vendor or falls back to files/HTTP when a database fails. Upstream acquisition and
population of database tables remain upstream responsibilities. Example job output
Parquet is an artifact; downstream examples query database tables rather than
reading that artifact. Publishing derived results back into a database requires
a separately approved write contract and is not implemented by this read API.

## Configure a source and datasets

Start with [SQLite](../config/data-access/sqlite.example.json) or
[PostgreSQL](../config/data-access/postgresql.example.json). Both examples expose
the same `ohlcv_hourly` dataset and schema. Replace the illustrative paths,
hostname, table mappings, calendar, units and secret references with approved
values. SQLite must point to an existing database; opening a missing file fails
rather than creating an empty database. Mount its file read-only into containers.

`RP_DATA_ACCESS_CONFIG` is a compact, single-line JSON document with version 1,
`sources` and `datasets`. It contains no passwords, tokens or DSNs. Unknown fields,
unsafe identifiers and unknown dataset/source references are rejected. Supply it
through the existing non-secret runtime overlay (`RP_DATA_ACCESS_CONFIG` as a
TOML string), or set it in a local process environment:

```bash
export RP_DATA_ACCESS_CONFIG="$(python -c 'import json; print(json.dumps(json.load(open("config/data-access/sqlite.example.json"))))')"
```

The declarative renderer fingerprints this setting and deployment validates it.
Control Compose passes it through. Notebook sessions use a separate
[approved analysis policy](analysis-access.md). DAG dispatch inherits it
into batch overrides on each compute provider. Standalone batch runs outside DAG
execution must explicitly receive the same non-secret environment setting; the
`ctl run --remote` command forwards approved runtime mappings. Neither the
example configuration nor this feature provisions databases or grants IAM.

Every dataset declares:

- A source, table, optional PostgreSQL namespace, and mapping revision.
- Canonical column names mapped to physical columns, types, nullability and units.
- A deterministic, unique ascending `order_by` key, optional symbol/time columns,
  and an explicit calendar identifier. Duplicate order keys fail during scanning.

Optional dataset `contract` definitions add whole-result checks and verified
partition/snapshot reads; see [data contracts](data-contracts.md). Production raw,
derived and unclassified datasets require a contract. Only explicitly classified
operational metadata can omit one. Contracted production configurations also
require `RP_DATA_QUARANTINE_CONFIG` with an approved database state profile.

Supported canonical types are string, signed int64, finite float64, bool, date,
and timezone-aware timestamp normalized to UTC microseconds. Naive timestamps,
nulls in required fields and incompatible values fail. Decimal/nested types and
unit/calendar conversion are not supplied. Use approved database views to expose
canonical units, identifiers and schemas; matching output shapes alone do not
prove economic or point-in-time equivalence. Maintain mapping revisions and
review them when a source schema changes. SQLite date/timestamp values may be ISO
text with an explicit timestamp offset; normalized comparisons occur in the
adapter, including filtering and ordering. PostgreSQL timestamp columns must be
`timestamptz`, dates must be `date`, and other physical types must match their
canonical declarations. Strings use binary/C collation on the respective engines.

## Ordering and physical indexes

Queries preserve NULLS LAST in both directions and append the mapped stable key.
PostgreSQL and SQLite 3.30+ use native `ASC/DESC NULLS LAST`; older SQLite and
custom adapters without `native_nulls_last` keep the portable boolean expression.
This does not trust logical non-null declarations to omit null ordering. Existing
null/schema validation and duplicate-key rejection still run across batches.

Source owners can qualify indexes matching the actual compiled ordering,
collation and normalization expressions. PostgreSQL descending order generally
needs the corresponding `DESC NULLS LAST` index; an ordinary ascending index's
reverse scan has different null positioning. SQLite ascending nullable composite
keys can still need a tie sort. Date/time normalization and binary/C string
collations must match any expression index. Existing expression indexes for the
old boolean order may need a different owner-reviewed plan; native syntax alone
is not a promise of improvement on every workload. Readers create no indexes.
See [measured scope, index costs and rollback](es01-ordering-qualification.md).

## Credentials and transport

PostgreSQL requires host, database, reader user and an explicit credential
reference. Use a read-only database principal and restrict it to approved tables
and network peers. For production, set `secret_provider`, `secret_id` and the
source's own `secret_project_id` (GCP, unless using a fully qualified secret ID),
`secret_region` (AWS), or `secret_vault_uri` (Azure). The secret contains only:

```json
{"password": "VALUE_STORED_ONLY_IN_THE_SECRET_SERVICE"}
```

The existing cloud secret resolver uses the SDK's attached/default identity; the
SDK extra and appropriate secret-reader permission must be available. The source
explicitly chooses the secret provider/location instead of deriving them from
`RP_CLOUD` or the compute region. Cross-cloud access requires a working approved
identity/federation setup; the plugin does not manufacture one. Direct database
IAM-token authentication and automatic token refresh are not implemented.
Credentials are fetched for each new scan and are not written to disk or emitted
in results. Database-only jobs bypass the legacy vendor-header secret bootstrap.

For local development, `credential_env` names an environment variable containing
the same password-only JSON. This mechanism is rejected in production and local
credential values must not be passed through runtime overlays or DAG overrides.
TLS defaults to `verify-full`, with an optional `sslrootcert` path mounted into
the container. Disabling TLS is allowed only for loopback development/testing,
never in production. Connection errors omit driver messages and connection values.
The source configuration itself is operational data; retain it only in authorized
configuration stores even though it has no secret values.

## Use the same consumer code

```python
from datetime import UTC, datetime
from jobs.common.data_access import DataClient, Filter, Query

client = DataClient.from_env()
print(client.datasets())
print(client.describe("ohlcv_hourly"))  # configured canonical schema/mapping
query = Query(
    dataset="ohlcv_hourly",
    columns=("symbol", "ts", "close"),
    symbols=("AAA",),
    start=datetime(2026, 12, 20, tzinfo=UTC),
    end=datetime(2026, 12, 21, tzinfo=UTC),  # exclusive upper bound
    filters=(Filter(column="close", op="gt", value=0.0),),
    batch_size=4096,
    max_rows=100_000,
    timeout_seconds=30,
)
with client.scan(query) as stream:
    for batch in stream:
        process(batch)  # application-owned; pyarrow.RecordBatch
    provenance = stream.metadata  # final counts/timing available after context exit
```

Change only the configured source/mapping to switch equivalent providers. A
bounded convenience read returns `(pyarrow.Table, provenance)` via
`client.read(query)`; use `table.to_pandas()` or `polars.from_arrow(table)` where
needed. Projection, typed comparisons, bounded `in`, explicit null predicates,
symbols, time ranges and ascending ordering are portable. Filters combine with
AND; SQL's null comparison semantics apply. Raw SQL and arbitrary SQL fragments
are not accepted. Values are parameterized and identifiers validated/quoted.

Use `with client.scan(...)` even when stopping early or raising an exception.
A scan owns one read-only connection/transaction; close rolls it back and closes
the cursor/connection. There is no idle connection pool. A client allows four
concurrent scans by default, configurable up to 32; excess requests fail rather
than queue indefinitely. Connection attempts are separately bounded (defaults:
two attempts, five-second timeout each, at most three attempts). Only transient
connection failures retry, before any rows are delivered. Queries and partial
streams never automatically retry or switch sources.

`Query.timeout_seconds` is one end-to-end monotonic budget starting before
authorization and audit acquisition. Credentials, DNS, TLS/connect attempts,
retry delays, queries, fetching, validation and consumer pauses share it. Nested
publication/partition/window reads cannot renew it. Work stops early enough to
reserve `min(1 second, 25% of the budget)` for final authority/audit checks and
cleanup. Cleanup has one fixed deadline; entering another cleanup does not reset
it. `read_window` and `publications` also accept `timeout_seconds`.

`stream.cancel()` or a `threading.Event` passed as `cancel_event` signals
cancellation. Native waits poll that event without an abandoned watchdog or SDK
thread. PostgreSQL uses nonblocking libpq connect/query/cancellation and a
remaining-time statement timeout; bounded reads require libpq 17+ (included in
the frozen Psycopg binary installation). The original hostname remains the TLS
verification/SNI identity after bounded DNS resolution. GSS/SSPI negotiation is
excluded; supported authentication uses the existing password/workload-token,
unencrypted certificate or local test trust paths. Interactive client-key prompts
are suppressed; encrypted/engine-backed keys need a separately qualified
noninteractive profile. Opaque SDK/DNS work runs in an owned fresh
process, with bounded private IPC and verified kill/reap on every result or error.
There are eight helper slots per process; overload fails immediately.

SQLite uses short lock waits and an owning-thread progress handler. It is
qualified for reliable local filesystems and the built-in bounded normalization
functions. Arbitrary blocking Python UDFs, remote filesystem/kernel hangs, and
custom adapters that ignore cancellation are outside that contract. Registered
read plugins must advertise and implement `end_to_end_deadline`; unsupported
plugins fail before source I/O. Caller code must return control to the scan to
observe cancellation; a consumer's own blocking work cannot be preempted.

Timeout/cancellation never yields a completed result. A `ReadCleanupError` means
cleanup could not be verified; the associated capacity remains held and the
worker must be drained/restarted rather than admitted as idle. Metadata reports
`total_elapsed_seconds`, `query_elapsed_seconds`, phase and cleanup timings,
`cleanup_verified`, and the failing stage. Legacy `elapsed_seconds` remains the
stream/query-lifecycle duration. See the [qualification and operating limits](es03-read-deadline-qualification.md).
Queries exceeding
`max_rows` fail rather than silently returning a truncated result. A streaming
consumer may already have processed batches when a later error occurs: publish
artifacts/markers only after the complete scan succeeds.

## Capabilities and reproducibility

| Capability | SQLite | PostgreSQL |
|---|---|---|
| Discovery of configured datasets and canonical schemas | Yes | Yes |
| Projection, typed filters, symbols, half-open ranges, ascending order | Yes | Yes |
| Bounded batches and Arrow results | Yes | Yes, server-side cursor |
| Consistent read transaction | Yes | Repeatable read, read only |
| Cancellation and bounded connection attempts | Yes | Yes |
| Retained snapshot selection for contracted partitions | Yes | Yes |
| Publication-time cutoff for contracted partitions | Yes | Yes |
| Arbitrary historical as-of queries | Unsupported | Unsupported |
| Sealed change-log polling | P5.2 consumer | P5.2 consumer |
| Native CDC replication subscription | Unsupported | Unsupported |
| Writes / automatic schema changes | Unsupported | Unsupported |

`client.capabilities(dataset)` returns supported capability names. A contracted
dataset adds `partition_validation`, `snapshot` and `as_of`. `read_partition` verifies a
source-declared retained snapshot and its exact content; a historical snapshot ID
must resolve to its own publication. `read_partition(..., as_of=aware_timestamp)`
selects the latest publication at or before the cutoff and rejects ingestion
later than it; a pinned snapshot must also satisfy that cutoff. Tied latest
publication times fail. General filtered/uncontracted `as_of` queries and
uncontracted snapshots fail before connecting. See [derived jobs](derived-jobs.md)
for knowledge-time limits and replay. Ordinary transaction reads remain
`replayable_snapshot=false`; only verified retained partition publications set it
true. Source immutability, retention and financial point-in-time semantics still
require owner-approved controls and domain validation.

Provenance records logical source/plugin/dataset, a database identity digest,
table/view, mapping revision/hash, query hash/version, canonical schema/units/
calendar, UTC start, consistency, row count and elapsed time. Verified partitions
also record contract/hash, snapshot/revision, publication checksum, timestamp
bounds and publication time. It excludes connection details, credentials and query values. Keep the
approved query/configuration revision in controlled research records; a hash is
an identity, not enough by itself to reconstruct inputs. Capturing immutable input
snapshots/run manifests remains the research reproducibility work in P5.8.

## Add an adapter and verify it

Adapters implement the typed `Adapter` protocol in
`jobs/common/data_access/adapters.py`, including API version, capabilities, safe
SQL dialect expressions/table mapping, read-only connection/transaction setup,
cursor, cancellation and connection-retry classification. Register trusted code
explicitly through `DataClient(..., plugins={"name": AdapterFactory})`. Configuration
cannot import arbitrary module paths. Built-ins are `sqlite` and `postgresql`.
A new backend must preserve the portable query semantics and pass the shared
conformance suite; unsupported features must be declared rather than emulated
with silent weaker semantics. Do not add vendor acquisition adapters.

```bash
uv run --frozen pytest -q tests/test_data_access
# To include real PostgreSQL, start an isolated disposable instance with database
# jarvis_test and test-only postgres password jarvis-test-only, bound to localhost:
JARVIS_TEST_POSTGRES_PORT=5432 uv run --frozen pytest -q tests/test_data_access
```

The fixture recreates test table `bars` and creates a restricted `jarvis_reader`
role in that test database. Never point it at an existing application database.
Without the port, PostgreSQL cases skip; configured connection failures fail.
The `database plugin conformance` CI job always supplies an isolated, digest-pinned
PostgreSQL service and runs both adapters without cloud credentials.

Local acceptance exercises real SQLite and PostgreSQL, portable results, type and
null failures, authentication boundaries, connection retry, cancellation, deadlines,
resource cleanup and example-job integration. A local PostgreSQL server does not
prove a managed-cloud deployment: approved endpoint/TLS/CA, attached-identity secret
retrieval, network/IAM denial tests, load and production recovery still require
environment acceptance. This feature does not label AWS/Azure production-ready.

Use [incremental consumption](incremental-consumption.md) for sealed change logs,
transactional checkpoints, correction reconciliation and restart recovery.
