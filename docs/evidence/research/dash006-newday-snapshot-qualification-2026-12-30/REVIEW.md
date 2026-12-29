# New UTC day: snapshot readiness and full native qualification

**Approved and scheduled: one local run at7:01pm Indianapolis December29 /
00:01Z December30.** [Schedule receipt](scheduled-start-receipt.json) and
[independent readback](schedule-independent-proof.json) confirm the exact frozen
job is loaded, not running, with zero invocations. [VM readback](scheduled-still-stopped-vm.json)
remains TERMINATED/original1800s STOP. Policy deployment/snapshot readiness/client
qualification still await the new-day gates. Keep the Mac awake or wake it within
the approved window (before9pm Indianapolis). No automatic retry/merge/acceptance.
The preparation/approval states below are historical.

**Owner approved the exact guard/cap changes and one scheduled start.**
[Receipt](owner-client-plan.json), [context](owner-client-plan-context.json).
Policy deployment and GCP qualification still wait for the scheduled new-day
window and all live gates; no merge or owner acceptance is included. The
preparation/approval-required account below is historical.

**Prepared, tested and frozen. One explicit combined owner approval is required.**
No policy is installed, no schedule is loaded, no start is claimed and the VM stays
TERMINATED/original1800s STOP. All50 CI checks pass at PR160 candidate46add40.
The [prior diagnosis](../dash006-admission-scope-result-2026-12-29/REVIEW.md)
confirms daily quota exhaustion; the typed503 fix is already pushed. The original
GCP500 stack was not retained. A new full test must use real renewed native quota.

## The exact three changes to approve together

| Item | Current | Proposed bounded action |
|---|---|---|
|SQL snapshot and SQL restore-member guard|50,000,000 bytes; last measured dump51,289,857|**64,000,000 bytes** for both, enforced at the native output file and restore validator; archive cap69,000,000|
|Aggregate client-plan ceilings|9000 seconds / USD2.35;8573 seconds already used|**10800 seconds / USD2.65**; reserved8573+2100+120=**10793**|
|Additional VM starts|15 consumed, none remaining|**One2100-second start**, same retained VM, sixteen total; full Firefox then actual Chrome|

The snapshot change persists as reviewed task operations code. It replaces only
the snapshot implementation and matching restore validation (plus an unused
import); SQL restoration/reconciliation behavior is otherwise unchanged.
[Provider patch](provider-policy-change.patch), [bounded helper](provider_snapshot_stream.py),
[atomic installer](snapshot_policy.py). The exact old source SHA must match before
any installation. Partial installation rolls back only its own code/helper.

No database rows, charge history, existing backups or retention dates are deleted
or reset. Native pg_dumpall writes to an anonymous0600 file under a64MB kernel
file-size limit and25s native timeout/2s kill grace/32s outer timeout. SQL output
and raw error bodies are never captured or printed. Native archive/checksum/upload
handles newly created private bytes; **the assistant does not open, download or
parse any existing private backup**. The guard cannot be made to pass by deleting
history or moving the admission environment.

The archive keeps the existing SQL/config/metadata/optional-cookie member format.
Both writer and matching restorer now accept bounded64MB SQL; configs stay<=2MB,
metadata<=16KiB and cookie<=4KiB. Duplicate/unknown/link/traversal members reject.
Synthetic51,289,857-byte roundtrip tests pass. No actual restore occurs in this
lease and no new RPO/RTO or physical-recovery acceptance is claimed. A future
64MB restore must use the pinned updated provider entrypoint/helper in this bundle;
the older50MB restorer rejects larger dumps. That dependency is explicit.

Immutable upload uses generation0/CRC32C and a generation/size/CRC/SHA metadata
readback, with bounded calls and no SDK retry. Existing live plus soft-deleted
storage stays within the unchanged10GiB cap; combined object count including a new
object stays<=1000. Missing sizes fail closed. Only inode-matched new transients
are removed, and the last successful receipt advances only after verified upload.

## New-day gate, schedule and complete client windows

The next native UTC day starts **7pm Indianapolis December29**. The proposed local
one-shot runs **7:01pm** (`2026-12-30T00:01:00Z`). Local and PostgreSQL clocks must
pass the frozen start window00:00:05–02:00:00Z on **December30 UTC**. The actual
native scope must be `HubConfig.environment=dev`, with matching base/managed
catalogues and resource-source hash. Read-only preflight requires no active
reservations and enough daily CPU/memory/per-owner allowance for12 small envelopes
per remaining browser:43,920 CPU-seconds and87,840 GiB-seconds for both. It is a
preflight, not an exclusive reservation; native admission remains authoritative.
No quota refund/reset, schema initialization or environment switch is included.

Start only the retained VM. Before publication: stop Hub/backup timer, install the
reviewed policy and create/read back a fresh immutable snapshot. Failure stops
before browsers; a failed snapshot preflight is not automatically retried during
cleanup. Then load and verify all five exact candidate modules/PID and the live
labelled capture canary. Run **native default Firefox146.0.1 first**, then **actual
signed Chrome159.0.8154.113**, both on macOS15.1 ARM64. Each gets the full400-second
journey,20s exit and120s post-case reserve; preparation requires720s remaining and
launch requires540s. No window is clipped and no initial-only adapter runs.

Cover normal private TLS/login/publication, independent viewers/widgets, denial,
reconnect, update/rollback reopening, native403 and old-route403/503, both persistent
five-second group/source-revocation observers, allowed-peer survival and unpublish.
Capture is collected before cleanup. Stop on the first required failure; Chrome
runs only if Firefox passes and its whole window remains. A final verified snapshot
and complete teardown are required. Snapshot/viewer failure cannot again skip exact
operation-directory/marker/container/network/image removal. Stop/read back the VM
and restore original1800s STOP/no automatic restart. Provider cleanup tail240s plus
an additional120s stop/readback reservation are retained.

The local user LaunchAgent has **RunAtLoad=false, KeepAlive=false, LaunchOnlyOnce=true**.
No cloud scheduler or additional agent is created. The Mac must be awake or wake
within the approved window; after expiry it refuses the start. Exact owner/source/
CI/VM/time checks and exclusive worker/start claims prevent repeat starts. The job
unloads itself after one invocation. A2700s local watchdog allows120s cleanup grace;
the independent2100s provider hard stop still bounds VM use. Cancellation stops the
active command group before cleanup. [Prepared plist](prepared-launch-agent.plist),
[scheduler](local_schedule.py), [worker](scheduled_worker.py), [lease](resource_lease.py).
If approval arrives after the calendar trigger but within the start window, the
same single-start grant can use the direct frozen entrypoint; no second grant/start.

## Verification, cost and remaining authority

**344 tests plus2 subtests pass in10.42s; changed source/tests pass Ruff.**
[Full test output](QUALIFICATION-TESTS.txt), [verification and stopping rules](VERIFICATION.md).
Native signature/cache/version preflight passes; all50 exact-head CI checks pass.
These local/synthetic results do not claim a new live snapshot or GCP client pass.
Live readiness requires successful pre/post immutable receipts, actual new-day
quota, five-module/PID/canary proof, both complete browser reports and independent
resource/VM/policy verification. The previous Firefox full GCP pass remains4e099c1.

The retained10800-second model is **USD2.610601488**, not an invoice. Proposed
incremental capUSD2.65 includes its retained model margin; existingUSD11 GCP/USD25
combined/USD5 cleanup allocations and backup retention remain. No new VM/disk,
network/IAM/firewall, billing upgrade, paid CI or public access is included.
**No automatic retry, actual restore, merge, rollout, waiver or full owner acceptance.**
Windows stays owner-held, Safari automation Disabled; remaining matrix cells and
explicit named acceptance remain open. Joshua Myers is the accountable approver.
The prior one-start grants are consumed; the existing427 seconds cannot reserve a
full400s client journey plus cleanup. This asks for new limits, not implicit reuse.

Manifest SHA256 `3adb918575cbe04b8e94ae5a31f18e7d99159d5aa171aa6ac3ad3caa5cc4e9a9` ([manifest](candidate-manifest.json)).
Archive SHA256 `d076f2562527dbf2143f765d618995f58df9a8eb2283c8b04e538c51777fa61b` ([frozen source](prepared-qualification-source.tar.gz)).
Archive contains78 bound files plus manifest; no receipt/claim/run,
private configuration, credential, SQL body, browser profile or backup contents.
