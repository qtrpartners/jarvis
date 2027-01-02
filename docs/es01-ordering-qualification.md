# ES-01 ordering qualification

Status: source implementation and local real-database qualification complete;
protected PR checks remain the source-merge gate. This completes the bounded
ES-01 ordering/index task and contributes only its query-stage portion of
PERF-003/009. It is not a production rollout or a general performance guarantee.

Accountable maintainer/source reviewer: `joshuamyers22`, under the existing
solo-owner source integration convention and explicit task instruction.
Implementation and automated verification: Codex. Production/source-owner index
approval remains with the existing named owners; agent verification is not a
substitute for release approval.

## Outcome and invariants

The portable compiler previously ordered every column by `(expression IS NULL)
ASC, expression ASC/DESC`. SQLite and PostgreSQL can sort unnecessarily because
this does not match an ordinary physical index. Both now retain explicit native
`ASC/DESC NULLS LAST` when the registered adapter advertises `native_nulls_last`.
SQLite advertises it only for its linked runtime version 3.30 or later;
PostgreSQL supports it on both qualified versions. Older SQLite and custom
adapters without the capability retain the previous SQL.

This chooses the plan's matching-index route, rather than omitting null handling
on a configured non-null promise. No source-proof cache, metadata introspection,
DDL, permission change, new connection, secret or retry is introduced. Logical
non-null declarations over physically nullable data still fail validation.
Projection, parameterization, key tie-breakers, null positioning, binary/C
collations, normalized date/time values, duplicate detection across batches,
checksums, snapshot identity, current grants and cancellation/cleanup stay intact.

The implementation is confined to the compiler and adapter capability declarations.
Its new tests use real SQLite and PostgreSQL, including computed views and changed
rows. Existing contract, governance, point-in-time and downstream research tests
remain acceptance gates. No protected check or security assertion was removed.

## Verification contract and evidence

Blocking conditions are any changed result/rejection/checksum, expanded runtime
authority, loss of cleanup, or failure of the real-engine semantic/plan matrix.
Representative matching-index fixtures must improve warm p95 over the conservative
query before claiming a measured benefit. Plan assertions are structural, not
complete optimizer-plan string snapshots. Timings are observations, not a fragile
millisecond threshold in the unit suite. Reassess after three evidence-changing
correction passes or one engineering day; unsupported workloads remain explicit.

- `tests/test_data_access/test_ordering.py`: 70 tests passed with SQLite plus
  PostgreSQL 16, and separately with SQLite plus PostgreSQL 17; no skipped engine
  cells. Covers both directions, nullable/composite keys, independent expected
  ordering, Unicode/collation, normalized time/date, projections/ranges, duplicate
  and null errors, computed views, changed data, contracted partition checksums,
  physical plans and conservative custom-adapter behavior.
- Affected data-access/research/resource/point-in-time gate: 346 passed, 6 skipped.
  The skipped cases are separate platform/runtime qualification, not PostgreSQL
  ordering acceptance. Full regression, lint, typing, package builds and protected
  candidate CI supply the remaining integration evidence.
- CI's existing `database plugin conformance` job runs the real-engine tests and
  both bounded benchmarks, then retains controlled `es01-ordering` artifacts.
  No test consumes production data or a cloud source account.

Local evidence below records exact compiler, adapter, benchmark and lock hashes,
Python/platform/DB versions, plans, returned-row identities, first observations,
alternating warm p50/p95, SQLite VM-step counts or PostgreSQL actual plan/buffer
observations, and fixture index construction/allocation costs. The source commit
field names the integration parent; the separate code hashes bind the measured
uncommitted candidate exactly. CI supplies committed-head observations.

All fixtures have 50,000 synthetic rows and fetch 1,001 rows (the compiler's
1,000-row request plus overflow sentinel). Each variant gets 15 alternating warm
reads. A first observation after fixture loading is not a cold-cache experiment.
PostgreSQL fixtures are loopback-only disposable containers (16.12 and 17.11),
SQLite is a temporary file (3.53.1); none is a production endpoint.

| Engine / workload | Conservative p50 / p95 ms | Native p50 / p95 ms |
|---|---:|---:|
| postgresql 16.12 / id ASC | 5.074 / 5.406 | 0.836 / 1.549 |
| postgresql 16.12 / id DESC | 16.312 / 16.936 | 0.864 / 1.103 |
| postgresql 16.12 / nullable score + id ASC | 5.637 / 6.319 | 0.863 / 2.162 |
| postgresql 16.12 / nullable score + id DESC | 17.058 / 19.198 | 0.926 / 3.202 |
| postgresql 17.11 / id ASC | 4.911 / 5.669 | 0.869 / 3.794 |
| postgresql 17.11 / id DESC | 16.626 / 17.241 | 0.901 / 1.718 |
| postgresql 17.11 / nullable score + id ASC | 5.291 / 5.727 | 0.884 / 1.368 |
| postgresql 17.11 / nullable score + id DESC | 17.545 / 18.313 | 0.846 / 2.529 |
| sqlite 3.53.1 / id ASC | 2.398 / 2.738 | 0.301 / 0.386 |
| sqlite 3.53.1 / id DESC | 18.980 / 19.762 | 0.391 / 0.435 |
| sqlite 3.53.1 / nullable score + id ASC | 3.562 / 3.733 | 0.388 / 0.427 |
| sqlite 3.53.1 / nullable score + id DESC | 19.497 / 21.000 | 0.287 / 0.313 |

Evidence: [SQLite](evidence/research/es01-ordering-2027-01-01/sqlite.json),
[PostgreSQL 16](evidence/research/es01-ordering-2027-01-01/postgresql16.json),
[PostgreSQL 17](evidence/research/es01-ordering-2027-01-01/postgresql17.json).
All native/control row identities match. These measurements exclude authority,
credentials, transfer to a remote client, Arrow conversion and validation; they
must not be presented as end-to-end research or production speedups.

## Qualified limits and source-owner index decisions

Both engines eliminate the full sort for matching single-key indexes and the
qualified descending composite index. PostgreSQL also eliminates the ascending
composite sort. SQLite's ascending nullable composite case still uses a partial
tie sort; the retained plan and real-engine regression document that limit. Its
measured benefit does not imply the tie sort disappeared.

PostgreSQL's descending NULLS LAST case uses an explicitly matching index; a
reversed ordinary ascending index has different null placement. Date/timestamp
normalization expressions and binary/C string collations must match physical
indexes before assuming a benefit. Those values have semantic tests, not a claim
that every existing date/symbol/snapshot query now has an efficient physical plan.
Computed views and schema disagreement remain supported without non-null proof.

Source owners review the compiled query/plan against representative authorized
workloads. The evidence records index build time and additional storage (SQLite
allocation growth with the freelist reclaimed, PostgreSQL `pg_relation_size`).
Additional indexes also cost writes, vacuum/maintenance and storage; sustained
write amplification, concurrent build impact and production workload economics
are unmeasured. Existing expression indexes matching the old boolean SQL can
prefer the previous plan. Assess that case before rollout instead of replacing
indexes automatically. Runtime readers never create or drop indexes.

## Reproduction and rollback

Install from the frozen lock with the development and GCP runtime extras, then:

```sh
uv run --frozen pytest -q tests/test_data_access/test_ordering.py
uv run --frozen python -m scripts.benchmark_data_ordering --engine sqlite --output .runtime/es01-ordering/sqlite.json
```

Set `JARVIS_TEST_POSTGRES_PORT` to a disposable loopback `jarvis_test` PostgreSQL
fixture using the existing synthetic test credentials, then repeat the tests and
run the benchmark with `--engine postgresql`. An unset port skips PostgreSQL tests
and cannot establish that engine's acceptance. Never point the synthetic fixture
at a deployed database. Benchmark row/repeat bounds and PostgreSQL statement/lock
timeouts limit the exercise; temporary tables/files disappear at connection close.

Rollback restores the prior compiler/adapter revision, or a reviewed registered
adapter omits `native_nulls_last` to use the unchanged portable expression.
Revert source through normal CI/release controls; no dataset or checksum migration
is needed. Any production index change is a separate source-owner action with a
reviewed removal/rebuild plan. Recheck the relevant plan before removing an index;
no automated DDL rollback runs in a reader.

Remaining work: broader PERF-003 date/symbol/snapshot workloads, PERF-009 cold/
remote/end-to-end/provider measurements, production index choices, ES-02–07 and
the existing maintenance/client/release gates. This task does not close them.
