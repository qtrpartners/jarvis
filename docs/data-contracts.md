# Data contracts and verified publication

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P5.3 adds explicit raw/derived schemas, whole-result validation, database
publication manifests, private quarantine and job publication gates. All market
data continues to enter through the [database plugin](data-access.md). No manifest
or failed connection authorizes direct vendor/file acquisition.

## Define a versioned contract

The examples in `config/data-contracts/` cover raw
[OHLCV](../config/data-contracts/ohlcv_hourly.v1.json), raw
[positions](../config/data-contracts/positions.v1.json) and derived
[daily P&L](../config/data-contracts/daily_pnl.v1.json). They are schema examples,
not approval of a vendor's semantics, calendars, currency conventions, corrections
or financial calculations. Source/research owners must approve their actual
contract and dataset mapping before production.

A `DataContract` declares its format version, stable contract ID, integer version,
owner, raw/derived kind, canonical columns/types/nullability/units, deterministic
ordering, unique keys, numeric ranges and optional cross-column comparisons.
It also names the partition, immutable snapshot, source timestamp and ingestion
timestamp columns and a logical publication-manifest dataset. Identity/time/key
columns are required and non-null. All contract columns must appear in the source
mapping with identical types, units and nullability; physical column aliases stay
in that mapping. Changing rules/schema requires owner review and a new contract
version. Consumers verify the complete canonical contract hash against the
producer's declaration, not just its ID/version label.

The contract applies even when the caller projects fewer columns: the adapter
fetches the validation columns privately. Canonical types and units follow the
P5.1 contract; the validator does not repair data, convert currencies/calendars,
fill timestamps, drop duplicates or substitute a missing snapshot. Int64 range
bounds retain integer precision. Null/type violations, nonfinite numbers,
duplicates across batches, range/comparison failures and invalid source/ingestion
time order reject the input. Source timestamps must not exceed ingestion times;
ingestion/publication times must not exceed the observation clock by more than
the declared skew allowance.

## Publish snapshots in the source database

Each contracted dataset references an operational manifest dataset on the same
database source. `templates.manifest_mapping` builds its portable column mapping;
`templates.dataset_mapping` maps a reviewed contract to a source table/view.
The manifest has these logical fields:

| Fields | Purpose |
|---|---|
| `dataset`, `contract_id`, `contract_version`, `contract_hash` | Exact dataset and reviewed schema/rule identity |
| `partition` | UTC calendar date; no inferred exchange calendar |
| `snapshot_id`, `source_revision` | Explicit retained data version and upstream revision |
| `is_current`, `status` | Exactly one current publication per dataset/contract/partition; status must be `complete` |
| `row_count`, `checksum` | Expected complete contents under `jarvis-content-v1` |
| `source_min`, `source_max`, `ingestion_min`, `ingestion_max` | Exact timestamp extrema; all null only for an explicitly empty partition |
| `published_at` | Publication time, no earlier than the latest ingestion timestamp |

Rows include the declared snapshot ID. Publish complete rows and their manifest
in one producer transaction, atomically switching the current pointer. Retain
older snapshots and their manifests for the approved replay period; do not update
old snapshot rows. Source read roles must not mutate either table. A snapshot ID
alone does not prove immutability; database access/retention controls and source
acceptance evidence remain necessary.

`publication_for_rows` computes a producer manifest from canonical, ordered rows
and **explicitly supplied** partition, snapshot, upstream revision and publication
time. It is a metadata helper, not owner approval or a substitute for consumer
validation. `jobs.common.data_access.demo` creates a new synthetic SQLite example;
it refuses to overwrite existing data and never fills metadata on real sources.

`jarvis-content-v1` is SHA-256 over a fixed encoding header, canonical schema
header, then canonical JSON rows in contract order, each newline terminated.
Headers include ID/version, ordering and canonical type/nullability/unit fields.
Object keys are sorted, UTF-8 is used without ASCII substitution, date/time values
use ISO dates/UTC microsecond timestamps, nonfinite numbers are rejected and float
negative zero is normalized to zero. The separate contract hash covers the entire
normalized contract, including constraints. The implementation and fixed golden
fixture define this version's encoding; incompatible changes require a new
checksum format, not rewriting old manifest values.

## Read and verify

```python
from datetime import date
from jobs.common.data_access import DataClient

client = DataClient.from_env()
table, evidence = client.read_partition("ohlcv_hourly", date(2026, 8, 11))
old, old_evidence = client.read_partition(
    "ohlcv_hourly", date(2026, 8, 11), snapshot="retained_snapshot_id"
)
```

The manifest and data are read in the same read-only database transaction.
SQLite snapshot isolation/PostgreSQL repeatable read prevents a concurrent
publication change from mixing metadata and rows. A full partition query cannot
add filters, symbols or alternative ordering. Projection is allowed because all
validation fields are still read. After consuming the full result, the engine
checks exact count/checksum, timestamp extrema, row rules, partition membership
and snapshot identity. Missing, ambiguous, pending or mismatched publications
fail. A closed-day empty partition needs its own zero-row manifest and checksum;
an absent partition is never assumed empty.

`read_window(dataset, start, end)` verifies every explicit calendar partition in
the half-open interval, with 1–3660 days and a default aggregate limit of one
million rows. Empty/closed days require explicit manifests. No exchange calendar
or missing partition is guessed. Each partition has its own verified snapshot;
this does not establish a single cross-partition transaction. Contracted
`read_partition(..., as_of=aware_timestamp)` supports publication-time selection:
choose the latest eligible manifest, require ingestion no later than cutoff, and
reject tied publication times. It can be combined with a retained snapshot pin.
Arbitrary bitemporal/filtered `as_of` queries remain unsupported. Immutable history
and truthful producer clocks are required; see [derived jobs](derived-jobs.md).

Ordinary filtered `read`/`scan` operations validate the returned rows but report
`contract_validation.verified=false`: they do not prove complete partitions.
Streams are provisional until fully exhausted; callers must not commit external
side effects from early batches. Production raw, derived and unclassified
sources require a registered contract. Explicitly operational metadata, including
the empty infrastructure fixture, can omit market-data contracts.

## Quarantine and publication gates

Set `RP_DATA_QUARANTINE_CONFIG` to a supported operational state profile:

```json
{"state":{"plugin":"sqlite","path":"/private/mounted/quarantine.sqlite"},"initialize":false}
```

Use a dedicated recoverable PostgreSQL database writer for production, with the
same verified-TLS/cloud-secret-reference rules as
[incremental state](incremental-consumption.md). `initialize=true` explicitly
bootstraps state schema 1; disable it after reviewed initialization. The store
reuses the private `feed_quarantine` table and does not require changing source
read permissions. Renderer/deployment configuration and notebook/DAG/feed
transport carry only the non-secret profile, never its credential values.

A rejection records a unique, private database receipt identifying the entire
rejected input scope: logical source/database digest/table-view, query/mapping
revision and hashes, contract, partition, publication/snapshot reference when
available, reason code and rejection status. It does not copy raw source rows,
credentials or unrestricted driver output. The rejected snapshot stays in its
controlled source database; retain it long enough for authorized investigation.
Bad/missing manifests still have query/partition identity; no missing IDs are
invented. If quarantine is unavailable, the read fails closed with
`quarantine_unavailable`. Connection outages do not become false quality findings.

The job harness tracks attempted database reads in its execution context. Every
read must finish with complete contract verification before `_SUCCESS` can be
written. Catching an exception, exiting a stream early, filtering away bad rows,
or supplying a forged result-metadata flag cannot turn incomplete reads into
publication evidence. Artifact objects may remain after failure but have no
success marker. Incremental consumers likewise finish source validation before
committing their owned checkpoint; sealed-range completeness remains their
separate frontier contract.

Success markers contain verified input lineage, exact publication checksums and
output-object byte counts/SHA-256 digests. Cached skips verify those object digests
and preserve the original marker; tampering blocks the skip and removes its
marker. Legacy markers without this evidence require an explicit rerun. A skip
does not rescan upstream history or detect a producer violating immutability;
use reviewed correction/replay procedures for new snapshots.

Reports identify database connections by logical alias and a non-secret identity
digest, plus the approved configuration fingerprint when available. They include
table/view, mapping/query version/hash, contract ID/version/hash, snapshot and
source revision, timestamp bounds, publication time, validated counts and
checksum. These are data lineage records, not the broader research run manifests
planned under P5.8. Keep configuration history and referenced source snapshots;
hashes alone cannot reconstruct missing inputs.

## Rollout and acceptance

Approve contracts and immutable-history/retention rules with the actual source
owner. Exercise current and retained snapshots, deliberate corruptions, role
allow/deny cases, quarantine outage/restore and representative volume in staging.
Introducing a contract changes incremental mapping fingerprints; migrate state
with matching history or perform an approved full replay. Never repair a
checkpoint, rewrite a manifest digest or mark a quarantined snapshot complete
merely to unblock deployment. Follow the [release policy](release-policy.md).

The local suite tests real SQLite and PostgreSQL, raw/derived contracts, schema
and value failures, completeness/checksum/contract-hash corruption, duplicate
publications, retained historical snapshots, concurrent publication isolation,
quarantine failure, cached artifact tampering and publication-bypass cases.
Cloud/source-owner and restore acceptance remain environment work.
[P5.4 derived-job validation](derived-jobs.md) adds explicit models, golden
fixtures, numerical tolerances, publication-time inputs and correction/replay.
