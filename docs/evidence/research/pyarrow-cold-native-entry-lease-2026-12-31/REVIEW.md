# Native-entry inventory and inert-copy rehearsal lease

**Prepared only; one new start and a USD7 → USD7.50 ceiling increase require
owner approval.** Previous resource/authentication starts are consumed. This
lease completes the remaining cold-host inventory and rehearses the offline
inhibition/preservation transaction on disposable boot copies. It grants no
production boot/write, merge, image deployment or full DASH-006 acceptance.

## Outcome and acceptance boundary

Use the verified explicit-key native IAP entry path from the
[authentication diagnostic](https://github.com/qtrpartners/jarvis/blob/206da7a7ec2b0939776aa2684b19bf495bcd531b/docs/evidence/research/pyarrow-auth-only-window-2026-12-31/ACTUAL-RESULT.md),
including measured server key visibility and the corrected GCE host-key parser.
That diagnostic passed one non-root probe with strict pinning and an observed
PAM session. It required a manual parser handoff; its wrapper error and the
unproved historical rejection cause remain explicit. The new master/root path
has local evidence and must pass on the clean GCP helper before any copy exists.

| Gate | Required evidence | Failure disposition |
|---|---|---|
| Source/admission | Frozen PR173 head, all50 checks passing; exact stopped originals/attachments, pinned helper image, idle unchanged batch, full quota, current quote, all proposed objects absent | No key/resource acquisition |
| Native entry | One pre-registered one-hour key; exact helper key visibility/DEBUG3; authenticated GCE host keys; one native master; declared non-root UID and stock-helper root/boot checks | No copies; clean up helper/key without reconnect |
| Inventory | All three exact read-only role inventories, all seven previously omitted unit names per role accounted for, persistent mappings reviewed | No copy writes if any review is missing/uncertain |
| Inert transaction | Clean ext4/no pending recovery; ten masks verified by native systemd; exact preimage restoration/inventory comparison; final inhibition, all three roles | Stop on first failure; never boot or execute a copy |
| Failure model | All36 stateful model cases pass on helper Python | Retain failure; do not call it cloud-adapter qualification |
| Cleanup | Exact server operations DONE; helper/boot/copies and task access removed; originals unchanged/idle batch; at least180seconds and ten independent absence observations | Missing/failed reads are uncertainty, not absence |

## Exact bounded phase

One new **n1-standard-1**, pinned Debian12 x86 helper, **20GiB standard boot**,
private network only, no service account/scopes/public IP, no restart,
boot auto-delete, **1,500-second provider DELETE**. Initially it has only its
clean boot. One task-only startup script changes only its SSH logging to DEBUG3,
uses the stock authorized-keys provider to measure the task key's visibility,
and publishes bounded redacted helper diagnostics. No authentication-policy,
PAM, key-provider, password, firewall, IAM or host setting change.

Register the frozen task key **once**, with a one-hour OS Login expiry, before
helper acquisition. The registration belongs to the operator's existing profile
and is limited in use here to the helper; it is not a per-instance IAM grant.
Verify the exact key/expiry and the frozen POSIX account. No refresh, alternate
key, authentication retry, fallback, password or agent. Readiness gets at most
300 seconds from the helper-create call. Use at most one guest-attribute poll
per15seconds; the observer publishes every20seconds. Pin the advertised GCE keys
using the corrected algorithm-key/base64-value format and validate the resulting
file with native ssh-keygen before strict checking.

Open **one explicit-key native `ssh -M -N -f` master through IAP**, with a short
owned mode0700 control directory. Capture stdout/stderr in private files and wait
for the opening parent, avoiding PIPE EOF waits on the background master. All
subsequent user/root probes and payload actions use the existing native mux
client with new authentication and proxy fallback disabled. Verify the declared
non-root UID, then the frozen stock-helper root probe through noninteractive
sudo: exact sole new boot, no clone attached, container daemons positively
inactive and required stock utilities present. Only then allow copy creation.

Create exactly three independent standard boot copies **30/30/200GiB** from the
frozen original boot identities. No snapshots or retained backups. Never copy,
mount, read contents of or modify the separate notebook data disk. Validate each
new sourceDiskId/ID/size/label and attach only these copies to the clean helper,
READ_WRITE at the cloud attachment layer with autoDelete=false. The reader first
sets kernel read-only and mounts `ro,noload,nodev,nosuid,noexec`.

Collect unit aliases/drop-ins/dependencies, allowlisted Docker host-config mount
mappings, Compose hashes and disk-only fstab mappings. No runtime environment,
container config.v2 environment, notebook, database or backup content reads.
Keep restricted output private. Complete the exact all-three inventory review
before allowing any write. Unknown units/mappings or an insufficient mask set
stop this phase; no inferred classification or expanded allowlist during it.

Only reviewed, clean ext4 copies with no pending recovery may become writable,
mounted `rw,noload,nodev,nosuid,noexec`. Apply the frozen ten-unit mask transaction
with private preimages, verify native `systemctl --root` masked state, explicitly
restore each inert copy for inventory comparison and leave it inhibited again.
No clone boot, chroot, container start, copy-code execution, filesystem repair
or journal replay. The unchanged payload contains five byte-identical runtime
modules from the CI-passing source plus its previously frozen empty package stub.
Run the36-case stateful model once. It does not implement/qualify the real
production cloud adapter, independent production supervisor or physical recovery.

## Time, failure handling and cleanup

Phase may begin **19:30–23:00Z December31, 2026 (2:30–6 p.m. Indianapolis today)**.
All new resource creation is limited to15minutes from phase begin and no later
than23:15Z. The helper's provider DELETE limit is1,500seconds; every guest action
must fit its full timeout (maximum180seconds) plus a120-second stop margin.
The provider initiates deletion; it is not an exact billing timer or budget kill
switch. No automatic retry, replacement, scheduling or window extension.

Reserve30minutes for cleanup. Complete resource/access cleanup and independent
absence **within75minutes of phase begin and by00:15Z January1 (7:15 p.m.
Indianapolis today), whichever is earlier**. Two disk hours remain reserved even
though the phase is bounded to75minutes. Stop on the first required failure.
Close only the owned master; delete the exact helper/new boot and each copy
separately by name **and recorded numeric ID**, after attachment/users checks.
Copies do not auto-delete. Missing source reads block new work while positively
owned cleanup continues. Reconcile uncertain calls through exact server operation
and identity readback; never repeat a create/auth call to resolve uncertainty.

Keep server insert/start/end times separate from client/control-call durations.
Verify all exact operations DONE without errors, then run the separate read-only
observer for at least180seconds and ten observations. Remove only the task's
OS Login/local key pair, custom known-hosts file, owned socket/control directory,
master/IAP process and any task-only idle assertion. No host SSH listener or
persistent host setting is introduced. The production infrastructure/submission
freeze remains an operational control, not a universal IAM deny. Observed drift
or missing containment proof must remain explicit.

## Cost and verification

[Cost model](COST-MODEL.json): **USD0.480411120** incremental reservation inside
a **USD0.50 phase cap**. Retain all earlier worst cases atUSD6.9903170450; the
combined reservation is **USD7.4707281650**, requiring the cumulative ceiling
to rise **USD7 → USD7.50**. No unused prior reservation, free tier, credit or
discount is reclaimed. Reserve280GiB for two hours at the conservative SSD-rate
ceiling USD0.000232877/GiBh despite using standard disks, one compute hour at
USD0.10 and USD0.25 network/log/evidence. The current
[Iowa standard-disk price](https://cloud.google.com/compute/disks-image-pricing)
is below that disk ceiling. Current live N1 CPU+RAM quote isUSD0.04749975/hour.
Recheck admission and current rates before acquisition; stop if the allowance is
exceeded. Existing production baseline/retention and normal development CI are
separate. No paid larger runner, installation, new snapshot or retained copy.

[Read-only preflight](READONLY-PREFLIGHT-SUMMARY.json) verifies originals, idle
batch, quota, helper image, name absence and the fresh quote. An initial catalog
429/per-minute limit is retained; a later bounded read passed using the same
identity and unchanged quota. Optional fields=None serialization was corrected
and tested. No quota or identity workaround was applied. A future pricing/read
failure blocks before key registration/acquisition; approval does not waive it.

[Validation](VALIDATION.json) covers approval/scope/CI/price/quota/source drift,
one-use registration/start/auth/action intents, helper-before-copy ordering,
readiness freshness, strict keys, root proof, action budget, cleanup identity,
payload allowlist and read-failure diagnostics. A
[real local SSH fixture](LOCAL-MASTER-PROOF.json) exercises the production native
builder and nine reused commands over one authenticated connection; missing
master fallback is refused. Loopback replaces only transport/destination and
does not qualify GCP root/master behavior. No new GCP resource/key registration
has occurred during preparation. PR173 remains draft/unmerged at the frozen
head; its50 checks pass. [Payload bindings](PAYLOAD-BINDINGS.json) and
[plan projection](PLAN.json) bind the frozen private scope and assets.

This review uses the pinned production-project-template's
[Project Brief](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/PROJECT_BRIEF.md),
[Verification Loop](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/AGENTIC_VERIFICATION_LOOP.md)
and [Release Readiness](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/checklists/RELEASE_READINESS.md):
measurable outcome, explicit invariants, bounded evidence, accountable review
and distinct release gates. [Runbook](RUNBOOK.md) and
[verification notes](VERIFICATION.md) preserve the execution and evidence limits.

Owner approval must explicitly cover one manual phase, shortened notice, the
helper-only logging/root probes, one one-hour task key registration, inert-copy
writes/restoration and the new USD7.50 ceiling. Original writes/boots, image
publication/deployment, migration, merge, Windows waiver and full owner/security
acceptance remain excluded. The production finding stays OPEN and existing
incident deadlines remain unchanged. No production approval is requested.
