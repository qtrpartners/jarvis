# ES-03 database read deadline qualification

Status: source implementation and local native fault qualification complete;
protected candidate CI remains the source integration gate. Production recovery,
source enablement and deployment retain their existing independent approvals.

Accountable maintainer/source reviewer: `joshuamyers22`, under the existing
solo-owner source integration convention and explicit ES-03 instruction.
Implementation and automated verification: Codex. Independent production and
source/provider acceptance remain with the existing named owners. This record
uses the production project template's latency-budget, evidence, resource-bound
and rollback guidance; synthetic tests do not establish production latency SLOs.

## Outcome and invariants

Previously the scan timer began after connection acquisition. The retained
delayed-startup proxy test demonstrates a successful legacy native connection
after at least 150 ms, then proves a 20 ms total read rejects the same delayed
endpoint before 150 ms. Authorization, SDK imports/credential lookup, DNS,
TLS/authentication, connect attempts and backoff can no longer escape that budget.

The public start event is entry to `scan`, `read`, `read_partition`, `read_window`
or `publications`, before any authorization/source I/O. The end event is return
after source cleanup and final authority/audit. One `time.monotonic()` deadline
propagates through owning-thread contexts; nested operations can only shorten it.
Wall-clock steps do not extend it. Publication timestamps and point-in-time
semantics continue using their existing UTC contracts.

For requested budget T, work ends at T minus `min(1 second, T/4)`. That reserve
belongs to finalization, not another query attempt. Its first cleanup entry fixes
an absolute end, capped by the public deadline. Later/nested cleanup cannot renew
it. Cancellation signals a shared event; a failure remains latched through outer
aggregate scopes. Late replies never turn a failed read into success. A caller
that explicitly cancels or catches a streaming error can close its context
without a duplicate error; its metadata still records `completed=false`.

Parameterization, query-only source grants, verified remote TLS, schema and
whole-partition checks, null/duplicate/order/checksum semantics, current grants,
final grant checks and audit allowlists remain enforced. Source connections stay
on their owning thread. State writes and partially fetched results are never
automatically replayed. Connection retries still occur only for approved
transient SQLSTATEs, before rows are delivered. No authority or secret cache was
introduced; scoped connection reuse still resolves the credential on every scan.

## Stage and resource contract

| Stage | Bound and failure behavior |
|---|---|
| Authority / audit | Operational database connections inherit the same deadline; blocked grants/audit fail before opening a market-data source. Failed audit finalization uses only the reserve. |
| Credentials / DNS | Fresh isolated interpreter, private length-prefixed JSON socket, 1 MiB message maximum, at most 32 resolved addresses. Eight immediate-admission helper slots per process; no executor queue. |
| SDK calls | Original absolute expiry is passed into the helper. GCP gets remaining RPC timeout with SDK retries disabled; AWS gets bounded connect/read timeouts and one attempt; Azure gets bounded transport/identity calls and disabled retries. Imports, credential discovery, SDK subprocesses and client close remain inside process containment. |
| Connect | Existing source cap is an additional ceiling starting before DNS. Numeric address avoids blocking libpq DNS; original hostname remains the verify-full/SNI identity. Native connect polling checks remaining budget/event in at most 10 ms wait quanta. No retry grants a fresh total budget. |
| SQL / fetch | Native libpq readiness waits and refreshed remaining-time statement timeout; server cursor fetches get the current remainder. SQLite has at most 10 ms native busy waits and a progress handler, with short bounded read-only lock retries. No partial-fetch replay. |
| Validation / consumer | Per-row and stage-boundary checks reject late results, including Arrow materialization and aggregate windows. Existing batch/row limits remain. Caller-owned blocking consumer work must return control to observe the deadline. |
| Cleanup | Native nonblocking PostgreSQL cancellation within the reserve, then physical close. SQLite progress/lock bounds remain active. Helpers are killed and reaped before values are returned. POSIX uses an owned process group; Windows attaches a kill-on-close Job Object before sending work and verifies zero active processes. |

Each helper kill/reap is capped at the lesser of 250 ms, the reserve and remaining
public time. There is no unbounded `wait`, `communicate`, executor future or
background read thread. Unknown reap/close status raises public
`ReadCleanupError`, sets `cleanup_verified=false`, retains the process handle
and/or scan capacity, and prevents successful completion. Capacity is released
only after verified closure. Drain/restart the affected worker after collecting
sanitized stage/cleanup metadata; do not automatically recycle an unresolved slot.

Darwin can reject a signal to an exited process-group leader. Such a refusal is
accepted only after bounded reaping and a separate group-absence readback; a live
or unreadable group remains an unresolved cleanup error. Windows virtualenvs may
launch the real interpreter beneath a redirector PID, which breaks socket sharing
targeted to the launcher. The helper follows [CPython's Windows spawn approach](https://github.com/python/cpython/blob/3.12/Lib/multiprocessing/popen_spawn_win32.py):
launch the base executable with `__PYVENV_LAUNCHER__` preserving the current
virtualenv, so socket sharing and Job attachment target the real interpreter.
Native host tests verify
the actual worker and its descendant belong to the assigned Job Object before
termination, then verify both are terminal, rather than assuming launcher PID
equals worker PID. [Post-correction native helper evidence](evidence/research/es03-read-deadlines-2027-01-01/host-signal-regression.json)
records 13 passed POSIX tests and the exact changed helper/test hashes; native
Windows/macOS candidate CI supplies the affected host acceptance.
Fault markers are written only after reaching the actual stalled action through
the IPC bootstrap; SDK-like descendants start after containment is installed.

There is no new result-size or memory guarantee: existing row/batch/materialized
API bounds apply, and ES-02 still owns streaming byte/RSS improvements. Helper
startup cost is charged to T and secrets are deliberately not cached; ES-05 owns
measured transport reuse. Sub-millisecond scheduler accuracy, OS/kernel stalls,
resource exhaustion during process creation, malicious native extensions and
arbitrary blocking Python UDFs are not hard-real-time guarantees. SQLite is
qualified for reliable local filesystems and built-in normalization functions.
Custom adapters must implement/advertise `end_to_end_deadline`; others fail before
source I/O. Trusting that capability is the existing trusted plugin boundary.

PostgreSQL bounded reads require libpq 17+ nonblocking cancellation APIs; the
frozen Psycopg binary 3.3.5 uses libpq 18.6. Older externally supplied libpq fails
before credentials/source work. GSS/SSPI negotiation is disabled rather than
allowing synchronous negotiation in an ostensibly nonblocking poll. Supported
paths are the existing password, workload-token, unencrypted certificate and local fixture
trust mechanisms. TLS verification and current source-role permissions are not
relaxed. Native driver integration is covered by the frozen-lock tests; upgrading
Psycopg/libpq requires repeating them.

OpenSSL client-key passphrase prompts are synchronous even inside libpq connect
polling. Bounded reads supply a fixed nonempty non-secret `sslpassword` sentinel
to suppress prompting; unencrypted keys ignore it. Encrypted/engine-backed client
keys require a separately qualified noninteractive profile, rather than falling
back to stdin or hardware-engine callbacks. Server certificate/hostname checking
and database credential/grant checks remain unchanged. The native fault test
generates an encrypted synthetic client key, reaches real TLS setup, and keeps
the child interpreter's stdin pipe open while requiring bounded exit without a
passphrase prompt. It needs the local OpenSSL CLI solely for fixture generation.
[Final driver/helper observations](evidence/research/es03-read-deadlines-2027-01-01/driver-noninteractive-regression.json)
retain this test and the 13 process-ownership regressions with their exact file
hashes; final candidate CI repeats the affected source paths.

## Evidence and reproduction

Local platform: Darwin 24.1 arm64, Python 3.12.14, SQLite 3.53.1, Psycopg 3.3.5 /
libpq 180006. PostgreSQL uses disposable loopback fixtures and synthetic
`jarvis_test` data/credentials (PostgreSQL 16.16 and 17.11). Native provider credential accounts, remote
production endpoints, production load/tail distributions and cost measurements
are outside this exercise. Fault assertions include scheduling tolerance and
verify cleanup/backend state; they are not production p99 claims.

[Controlled local observations](evidence/research/es03-read-deadlines-2027-01-01/local.json)
bind the frozen lock and exact runtime/test file hashes to 36 passed fault tests
plus 59 contract/timing regressions (95 passed in total)
and four SQLite parameter cells skipped because they exercise PostgreSQL-only
behavior (the corresponding PostgreSQL cells passed). In that isolated 16.16
run, the delayed legacy connect took 171 ms, the 20 ms total read rejected it in
15 ms, 200 ms TLS/authentication budgets rejected stalls in 150–152 ms, and a 200 ms
active-query budget cancelled/recovered in 154 ms. Four 600 ms helper faults
returned after verified termination in 452–456 ms. A one-second read with stalled
cleanup rejected completion in 261 ms, using its 250 ms reserve. These are single
synthetic observations, not distributions or speedup claims. Native conformance
plus faults on 16.16 separately passed 79 tests with six unsupported parameter
cells skipped. The full local regression passed 2,160 tests with 39 skips before
the final aggregate-window/finalization regressions were added; final affected and committed CI
results supply the remaining candidate evidence.

| Evidence | Actual boundary / expected result |
|---|---|
| `tests/test_data_access/test_deadlines.py` | Real TLS/auth stall; delayed startup comparison; retry budget; active PostgreSQL SQL/server-cursor cancellation with no active owned backend query; long SQLite SQL and exclusive lock; cancellation before authority; aggregate partition budget; distinct total/query timing; fresh credentials under connection reuse; reserved cleanup; unverified close; unsupported plugin rejection. |
| `tests/test_governance/test_deadlines.py` | Native PostgreSQL locks on authority and audit tables; bounded failure before source connection, no completed governance event, successful fresh read after lock release. Existing governance suite retains revocation/current-grant tests. |
| `tests/test_host/test_read_deadlines.py` | Real stalled subprocess DNS/credentials, partial IPC frame, SDK-like descendant, event cancellation, late-value rejection, reaping/capacity recovery, no new background threads, and simulated missing reap readback failing closed. Fixed reserve/nested deadline checks, including new helper/driver connections after the work cutoff using only the original finalization reserve. |
| `tests/test_data_access/test_secret_deadlines.py` | SDK boundary doubles verify remaining timeouts, retry settings and close on success/failure. These are SDK contract tests, not live GCP/AWS/Azure qualification. |
| `scripts/check_installed_startup.py` | Built wheel installed into an isolated environment; helper DNS invoked outside checkout, including a Unicode directory, without checkout `PYTHONPATH` or user-main imports. |

Install the frozen development/runtime dependencies, then use a disposable local
PostgreSQL fixture, never a deployed database:

```sh
uv sync --frozen --extra dev --extra gcp --extra workspace
JARVIS_TEST_POSTGRES_PORT=<disposable-port> uv run --frozen pytest -q \
  tests/test_data_access tests/test_governance tests/test_dashboard/test_operations.py \
  tests/test_host/test_read_deadlines.py \
  --junitxml=.runtime/es03-read-deadlines/native-tests.xml
uv run --frozen python scripts/check_installed_startup.py
```

An unset port skips PostgreSQL cells and cannot qualify that engine. The existing
CI jobs exercise the database gate on PostgreSQL 17, governance on PostgreSQL
16/17, and process containment/installed wheels on Linux, macOS and Windows.
Retained candidate JUnit artifacts identify the commit, OS/engine job, scenario
outcomes and elapsed observations. Normal conformance/contract, governance,
derived/research/point-in-time and dashboard checks are required alongside fault
tests. No protected check or validation assertion is removed.

Metadata keeps legacy `elapsed_seconds` (stream lifetime) and separately reports
`total_elapsed_seconds`, `query_elapsed_seconds` (execute/fetch waits), allowlisted
`phase_elapsed_seconds`, effective timeout, reserve, cleanup time/verification and
failure stage. Window metadata accumulates actual partition query/cleanup timings
under the single outer total. Timings may overlap (connect includes DNS/credential acquisition);
do not sum phases as disjoint service time. They contain no SQL, endpoint, token,
secret value or credential/provider exception. Timeout metrics and successful
audit completion are distinct from a denied/failed attempt.

## Stop conditions and rollback

Block source integration on a late completed result, leaked active query/helper,
unbounded wait, failed cleanup readback reported as clean, changed validation or
permission result, or a failing affected native/OS matrix. Reproduce the failure
at the recorded lock/runtime revision before changing an assertion. Do not add
fallback threads, broaden grants, cache authority or silently remove SDK bounds.

Rollback through a reviewed source revert to main `56a9c105750daab190c6bc39761252bd20744c64`
and normal release checks. That restores the old post-connect timeout weakness;
disable affected source reads until requalified if an end-to-end bound is required.
No data, checksum, schema, checkpoint or grant migration is required. There is
no production resource created by this change. Disposable task database fixtures
must be removed after identity/ownership verification.

Remaining work: ES-02 and ES-04–07, live provider/identity and managed TLS endpoint
qualification where required, ES-05 scoped SDK lifecycle/reuse measurements,
production recovery and the existing release/source-owner gates.
