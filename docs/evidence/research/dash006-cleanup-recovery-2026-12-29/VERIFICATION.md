# Cleanup and read-only metadata recovery

Goal: remove only the failed active-capture operation's residue and collect bounded
operational metadata for its new409 blocker, without rerunning publication/Chrome,
opening backups, changing retention or raising the50MB snapshot guard.
The prior snapshot failure stopped cleanup before operation-directory removal.
Viewer/native sessions and local stores are already cleared; full cleanup stays
unverified until this recovery actually runs and independent checks pass.

The new remote helper separates metadata/dump-measurement errors from exact-owned
cleanup. Read-only PostgreSQL candidate state/failure-stage counts are restricted
to synthetic demo/Alice, the retained Hub and the failed run's time interval.
It exports no IDs/usernames/review IDs/SQL data. After matching the existing backup
code hash and database-container task label, a bounded native pg_dumpall writes
only to an anonymous0600 temporary file; fstat measures byte count. The helper
never reads that output. The existing50MB snapshot guard stays unchanged. The
measurement is capped at64MB, with25s native timeout/2s kill grace/30s outer wait.
It creates no archive, uploads nothing and closes/removes the anonymous file.
A nonzero measurement with insufficient output is explicitly incomplete.

Exact old-operation Docker labels, directory and Chrome marker are the only removal
targets. Symlink/foreign marker/ownership ambiguity blocks removal. Other operations,
all databases, existing backup objects and retention dates are preserved. Metadata
or measurement failure remains an error but cannot again skip task-residue removal.
No new snapshot is created; snapshot freshness remains an explicit unresolved gate.

Eighteen focused tests pass in0.20s and new-helper/test Ruff passes. Actual subprocess
byte measurements use a proxy that fails on any read attempt. Controls cover guard
boundaries, missing/wrong approval, command construction, partial-failure cleanup,
exact operation isolation and symlink refusal. The inherited coordinator/relay
bytes are frozen unchanged; only run/SSH/VM identity helpers are used.

Missing exact receipt blocks before run creation/CI/cloud. Preflight binds the
failed operation/hash,8284s usage/12 consumed starts, recorded partial-cleanup error,
stopped VM/timestamps and50 exact-head PR checks. One proposed400s provider STOP
plus120s independent stop/readback reserves8804/9000s at unchangedUSD2.35. The Hub
and backup timer stop before metadata work. Finally the VM stops and its original
1800s STOP/no automatic restart is restored even if recovery fails. No automatic
restart, publication/browser retry, qualifier pass, snapshot-limit increase,
new VM/disk/IAM/firewall, merge or owner acceptance is authorized. No receipt/claim/
run exists. Owner: Joshua Myers; implementation/local verification: Codex.
