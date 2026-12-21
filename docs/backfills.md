# Backfill exercises and recovery

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P5.7 is complete locally for the declared database-backed P&L/risk models. A
repeatable drill runs real OHLCV export, P&L and risk job processes over a bounded
calendar window, kills workers, retries from durable input plans, forces reruns
and rebuilds downstream risk after an upstream database correction. It checks
all final partition receipts and artifact hashes. This is synthetic local
qualification, not live-source, cloud-service or full Phase 5 acceptance.

## Reproduce the drill

Run from the repository root with the frozen development environment. Use an
empty private directory; the command refuses existing contents and production or
governed-notebook contexts:

```sh
uv run --frozen python -m scripts.exercise_backfills run \
  --directory /private/tmp/jarvis-backfill-sqlite --days 5 --symbols 200
```

For PostgreSQL, start a disposable local PostgreSQL 17 service with database
`jarvis_test`, user `postgres` and synthetic password `jarvis-test-only`. Pass its
loopback port:

```sh
uv run --frozen python -m scripts.exercise_backfills run \
  --directory /private/tmp/jarvis-backfill-postgresql \
  --postgres-port 5432 --days 5 --symbols 200
```

The PostgreSQL producer creates a fresh random `bf_...` schema and drops only that
schema afterward. SQLite stays inside the new private directory. No production
connection profile or cloud artifact root is consumed. The fixture window ends
2026-12-20; parameters allow 2–10 days and 2–1000 instruments. Fixture publication
clocks simulate known-at times; do not adapt those synthetic timestamps into a
real producer's publication records.

The default five-day window has 200 instruments, 24,000 raw bars, 1,000 positions,
12,800 historical P&L rows and 74 source publications. Each risk calculation has
60 explicitly published observation days. Five dates produce 15 final output
partitions. The minimum sample is the existing model policy, not statistical
approval for a trading book. See [derived-job limits](derived-jobs.md).

The directory retains a durable `input-plans.json`, `journal.json`, private
attempt logs, artifacts/archives and a final `report.json`. The report is written
only after every scenario and final integrity check passes; a failed run records
`failure.json` instead. Preserve failed-run logs for diagnosis and use a fresh
directory for a new complete qualification. The worker-only command is an
internal fault-injection path, not a production dispatcher.

These workers call the ordinary development job harness in bounded subprocesses.
Each normal worker has a 60-second drill deadline; controlled interruption must
reach its boundary within 30 seconds and is killed with SIGKILL. Production
resource admission and cloud CPU/memory/timeouts are not requalified by this
local test. The supported live path remains the governed container entrypoint
and [named resource policy](resource-classes.md).

## Exercised behavior

1. Preflight full database publications and save a pinned P&L/risk input plan for
   each date. Complete one day and preserve its success receipts byte for byte.
2. On the next day, kill P&L after writing the Parquet candidate and part of its
   input-plan object. Confirm the worker exits from SIGKILL, temporary bytes
   remain, and no success marker exists.
3. Reload the durable journal/plans and resubmit the date range in fresh job
   processes. Completed days are verified and skipped without rewriting their
   receipts. The incomplete day retries; later dates finish normally.
4. Force the final day's jobs with unchanged inputs. Verify byte-identical
   artifacts and exact declared output paths/row counts.
5. Publish a new raw database revision for the final day. Kill a restated P&L
   while its content-addressed archive contains one complete object and another
   partial object. Retry without overwriting that complete object's bytes or
   modification time. Verify the synthetic correction is exactly -100 P&L.
6. The isolated upstream producer rereads the corrected raw bars and positions
   through database connections, computes the corrected P&L and publishes a new
   derived database snapshot. Rebuild risk against this publication and verify
   that its pinned input identity changes. This producer exists only inside the
   exercise; the jobs do not gain an automatic production write-back path.
7. Replay both original P&L and risk from their retained database snapshot pins,
   despite later current revisions, and verify the original artifact bytes.
8. Inject an extra committed `part-001.parquet`. The forced job must fail and
   expose no new success marker. The extra object must remain for investigation.
   Only the drill operator removes its known injected object, then retries.
9. Check every final partition and assert source row/publication counts changed
   only for the deliberate upstream correction. Database uniqueness constraints
   protect source snapshot keys; consumers perform no source writes.

Artifact bytes are inspected only for integrity checks and deliberate fault
injection. No market-data consumer reads a Parquet artifact as its numerical
input; all raw and derived inputs come through database adapters.

## Recovery contract

OHLCV export declares exactly `part-000.parquet`; P&L/risk declare that file plus
`input-plan.json`, `policy.json` and `validation.json`. The harness checks the
closed set on both publication and cache hits. Unknown files cannot silently
become extra backfill rows or be accepted in the success receipt.

Before retrying an unpublished output, the harness removes only writer temporary
objects ending `.tmp-<32 hexadecimal characters>`. It never automatically
removes a complete unknown object. Forced runs invalidate the latest success
marker before replacing its candidate. Prior content-addressed archives remain
available. A published prefix is never silently cleaned as a recovery operation.

An incomplete archive can resume only when all existing complete objects match
the deterministic candidate's object path, size and checksum. Recovery removes
unfinished writer temporaries and copies missing objects; it does not replace
existing complete objects. Changed or extra objects fail closed. Published
archives must match exactly, including absence of temporary debris; damaged
published archives require operator investigation and restore rather than repair
in place. Successful publication still requires complete source validation and
matching latest/archive artifact manifests.

All of this retains the existing **single writer per job/date** requirement.
Drain scheduled/manual writers before recovery. The filesystem helpers and
object copies do not implement distributed fencing, conditional puts or an
all-or-nothing multi-object transaction. Do not delete another worker's temporary
objects while it is active. If a controller disappears while a cloud worker may
still run, resolve/cancel that provider execution and verify it is terminal
before retrying. An absent local process alone does not prove a remote job ended.

## Run an operational backfill

1. Record the approved environment, date range, jobs, immutable code/runtime,
   source contracts, original/restate mode, knowledge cutoff and downstream
   impact. Confirm retained publications exist for every required calendar day,
   including the full risk lookback and prior-day positions. Missing is not zero.
   Use `as_known` only if eligible historical publications exist; late inputs need
   an explicit restatement cutoff, never a backdated producer manifest.
2. Drain overlapping schedules and other writers. Check source permissions,
   quarantine/audit state, archive retention, capacity and P5.5 daily reservations.
   A five-day range does not authorize unbounded parallel submission. The current
   large-memory class reserves 57,840 vCPU-seconds per attempt, so even without
   other work at most two such attempts fit the daily 172,800 reservation units.
   Chunk the work and retries accordingly; never reset the ledger to bypass quota.
3. Save the reviewed input plans and job/date progress. Run upstream database
   producers through their approved publication procedures first. Exported raw
   objects and generated P&L Parquet are artifacts; they do not supply downstream
   market-data reads. Wait for the required derived database publications before
   rebuilding risk.
4. Submit one governed `ctl run <module> --date YYYY-MM-DD --remote` at a time in
   dependency order with the reviewed profile/policy settings. Record provider
   execution IDs and verify the provider reaches terminal success, then check
   `_SUCCESS`, exact artifact inventory/hashes and pinned input evidence. AWS
   submission and manual ACI creation are asynchronous; their CLI return alone
   must not advance the backfill. Do not pass a P&L replay plan to a risk job.
5. On interruption, determine whether the worker is still running, retain its
   receipts/logs and resume from recorded input plans and verified complete
   partitions. Retry a failed unpublished candidate only after the single-writer
   condition is restored. Conflicting committed objects need investigation,
   not automatic deletion or checksum replacement.
6. For forced reruns or source corrections, retain the original archives, use
   explicit replay/restatement settings and rebuild the affected downstream
   database publications and risk dates. Compare expected correction deltas,
   including overlapping lookback windows. Verify row counts, uniqueness,
   complete source lineage and final artifact inventories before resuming schedules.

This runbook does not create a new generic cloud backfill controller or infer
provider status from output-file presence. Airflow retries and manual submission
still use existing dispatch and resource controls. Wider research promotion and
run-manifest tooling belongs to P5.8.

## Evidence and remaining acceptance

The checked-in [SQLite report](evidence/backfills/sqlite.json) and
[PostgreSQL report](evidence/backfills/postgresql.json) contain scenario results,
source counts, artifact digests and code/lock hashes for the five-day synthetic
runs. Private attempt logs and transient fixture paths are not published in those
reports. The automated suite repeats both database paths with a smaller fixture
and separately checks archive conflicts and published-prefix protection.

Live source-owner/risk-owner review, representative real volume and duration,
provider interruption/cancellation, cloud object-store consistency, restored
source/control state and the Phase 5 30-day scheduled proving period remain
outstanding environment acceptance. Local P5.7 completion does not satisfy those
exit gates. P5.8—the reproducible research workflow—is next.

## Local verification record — 2026-12-20

| Exercise | Window | Instruments | Attempts | Final partitions | Result |
|---|---|---:|---:|---:|---|
| SQLite | 2026-12-16 through 2026-12-20 | 200 | 30 | 15 | Pass |
| PostgreSQL 17 | 2026-12-16 through 2026-12-20 | 200 | 30 | 15 | Pass |

Each exercise includes two SIGKILL interruptions and one deliberate duplicate-file
failure. All 15 final artifact digests match across the engines. Every report's
source/lock hashes were checked against the final implementation.

The full regression suite with PostgreSQL passed **438 tests, with 3 skipped**.
Ruff lint, affected-file formatting, `mypy jobs ctl` (43 source files), frozen
offline dependency check (353 packages), ownership/source-input checks,
whitespace checks and source/wheel builds passed. No infrastructure, release
image or production workload was deployed.
