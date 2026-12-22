# Incremental database consumption

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P6.2 adds [bounded consumer metrics](platform-metrics.md), including optional
source-owned `availability_time_column` measurements. Absent availability metadata
keeps publication lag unknown and preserves the prior checkpoint fingerprint;
enabling a new mapped column requires the normal reviewed identity transition.

P5.2 replaces the vendor websocket feed with a database polling service. The
consumer reads through the [P5.1 plugin API](data-access.md); database provider
and placement remain independent of compute placement. No vendor subscription,
HTTP acquisition, object-file input fallback, or native CDC replication slot is
opened. A database view populated by an upstream CDC publisher may supply the
same sealed change-log contract.

## Source contract: publish complete history, then its frontier

Configure two logical datasets on the same database source:

| Dataset | Required non-null columns | Meaning |
|---|---|---|
| Changes | `sequence` int64, entity key columns, `revision` int64, `operation` string, `updated_at` aware timestamp | Immutable committed events, ordered by globally unique contiguous sequence starting at 1. Business payload columns may be nullable for tombstones. |
| Frontier | `complete_through` int64, `first_sequence` int64, `epoch` string, `published_at` aware timestamp | Exactly one row declaring the immutable, fully committed range still available for replay, its generation and publication heartbeat. |

Column names for sequence, revision, operation and event time are configurable;
frontier column names are fixed. Map physical names and canonical types through
the plugin configuration. Entity keys and the control columns must be distinct.
`operation` is `upsert` or `delete`; revisions are positive and monotonic per
entity. Corrections append a new sequence with a higher revision. Deletes append
a higher-version tombstone; missing rows alone do not mean deletion.

The upstream publisher must commit events before or atomically with advancing
`complete_through`, and must never insert, modify or delete an event below that
frontier except declared retention strictly below `first_sequence`. Advance the
frontier only across complete contiguous committed history. A PostgreSQL SERIAL
or IDENTITY allocation, a timestamp, or the maximum visible row ID is **not** a
safe commit frontier: rollbacks and transactions committing out of order create
gaps. Supply a transactionally sealed change log or reviewed equivalent view;
the consumer never guesses missing events or renumbers a source sequence.

The empty log has `complete_through=0`, `first_sequence=1`. Heartbeat
`published_at` even when no events arrive. Change `epoch` when rebuilding/replacing
history. Retain source history long enough for the longest approved consumer
outage and restore/replay interval; checkpoint lag must not outrun that retention.
Published ranges are immutable. Reconciliation checks a bounded recent window;
it cannot detect arbitrary mutation outside that window, so the upstream contract
also requires database controls, ownership and acceptance evidence.

## State, checkpoints and delivery semantics

`IncrementalConsumer` polls a bounded range after the committed checkpoint,
verifies every expected sequence, and commits these items together:

- The latest materialized entity version or tombstone in `feed_records`.
- Per-sequence content receipts in `feed_receipts`.
- The source epoch/mapping fingerprint and checkpoint in `feed_checkpoint`.

State uses an explicitly configured writable SQLite or PostgreSQL database.
Source adapters remain read-only. These operational tables are separate from
Airflow metadata and must be owned by the consumer's state writer. Initialize
schema version 1 explicitly with `--initialize`, or the reviewed configuration
flag `initialize=true` for first bootstrap. Disable that flag afterward in normal
production configurations. Initialization only creates this version's tables;
future schema migration requires a reviewed migration/restore procedure.

SQLite uses private files, WAL and `synchronous=FULL`; PostgreSQL uses ordinary
read-write transactions and checkpoint-row locking. Both compare the expected
checkpoint inside the transaction to reject a competing consumer. A crash before
commit rolls back records, receipts and progress. A crash or lost acknowledgement
after commit resumes from the saved checkpoint without applying those events
again. Identical repeated entity revisions are counted as duplicates; older
revisions are counted as stale and cannot resurrect a deleted/newer entity.
Conflicting content under an existing revision blocks the range and quarantines
the event. There is no acknowledgement or partial success on a failed range.

This guarantee covers the owned state database only. It does not provide exactly
once side effects in a separate API, object upload, or downstream database. Add a
transactional outbox/idempotent destination protocol before such publication.
Consumers can expose approved views over `feed_records` through the same P5.1
plugin interface; payloads are JSON with canonical UTC/date values.

## Configuration and deployment

Use [the empty fixture source mapping](../config/data-access/incremental-fixture.example.json)
and [consumer configuration](../config/data-access/incremental-consumer.example.json)
as structural examples. Replace the fixture source with approved database
connections and real change/frontier mappings. Set these single-line non-secret
JSON settings in a reviewed runtime overlay:

- `RP_DATA_ACCESS_CONFIG`: P5.1 source/dataset mappings.
- `RP_INCREMENTAL_CONFIG`: consumer ID, dataset names, entity keys, state profile,
  batch/reconciliation limits, polling/deadline/backoff and freshness thresholds.

State profiles use the same connection/secret-reference fields as P5.1 but grant
explicit writes only to consumer-owned tables. Use a dedicated operational
database/schema and service identity, never an Airflow metadata connection.
Production PostgreSQL requires verified TLS and attached-identity secret retrieval;
local credential environment variables remain development-only. The source read
principal should have no write permission. The state writer should have no source
administration authority. Reviewed bootstrap may need CREATE permission; remove
it after initialization and grant only SELECT/INSERT/UPDATE on state tables.

For SQLite, `/data/feed-state/state.sqlite` is the container default in the
example. Compose mounts `feed-state` there; `RP_FEED_STATE_HOST_PATH` may instead
select an approved persistent host directory. Ordinary container volumes survive
container replacement but do not establish VM-loss recovery. Production must
use either a recoverable PostgreSQL state database or a verified independent
persistent disk/mount, backups, capacity monitoring and restore tests. Provision
mount ownership for UID 50000 before rollout; no implicit mount formatting or
cloud resource change is performed by this feature. Do not use network-mounted
SQLite with unqualified locking/durability semantics.

Run one bounded cycle or check readiness with:

```bash
python -m jobs.feed --initialize --once
python -m jobs.feed --health
python -m jobs.feed
```

The image's `feed` entrypoint forwards these flags. SIGTERM/SIGINT stops between
bounded polling cycles; an in-flight completed range may commit before exit.
Compose reserves 180 seconds for shutdown, and abrupt termination still relies
on transactional rollback/restart. Default source scans each have a 30-second
deadline; connection attempts and state statement/lock waits are separately
bounded. Review larger configured deadlines against the shutdown budget.

The feed Compose health check verifies a fresh successful poll. It does not
merely report that the process exists. The staging/production validation profiles
now run an empty, heartbeat-updated SQLite source under the retained
`heartbeat-fixture` service name. It produces no market events and exercises the
actual database polling/checkpoint path. The ordinary production renderer requires
both database and incremental mappings. Old `RP_FEED_WS_URL`, source/dataset and
flush settings remain parseable for configuration migration but are unused by
the new feed; setting them cannot activate vendor acquisition.

## Failure, reconciliation and recovery

Each cycle first re-reads up to `reconcile_rows` recent receipts (default 100),
then consumes at most `batch_rows` new events (default 1000). Missing sequences,
expired required history, regressing frontiers, source epoch/mapping changes,
mutated sealed history, invalid entity versions and malformed schemas stop
progress. Invalid payload/conflict receipts go to `feed_quarantine`; schema errors
record a failed-range receipt without exposing raw driver results. Quarantine is
private database content and may contain market data; logs contain error codes
and counts only. A failed quarantine write also leaves progress unacknowledged.

There is no automatic skip, rewind, source substitution, epoch repair or receipt
pruning. Diagnose and obtain source-owner approval before repairing an unconsumed
range or performing a full state rebuild. Preserve the original quarantine
receipt. If history expired or an epoch changed, restore a consistent snapshot
of **all** state tables plus matching source history, or rebuild a fresh reviewed
consumer from a complete source log/baseline. Never advance a checkpoint manually
to hide a gap. A fresh consumer starts at sequence 1 and refuses an already
truncated log; snapshot-baseline imports are not implemented.

Source connection/timeouts retry with exponential jitter capped at
`max_backoff_seconds`, exiting after `max_failures` consecutive failures so the
existing supervisor can apply its restart budget. Contract/state failures exit
immediately; diagnose them rather than repeatedly restarting. A successful poll
resets the failure count. No outage updates the checkpoint or its poll heartbeat.

`feed.poll_completed` emits checkpoint/frontier, backlog, consumed/applied/
duplicate/stale counts, frontier age, event lag and duration. Event lag continues
to age during idle polls; frontier age distinguishes an idle but live publisher
from a stalled one. `feed.source_unavailable` records bounded retries;
`feed.contract_failed` records an error code and gap count. Alert on source lag,
backlog approaching the retention boundary, gaps/quarantine, failed state writes,
state disk/database capacity and stale readiness. Dashboard/paging rollout remains
Phase 6 work.

Before production, exercise the real source's seal/retention semantics, secret
and role boundaries, state backup/restore, VM replacement, network failures,
representative throughput and the configured shutdown budget. Earlier websocket
heartbeat acceptance does not qualify this new database path. Roll back only to
an image/configuration supporting this state schema and feed contract; an older
websocket implementation is not a compatible recovery target. Follow the
[release policy](release-policy.md) for this operational contract change.

## Verification

The shared SQLite/PostgreSQL suite exercises corrections, duplicates, tombstones,
restart, precommit failure, lost commit acknowledgement, process kill, sealed and
unsealed ranges, retention gaps, conflicting/mutated history, schema quarantine,
source outage, concurrent checkpoint claims and bounded retry logging.

```bash
JARVIS_TEST_POSTGRES_PORT=5432 uv run --frozen pytest -q tests/test_data_access
```

Use the isolated test database described in [data-access.md](data-access.md).
The CI database conformance job runs these cases on a real local PostgreSQL
service. Managed-cloud and production restore acceptance remain environment work.

## Data-contract integration

Production market change logs must register [a raw data contract](data-contracts.md)
with source/ingestion timestamps and snapshot/epoch identity. Choose keys appropriate
to immutable events (for example sequence), rather than requiring each entity to
occur only once in the log. The plugin validates the entire polled range before
`StateStore.apply`; rejected ranges cannot advance the checkpoint and retain their
quarantine evidence. Frontier/empty infrastructure datasets are explicitly
operational. Row validation does not by itself prove a complete day; sealed-range
completeness remains the P5.2 source frontier contract. Introducing a contract or
changing a mapping alters the consumer fingerprint and requires reviewed state/
history migration or a complete replay, never an automatic checkpoint repair.
