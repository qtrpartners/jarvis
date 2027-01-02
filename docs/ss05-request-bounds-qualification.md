# SS-05 request ingress and authority budgets

Status: source implementation and local qualification; protected candidate CI is
the source integration gate. Production recovery and release/provider enablement
retain their existing gates.

Accountable maintainer/source reviewer: `joshuamyers22`, under the existing
solo-owner source integration convention and explicit SS-05 task instruction.
Implementation and automated verification: Codex. This record follows the
production project template's latency/resource-budget, evidence, stop-condition
and rollback guidance. Synthetic functional results do not establish a production
latency/capacity SLO or acceptance of an unseen external ingress appliance.

## Protected boundary

The owned Hub, managed workspace, collaboration and dashboard HTTP listeners use
the pinned Tornado HTTP message-delegate interface to reject headers, encodings
and declared body lengths before body buffering or automatic form parsing.
Chunked bodies receive the same cumulative byte bound. Aggregate body reservations
are held through response completion/connection reuse or close; disconnect and
timeout release them. This bounds buffered receipts across simultaneous senders,
including chunked senders whose length is unknown at admission.

The owned Node adapter wraps the lockfile-pinned configurable-http-proxy 5.4.0
CLI. It retains maintained routing, Host, TLS, authenticated route API and
WebSocket handling. Both public and administrative HTTP servers receive parser,
connection and receipt limits. The owned Hub proxy client supplies an explicit
JSON payload type while retaining maintained API authentication, semaphore,
retry and route operations. Byte counting does not start the request stream
before the maintained async router is ready, and does not forward an over-limit
chunk. Header count is rejected explicitly rather than silently truncated.

Management JSON helpers check raw bytes, media type and encoding before UTF-8 or
JSON decoding. Malformed/non-object/deep JSON fails with a bounded client error;
the helper does not invoke the upstream debug logger that can print bad bodies.
The frozen JupyterLab RTC client sends its session JSON as Fetch's explicit
`text/plain;charset=UTF-8` type. Only that native session PUT additionally accepts
this exact media type, with a 512-byte receipt cap, strict UTF-8/JSON and the
existing exact notebook-session shape, path and current permission checks.
Missing types, other text charsets and non-JSON management types remain denied.
Requests cannot select their principal, project, service or protected worker lane
through forwarding headers or additional JSON fields. Schema, scope, native
individual/grant, release and generation checks remain required.

## Receipt budgets

| Resource | Bound |
|---|---|
| Request target | 8,192 UTF-8 bytes |
| Headers | 16,384 bytes; at most 100 fields; ambiguous duplicate singleton headers rejected |
| Connections | 128 per owned HTTP server; excess connections are closed |
| Header/TLS receipt | 10 seconds; Node explicitly bounds TLS handshake; Tornado starts its header deadline before TLS/read completion |
| Body receipt | 10 seconds for Hub/collaboration/dashboard and known management proxy routes; 30 seconds for private workspace/general proxy uploads; progress does not extend the deadline |
| Compression | HTTP request encodings other than `identity` rejected; no request inflation is attempted |
| Proxy upstream wait | 150 seconds, preserving the existing 120-second cold-start contract and cleanup margin |

| Body class | Per-request ceiling | Aggregate buffered backend receipts |
|---|---:|---:|
| Hub workspace/share controls and login/dashboard HTML forms | 8,192 bytes | 16 MiB per Hub |
| Project/research-record API and record forms | 128,000 bytes, matching the native record contract | same Hub budget |
| Collaboration management/approved notebook initialization | 4,100,000 bytes | same Hub budget |
| Collaboration connection audit | 128 bytes | same Hub budget |
| Dashboard start/stop and backend events | 256 bytes at JSON decoder; transport never exceeds 1,024 bytes | same Hub budget |
| Dashboard release management | 1,024 bytes | same Hub budget |
| Private workspace | 64 MiB | 128 MiB per private server |
| Collaboration server | 4,100,000 bytes; document-session request 512 bytes | 16 MiB |
| Dashboard server/widgets | 32,768 bytes, further reduced by reviewed widget limits | 2 MiB |
| Proxy route API | 8,192 bytes | maintained bounded streaming/read path |

Hub bodies accept JSON UTF-8 or bounded URL-encoded forms on compatible form
routes. Protected JSON management routes reject form and other media types before
automatic parsing. Multipart/opaque Hub bodies are unsupported. Private notebook
uploads retain their separate bounded workspace contract. The central proxy can
stream a private request under its general ceiling; each destination still
enforces its narrower role/route ceiling, including when reached directly.

Parseable early rejections return 4xx. Tornado may close immediately at its header
buffer or receipt deadline; a response is not promised for an incomplete HTTP/TLS
message. Proxy/body checks use 413/415/431/408 as applicable. Transport-rejected
receipts never reach management decoding; decoder failures never reach mutation.
Recovery is tested with a subsequent
authorized request and with a newly revoked grant.

Managed WebSocket message ceilings are explicit: 16 MiB for private notebook
channels, 4,100,000 bytes for collaboration and 32,768 bytes for dashboard viewers.
Existing route/message validation and active native permission timers remain in
place; HTTP receipt timers do not expire an upgraded stream's normal lifetime.
Session-pinned dashboard paths receive the same widget byte/type limits as their
logical routes. Route-specific limits are always capped by the listener's role
ceiling, including requests addressed to another role's management path.

## Authority admission and ownership

All native worker admission is finite. The absolute ES-03 deadline starts at
admission, including the global and per-principal waiting periods. The defaults
below are per configured Hub process. The project key covers all its services;
principal keys combine trusted project/Hub identity and the maintained
authenticated username. Independent controller processes have independent budgets;
their aggregate deployment budget must account for the configured controller
count. This change does not introduce a distributed quota service.

| Lane | Threads / additional queue | Purpose |
|---|---:|---|
| Authority | 4 / 16 | Ordinary reads and management facts |
| Revalidation | 4 / 32 | Live permissions, backend audit/activity and identity refresh |
| Control | 2 / 0 | Revoke, stop, cancellation, unpublish and cleanup |
| Lifecycle | 4 / 0 | Preparation, publication, checkpoint, initialization and restore |
| Maintenance | 1 / 0 | Reconciliation, native liveness and Hub grant projection |

Nominal capacity is 15 native threads and 63 admitted operations, with the scoped
limits below further restricting admission. Revalidation and maintenance cannot
be occupied by ordinary lifecycle/read work. Bulk initialize/share/publish work
does not use control capacity. A validated cleanup action routes its prerequisite
native reads to control as well; it cannot be blocked behind ordinary reads.
Internal reconciliation uses its own lane.

When the optional project/record surfaces are enabled, their adapter has eight
dedicated native threads, eight admitted operations and no additional queue.
Each principal can admit two operations, leaving six slots for peers. The
30-second absolute operation budget and native cancellation/cleanup ownership
use the same worker implementation. A compatibility gate releases only when an
unsubmitted operation is known not to have run or a real worker exits cleanly;
unknown cleanup quarantines it. Record revocation/private-visibility changes use
the separate control lane. With this optional adapter, the physical total is
23 native threads and 71 admitted operations. Native grants, exact revisions and
the existing project/record validation remain unchanged.

Authority/revalidation defaults permit two native operations per principal.
Authority allows six additional waiters; revalidation reserves sixteen for the
browser's overlapping identity/permission/asset requests, capped at eighteen
admitted operations per principal. Principal waiting happens asynchronously,
without occupying another principal's native threads. All waiting operations
also consume finite global, project and service admission. The project default
is 16 admitted operations per ordinary lane and service default is 12.
Revalidation's project/service floors equal its finite physical reserve (36 at
the default four threads), supporting ten overlapping widget/identity/stream
checks and a new browser's six asset reads. Lifecycle/control/maintenance allow one admitted operation per
principal. Per-principal concurrency/rate bounds span that caller's tokens and
services; a new token does not reset them.

Per-lane token buckets default to 20 native operations/second per principal,
200/project and 100/service, with a two-second burst. Revalidation uses four times
these rates: 80/second per principal with an eight-second, 640-operation burst
bucket. The frozen frontend's more than 130 assets can each require maintained
identity refresh plus native permission checks. The burst does not increase the
steady refill rate, two native threads per principal or finite shared admission.
Identity state is capped at 1,024 buckets per lane. Only fully replenished,
inactive buckets may be evicted; cardinality exhaustion rejects new keys rather
than resetting a depleted or active principal's rate window. Dashboard cleanup
polls retain the original deadline and fresh checks at a bounded 250 ms cadence.

Scoped JSON decoding has its own finite identity/rate budgets, including malformed
payloads that never reach native work. Large notebook payloads are limited to two
decodes/second per principal (four-request burst), small management payloads to
20/second (40 burst), and protected revalidation events to 40/second (80 burst).
Each class has its own bounded project/service buckets and 1,024-entry identity
ceiling. Large-payload exhaustion cannot consume the small-control decoding
budget. Private single-user widget decoding retains its existing reviewed byte,
parameter and activity limits within that user's isolated server.

Optional strict Hub settings: `registry_principal_limit` (1–8, default 2),
`registry_principal_queue_limit` (0–16, default 6), `registry_project_limit` (2–64,
default 16), `registry_service_limit` (2–32, default 12),
`registry_principal_rate` (1–100/second, default 20), and
`registry_revalidation_workers` (1–4, default 4). ES-04's existing lane limits and
ceilings still apply. The published Hub schema matches the runtime model.

Quota rejection returns 429; physical saturation/unresolved work returns 503.
Handlers supply `Retry-After: 1` for scoped 429 responses. A request cancellation
cannot release admission or its native principal permit before actual native
exit. Unknown cleanup retains/quarantines both. A queued operation that has never
been submitted to an executor may be safely discarded without opening a
connection; already submitted work retains admission until it really exits/skips.
Late results cannot publish request success. Fresh native grants are checked when
queued work executes, and existing post-await revision/generation checks remain.
Completed PostgreSQL server errors in a known native protocol state remain
available for bounded rollback and SQLSTATE mapping, including stale-revision
conflicts. Expired, cancelled, incomplete and transport-failed operations retain
the native cancel-and-close path and reserved cleanup budget.

Maintained login admission is capped at four pending operations with per-claimed-
login/project/service budgets. Its future is shielded so a cancelled/timed-out
caller cannot release capacity before credential work completes. OAuth uses
explicit 5-second connect and 15-second RPC limits and a 30-second caller budget;
underlying maintained retries remain finite, and permits outlive an abandoned
caller until the actual maintained future completes. Secret values are not cached.

PAM has four native callback slots and two separate session-close slots, with no
unbounded executor submission queue. The pinned maintained callback implementation
is preserved; only plain username/remote-IP/input snapshots cross the thread
boundary. The Hub ORM/user/spawner stays on the event-loop thread. Local managed
Linux PAM is qualified by native CI. A stalled OS PAM module cannot be forcibly
killed by Python: its finite slot stays occupied until it exits, and must not be
recycled as idle. Remote/custom PAM modules require their own OS timeout and
identity qualification before enablement.

Orderly shutdown retains ES-04's five-second drain grace, then signals remaining
bounded native work and stops admission. Unknown native resources and lease/
restore state retain their existing reconciliation/incident procedures.

## Qualification and acceptance

[Controlled local evidence](evidence/research/ss05-request-bounds-2027-01-02/local.json)
binds all 78 final fault cases to exact source/test/schema/lock hashes on Python
3.12.14, Tornado 6.6.1, JupyterHub 6.3.0, Node 24.11.0, CHP 5.4.0 and disposable
PostgreSQL 16.16, with no skipped cells. In that run the 300 ms native pair took
307 ms with event-loop heartbeat p95 5.7 ms; slow-sender maximum heartbeat was
8.1 ms and real PostgreSQL heartbeat p95 was 7.9 ms. These are single synthetic
observations, not production tail-latency claims. Native authority projection
retained two owned connections for two concurrent status requests.

The local gate exercises real HTTP/HTTPS sockets, the actual maintained proxy
against an independently unrestricted backend, real PostgreSQL native authority,
real threads and the maintained PAM callback contract with a controlled service
double. The maintained Hub client creates, reads and deletes a route against the
strict proxy API; undeclared payload types remain denied. It covers exact byte
boundaries, the frozen RTC Fetch media type and method/path isolation,
Unicode/chunked overflow, malformed and
non-object JSON, wrong media/compression, oversized/duplicate headers, URI bounds,
stalled and slow-drip receipts, TLS handshake stalls, buffer exhaustion/recovery,
scoped admission/rate/cardinality bounds, fair bursts, cancellation/quarantine,
credential late responses and revocation of queued native work.

The actual privileged Linux Hub fixture additionally tests authenticated requests
through both its real proxy and approved direct backend, ten-second receipt
faults, continued healthy request handling, native grant revocation and recovery.
Its controlled workspace artifact records only case names, status codes, durations
and booleans. Existing native notebook/collaboration/dashboard/ten-viewer browser
flows, protected check names and permission/validation assertions remain gates.

Reproduce the local gate with a task-owned loopback PostgreSQL service:

```bash
JARVIS_TEST_POSTGRES_PORT=<owned-port> AWS_EC2_METADATA_DISABLED=true \
  .venv/bin/pytest -q tests/test_host/test_registry_execution.py \
  tests/test_host/test_authority_limits.py tests/test_host/test_project_limits.py \
  tests/test_host/test_request_ingress.py \
  tests/test_workspaces/test_ingress_proxy.py tests/test_workspaces/test_request_limits.py \
  tests/test_workspaces/test_authentication_limits.py tests/test_workspaces/test_execution.py \
  tests/test_collaboration/test_execution.py tests/test_dashboard/test_execution.py \
  -o junit_family=legacy --junitxml=.runtime/ss05-validation/faults.xml
```

The real proxy gate requires Node 22+ and the lockfile-installed CHP on PATH (or
the checkout's installed proxy package). An unset PostgreSQL port or missing proxy
cannot qualify that boundary. Generic profiles may skip optional native cells;
the dedicated native CI jobs require them. Do not overlap commands on one native
fixture's shared synthetic tables. Local evidence binds runtime/source/test/schema/
lock hashes; native CI binds the committed candidate and qualified runtime image.

## Stop conditions and rollback

Block integration on pre-limit parsing, compressed inflation, unbounded queue or
identity state, starvation of protected lanes by ordinary work, cross-thread ORM/
connection access, early release of real native work, stale successful grants or
failed validation/native client behavior. Monitor aggregate receipt reservations,
lane snapshots, 429/503 rates, unresolved capacity and revocation/recovery timings.
Investigate sustained overload; increasing threads can worsen DB/SDK pressure.

Rollback through reviewed source/release controls to
`99504e872abd06371d8b6fad6cb7e7e9b608012f`, using matching controller and root-owned
single-user configuration/runtime files. Remove the six SS-05-specific optional
settings before using that revision's strict parser; retain ES-04 settings.
There is no native database/grant migration. Drain or investigate unknown work
before restarting; do not clear native recovery barriers or expand grants to
recover availability. This restores the previous ingress/scoped-admission gap.
