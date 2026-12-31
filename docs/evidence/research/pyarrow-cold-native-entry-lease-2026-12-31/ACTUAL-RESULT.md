# Native master passes; stock-helper root layout gate fails

The approved phase consumed one task-key registration, one clean helper start
and one native authentication. Fresh admission first stopped on pricing429
before any key/resource intent. That failed read is retained. After the provider's
per-minute window, one manual admission recheck passed under the same unused
approval, identity, quota and frozen13 assets. No create/authentication retry or
budget increase occurred within this execution.

The **explicit-key native master opened successfully**, with the intended key
offered and accepted, strict authenticated GCE host-key checking and a passing
declared non-root user probe. Noninteractive sudo reached the root probe's final
layout assertion. The earlier privilege/tool/inactive-daemon/sole-new-boot checks
were passed by that code path, but the combined stock-helper root/boot proof did
**not** pass: `Root filesystem not on the sole new helper boot`.

The phase stopped immediately, closed the owned master and cleaned up. **Zero
boot copies, attachments, inventory actions, copy writes or model runs occurred.**
No original VM/disk, batch, database, backup, IAM, release or deployment changed.
[Aggregate result and restricted-evidence hashes](ACTUAL-RESULT.json).

The probe queried `lsblk --json --output PATH,TYPE,MOUNTPOINT` but traversed only
the disk's child records. It did not request the tree representation. The
[lsblk JSON contract](https://man7.org/linux/man-pages/man8/lsblk.8.html) requires
the NAME column or `--tree` for children; Debian12's
[utility manual](https://manpages.debian.org/bookworm/util-linux/lsblk.8.en.html)
also calls for explicit tree output when needed. A local, isolated cached Debian12
container with **util-linux2.38.1** reproduced the query mismatch on the same device
set: old query19 top-level records/zero children, explicit tree18 top-level/one
child. [Native contract evidence](LOCAL-LINUX-LSBLK-CONTRACT.json). The container
was unprivileged, read-only, offline, capability-free, resource-bounded and had no
host/production mounts or downloads; it was removed afterward.

The exact original helper layout JSON was **not retained**, so its complete
layout is not reconstructed or claimed observed. That diagnostic gap is explicit.
The command/reader mismatch is reproduced, and the prepared correction requests
`--tree`/MOUNTPOINTS and captures bounded metadata on success and failure. A model
faithful to the native flat/tree contract rejects the old probe and accepts the
corrected one; unrelated/missing roots still fail. The correction is prepared in
a separate directory, not applied to the consumed frozen phase. No rerun occurred.

Cleanup passes: both exact server operations DONE/error-free, helper/new boot
absent, **191.286956seconds/ten independent observations**, original stopped/
protected identities and all boot/data attachments/networks/tags/metadata unchanged,
same idle batch and zero active executions. Server deletion took49.447seconds;
the client call took50.453851seconds. These are separate operation/control-call
durations, not billed runtime. The exact OS Login key is absent with unrelated
keys unchanged; local keys, custom known-hosts file, owned control directory and
IAP/master processes are removed. No listener or idle assertion was introduced.
Cleanup finished within the approved deadlines.

The USD7.50 ceiling and USD0.50 phase cap remain unchanged; all worst-case
reservations remain USD7.4707281650 without reclaiming never-created copy storage.
This is not a final bill. The start and key/auth attempt are consumed; another
resource phase requires fresh owner approval. Inventory/preservation, the real
forward-only production adapter/supervisor, production remediation and full
DASH-006 acceptance remain incomplete. The finding remains OPEN and existing
incident deadlines are unchanged. No production approval is requested.
