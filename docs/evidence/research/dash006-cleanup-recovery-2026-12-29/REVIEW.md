# One cleanup-only start and read-only blocker metadata

Completed outcome: the approved start is consumed. Resource cleanup is verified;
publication failure is at admission, and dump size51,289,857 exceeds the unchanged
50MB guard. Fresh snapshot remains blocked. See the [result](
../dash006-cleanup-recovery-result-2026-12-29/REVIEW.md). Preparation below is historical.

Owner update: the owner explicitly approves this exact one400s cleanup/metadata
start, including task residue removal without a new snapshot, within unchanged
9000s/USD2.35. The manifest-bound receipt is recorded. Execution still requires
the frozen CI/source/VM preflight; no publication/browser retry or merge. The
preparation below records the pre-approval state.

**Prepared, locally tested; one additional start approval required.**
The [completed diagnostic](../dash006-active-capture-result-2026-12-29/REVIEW.md)
verifies live capture but stops at owner publication409 before initial viewers.
Its snapshot fails the existing50MB dump guard and skips operation-directory
cleanup. VM/viewer/local cleanup is safe and stopped, but full remote cleanup and
fresh snapshot remain unverified. The original Chrome500 cause stays unconfirmed.

## Exact authorized action proposed

Start only the same retained VM; stop Hub/backup timer before metadata work.
Collect **read-only operational counts** of candidate state/failure stage for
synthetic demo/Alice/the retained Hub, restricted to the failed diagnostic time
window. Export no identifiers, review IDs, usernames, source/query data or private
error messages. This may show no candidate; that is not proof of a specific cause.

After verifying the original backup code hash and existing database-container
label, run a bounded native dump-size measurement. pg_dumpall writes to an
anonymous0600 temporary file; **fstat reads only its byte count**. No helper reads,
prints, downloads or parses the SQL output or any existing backup. The anonymous
file closes/removes after measurement. Measurement caps64MB output,25s native
runtime/2s kill grace/30s outer wait. A cap hit is a lower bound, not the full dump
size. The **50,000,000-byte snapshot guard remains unchanged**. No new archive,
backup upload, snapshot or retention change is attempted. Existing backups and
all databases remain intact. Fresh snapshot readiness stays an explicit open gate.

Remove only the old operation `e7581b60383445f2a980d2d0af9338e3` directory,
its exact Chrome marker and matching task-labelled Docker residue. Symlink,
foreign marker or ownership ambiguity rejects removal. Other operations/base
images are preserved. Metadata/measurement failure stays an error but cannot
again skip exact-owned residue removal. Run the existing viewer/native cleanup
and verify zero owned resources/live sessions. Finally stop/independently read
back the VM and restore original1800s STOP/no automatic restart even on failure.
This requests removal of task residue **without a fresh snapshot**; it does not
remove any database, retained backup or accepted evidence.

## Bounded resource and authority

| Bound | Request |
|---|---|
| Additional starts |**One**; twelve consumed, thirteen maximum plan total|
| Provider hard stop |**400 seconds**, same retained VM, STOP|
| Test stop / extra stop-readback reserve |280 /120 seconds|
| Worst reservation |8284 +400 +120 = **8804/9000 seconds**|
| Remaining unreserved headroom |196 seconds|
| Total incremental client-plan cap |**USD2.35 unchanged**, no cap increase|
| Browser/publication/qualification retry |**None**|
| New snapshot / changed backup guard |**None**|

The retained full9000s model remainsUSD2.31300124, not an invoice; originalUSD11
GCP/USD25 combined/USD5 cleanup allocations stay. No new VM/disk/IAM/firewall,
billing upgrade, paid CI, data deletion or global trust/DNS/proxy change occurs.
The previous [grant](../dash006-http500-active-capture-2026-12-29/owner-client-plan.json)
explicitly permits one start and is consumed. A new exact manifest-bound receipt
is required before CI/cloud/run creation. No receipt, claim or run exists now.

## Verification and limits

**18 focused tests pass in0.20s; new-helper/test Ruff passes.** Actual subprocess
measurement tests fail on any attempted read of their temporary output. Controls
cover guard boundaries, missing/wrong approval before run construction, exact
operation isolation, symlink refusal and metadata failure not skipping residue
cleanup. The [verification](VERIFICATION.md) records the remaining live gates.
The frozen inherited VM/SSH helper source is byte-identical; no browser code runs.
Preflight rechecks all50 exact-head PR160 checks, source head4e099c1, every frozen
file, failed execution/hash/partial cleanup/8284s and the stopped VM/timestamps.
The read-only metadata may identify a lifecycle phase but is not itself a500 root
cause or an application fix. Complete further diagnosis only from actual evidence.

No automatic restart, browser/publication retry, snapshot-limit increase,
qualification, merge, rollout, waiver or full owner acceptance. Windows held;
Safari automation Disabled. Do not retry unchanged qualification against a blocked
publication/snapshot fixture. Reassess only after recovery metadata is reviewed.

Manifest SHA256 **`40877b08215f8b304a73d421cd7f94baf670a7364f7d4f9102a9c666f67e51fa`** ([manifest](manifest.json)).
Archive SHA256 **`0f442edc7514b5569012c1ca8b6f824814d0f97a3f005c601529585ff291e258`** ([source](prepared-recovery-source.tar.gz)).
Archive contains7 frozen files plus manifest, no receipt/claim/run, private log,
profile/config, credentials or backup contents. [Freeze](freeze.json).
