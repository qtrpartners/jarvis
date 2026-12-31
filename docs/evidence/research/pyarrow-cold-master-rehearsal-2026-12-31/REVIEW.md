# Corrected remaining inventory and inert repair rehearsal

**Prepared; one additional start requires approval. No cap increase.** The
[previous phase failed before feed SSH](../pyarrow-cold-inventory-rehearsal-2026-12-31/ACTUAL-RESULT.md)
and its resources/keys are independently verified removed. Control's read-only
inventory passes; feed/notebook and the native mask rehearsal remain incomplete.
Original production remains stopped and unchanged.

## Confirmed fix and evidence

The previous client repeated `gcloud compute ssh --ssh-key-expire-after=1h` for
each action. The Google SDK updated the existing OS Login key expiry before each
SSH launch, and the feed update failed with HTTP409/concurrent mutations.
The corrected operator authenticates **once** through gcloud/IAP with a one-hour
task key and strict authenticated host keys, leaving one private OpenSSH master.
All stock-root checks and frozen payload actions then use native mux clients.
They never call gcloud SSH again or refresh the OS Login key. Missing/dead master
fails closed: no new connection, proxy, key, password or interactive fallback.

A real loopback native OpenSSH/Paramiko fixture passed seven commands using one
authenticated connection; missing-master fallback was refused. The fixture opened
no GCP resource and changed no host SSH settings. [Proof](LOCAL-MASTER-PROOF.json)
binds the exact client.56 operator/payload/connection-scope tests and Ruff pass.
The unchanged payload retains130 focused source tests and36 model fault cases.
This does not claim successful GCP master opening, a real cloud adapter/failure
drill, an original boot, or production readiness. PR173 remains draft/unmerged;
its49/50 CI status includes an unresolved Chrome denial-deadline timeout. Manual
diagnostic approval cannot waive that source/production gate.

## One proposed bounded phase

Create three independent standard boot copies30/30/200GiB and one clean pinned
Debian12 x86 n1-standard-1 helper with20GiB new boot, private-only, no service
account/scopes, no restart and **1,500-second provider DELETE**. Verify the stock
helper without any copy attached; authenticate one private master and verify root
through it. Attach only the three exact new copies READ_WRITE/autoDelete=false.
Original VMs/disks stay stopped, protected and attached as before. The separate
notebook data disk remains outside the copy/mount/read scope.

Use the unchanged frozen reader/bootstrap first on kernel-RO,
`ro,noload,nodev,nosuid,noexec` mounts. Collect and review all three unit/alias/
drop-in/dependency inventories, host-config mount mappings, Compose hashes and
disk-only fstab mappings. Withhold command arguments/environment values; never
open runtime environment or container config.v2 environment files, notebooks,
databases or backup contents. Restricted output remains private.

Only after every exact review passes, require clean ext4 with no pending recovery
and enable writes **only on the inert copies**. Apply the ten-unit mask transaction
with preimage preservation, verify through native `systemctl --root`, explicitly
restore the inert copy for inventory comparison, and leave it inhibited. No clone
boot, execution of code from a copy, chroot, container start, filesystem repair or journal
replay. Run the unchanged36-case stock-Python model; it is not a real production
adapter qualification. Stop on the first required failure, no automatic retry or
replacement start, and no payload mutation during the phase.

The [exact plan projection](PLAN.json) binds private plan SHA256
`ab3dd25a1a8b0a557e01f12c1f8165c32472b6b7c73aa5ecd13d9f95e93b84d2`.
[Code bindings](PRIVATE-ASSET-SHA256SUMS.json) freeze six guard/client/payload/
bootstrap/runtime/observer assets. A master proof must match the helper numeric
identity, native-only client hash and disabled fallback before any guest action.
Public code contains no original numeric IDs or private configuration.

## Window, cleanup and price boundary

Create only **16:30–16:55Z December31, 2026 (11:30–11:55 a.m. Indianapolis)**;
stop new creation after900 seconds from phase begin. Every guest action must
leave120 seconds before the helper timer. Reserve30 minutes for cleanup; complete
resource/key/master cleanup and >=180 seconds independent absence by **18:00Z**.
Unused authority expires; no automatic schedule/window/deadline extension.

Always close only this authenticated master and remove its owned short private
control directory. Delete exact helper/new boot and each task copy separately;
copies do not auto-delete. Check source IDs and empty users before copy deletion,
all exact server operations terminal, original stopped identities/attachments and
unchanged idle batch with zero active executions. Failed source/preflight reads
block new work but must not prevent positively owned task cleanup. Missing reads
and delete requests are not absence. Preserve server/control-call times separately.
Remove only task OS Login/local keys, new helper alias and temporary assertion.

[Cost model](COST-MODEL.json): **USD0.480411120** new reservation, including two
hours of280GiB at the conservative disk-rate ceiling, one helper hour atUSD0.10
andUSD0.25 network/log/evidence allowance. Including both prior diagnostic worst
cases and original maintenance reservations totals **USD6.9410019650**, below the
unchanged **USD7 ceiling**. **No additional allocation** is requested; phase cap
USD0.50. No unused prior reservations/credits/discounts are reclaimed. Recheck
the live N1 quote, quota, originals and idle batch before acquisition. This is a
planning bound, not a provider billing kill switch or finalized bill. No new
snapshot, retained-copy storage or paid larger runner.

Approve only one new manual diagnostic phase, shortened notice and writes to the
new inert copies, within those existing cost limits. Original writes/boots,
database/migration, image publication/deployment, merge and full security/DASH-006
acceptance remain excluded. Actual production adapter/supervision, exact offline
preservation/activation, CI and protected release gates remain required before
any production approval request. Existing incident deadlines are unchanged.
