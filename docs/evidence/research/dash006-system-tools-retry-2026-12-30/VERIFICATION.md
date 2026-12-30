# Snapshot readiness and new-day exact-candidate qualification

Objective: create compatible bounded native snapshots and qualify native default
Firefox then actual Chrome against the retained private GCP dashboard, preserving
all database rows, admission charges, existing backup objects and retention.
Implementation: Codex. Accountable resource/data/operations owner: Joshua Myers.
This preparation grants no start, policy change, merge or owner acceptance.

## Exact subject and invariants

Runtime candidate46add404b976d3401d9ae0ba832802b66f2c1bb1 has50 passing checks.
All five controller overlays are bound to that Git subject and verified against
actual loaded source hashes/PID before and after each browser. The base app image,
source d50690b and lock remain. The earlier full Firefox pass at4e099c1 is history;
it does not substitute for the new Firefox run. BrowserProbe is unchanged from
the tested full-journey6018b33 harness; no diagnostic-only adapter is executed.
Normal TLS, exact leaf, untrusted-chain rejection, sandbox/CSP, default Firefox
network preferences and all original denial/reopening/revocation gates remain.
Live capture requires the exact observer and a labelled one-shot synthetic500,
with capture collected before client/operation cleanup. The original GCP500 stack
was not retained and cannot be reconstructed from backups.

## Snapshot correction

The measured51,289,857-byte dump exceeds the old50,000,000-byte guard. The proposed
policy explicitly raises SQL creation and SQL restore-member bounds to64,000,000.
Creation streams native pg_dumpall output into an anonymous0600 file, bounded by
the child RLIMIT_FSIZE and native25s timeout/2s kill grace, with32s parent timeout.
No SQL output/error body is captured or printed. Only native archive creation,
checksumming and upload handle the newly generated private bytes; the assistant
never opens/reads/downloads/parses an existing private backup.

The tar.gz member contract stays cluster.sql, world.json, hub-config.json,
snapshot-metadata.json and optional hub-cookie-secret. The updated restorer rejects
unknown/duplicate/link/traversal members, missing required members, SQL>64MB,
config>2MB, metadata>16KiB and cookie>4KiB. No actual restore runs in this lease.
A synthetic51,289,857-byte roundtrip passes the new writer/restore validator and
fails the old50MB member condition. The SQL restoration/reconciliation body is
otherwise unchanged; previous physical recovery evidence remains its own subject.
Use the pinned updated provider entrypoint/helper from this bundle for a future
64MB restore; the older50MB restorer rejects larger dumps. No new RPO/RTO claim.

Archive output is capped at69,000,000 bytes. Immutable upload requires generation0,
CRC32C, no SDK retry, and a generation/size/CRC/SHA metadata readback. Existing live
plus soft-deleted bytes stay within10GiB; object count including the new object
stays<=1000. Missing object sizes fail closed. Last-backup metadata advances only
after verified upload; only inode-matched newly created transient files are removed.
Atomic source installation requires the exact old provider code hash; partial
installation rolls back only its own code/helper. All data, charge history and
existing backup objects remain untouched. This persistent policy change requires
an explicit new owner grant. The original50MB policy is still deployed now.

## Execution order and stop rules

The local and native database clocks must be December30 UTC, in the approved start
window00:00:05–02:00:00Z. Native scope is actual HubConfig.environment=dev; registered
base/managed catalogues and native resource source hash must match. Read-only
queries require zero active reservations and enough CPU/memory/per-owner budget
for12 small envelopes per remaining browser. Two clients need43,920 CPU-seconds
and87,840 GiB-seconds. This is a preflight, not an exclusive reservation. No quota
reset, refund, history deletion, environment switch or policy initialization runs.

After the gate: stop Hub/backup timer, atomically install the reviewed snapshot
policy, create/read back a fresh immutable snapshot, then launch the exact five
candidate modules and verify live capture. Snapshot preflight failure stops before
any browser/publication; no cleanup snapshot retry follows a failed preflight.
Each client is admitted only with720 seconds available for preparation/full400s
journey/20s exit/120s post-case reserve. Launch requires at least540 seconds; the
400s budget is never clipped. Firefox runs first. A required failure stops before
Chrome. After both or a client failure, cleanup takes a final snapshot when its
preflight had passed. Snapshot/viewer failures cannot skip exact task-directory/
marker/container/network/image removal or the owned VM stop. Resource cleanup and
snapshot readiness are reported separately; full pass requires both.

## Proposed resource ceiling and local schedule

One new start, fifteen prior allowances consumed, sixteen total. Same retained VM,
2100s provider STOP/no restart, test stop1860s,240s provider cleanup tail plus120s
additional stop/readback reservation.8573+2100+120=10793s, within the proposed10800s
aggregate ceiling. Incremental cap increases2.35→USD2.65; the retained10800s model
isUSD2.610601488, not an invoice. Original11/25/5 dollar allocations stay. No new
VM/disk/network/IAM/firewall, billing upgrade, paid CI, merge or rollout.

The prepared user LaunchAgent runs once at00:01Z,7:01pm Indianapolis December29.
RunAtLoad=false, KeepAlive=false, LaunchOnlyOnce=true. It uses this Mac's native
binaries and existing authentication; no cloud scheduler or extra agent is created.
The Mac must be awake or wake before the approved start window expires. On wake
after expiry the worker refuses the start. Exact receipt/source/time/CI/VM checks
and exclusive worker/VM claims prevent repeat starts. The worker unloads its own
job after one invocation. A2700s local watchdog interrupts the coordinator, giving
120s cleanup grace; the independent2100s provider stop still bounds VM usage.
Cancellation stops the current command process group before cleanup. No automatic
retry is authorized. Local power/trust/DNS/proxy/Safari settings remain unchanged.

## Verification and remaining live evidence

344 tests plus2 subtests pass in10.42s; all changed Python source/tests pass Ruff.
The full retained common harness and new controls cover actual loopback HTTP
capture/privacy, persistent observer timing, five-module installation, browser
trust/profile/home/cache, fixed full windows, source binding, new UTC clock/scope,
quota denial, snapshot size/restore constraints, storage metadata, upload failure,
atomic rollback, UUID collision, failed-snapshot cleanup, scheduler authority and
one-shot/cancellation/watchdog behavior. Native signature/cache/version preflight
passes on macOS15.1 ARM64: Firefox146.0.1 and signed Chrome159.0.8154.113.
These are local/synthetic controls, not a new GCP qualification or actual restore.

Live pass still requires both verified immutable snapshots, real new-day budget,
actual module/PID/canary proof, both full native client reports and independent
resource/VM/policy readback. Windows remains held; Safari automation Disabled.
Full remaining client matrix, normal merge review and explicit named owner
acceptance remain separate. No approved receipt, claim, run or installed schedule
exists at freeze.


## Full-qualification completion correction — December 29

The original executor returned success on diagnostic_completed plus cleanup_verified.
That flag is never set by the full browser journey. The separate corrected plan
requires qualified_phase, cleanup_verified, snapshot_readiness_verified and
resource_cleanup_verified to be exactly true, with no recorded executor error.
The original full-source main regression has12 failures/2 passes; the correction
has14 passing cases, including missing/false/non-boolean gates, diagnostic-only
success, a complete journey and a startup failure with mandatory cleanup.
All358 tests plus2 subtests pass; Ruff passes for the changed executor and test.
The five runtime overlays, resource lease, browser/observer gates and snapshot
implementation are byte-identical to the approved plan. Only the unused existing
start is proposed for rebinding; no added start/cap/window/retry is proposed.
The old job is paused before any invocation. A fresh exact-manifest owner receipt
and replacement schedule are required before this corrected plan can run.


## Authorized direct system-tool retry — December30 UTC

The prior scheduled invocation failed before any VM start: bare spctl was not
resolvable in its PATH. The separate correction uses absolute codesign/spctl
paths, includes/usr/sbin and/sbin, and preserves native_control.py mode0700.
Full real native preflight passes under the minimal unattended environment,
including strict Chrome signature/Gatekeeper, native Firefox and adapter checks.
Read-only GitHub50-check/GCP-stopped readbacks pass under that same environment.
The owner explicitly authorized running again correctly. This binds one new direct
worker invocation to the SAME unused GCP start; no extra VM starts or cap increases.
The direct worker keeps exact receipt/time/hash, exclusive claim,2700s watchdog,
120s grace and provider2100s STOP; it does not touch or create a LaunchAgent.
361 tests plus2 subtests pass; changed Python/tests pass Ruff. No live qualification
is claimed by these preparation checks. Original frozen plans/claims are preserved.
