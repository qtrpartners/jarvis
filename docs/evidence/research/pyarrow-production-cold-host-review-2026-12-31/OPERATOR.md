# Proposed manual clone-only inspection sequence

Execution is pending owner approval. This is a diagnostic resource/data-copy
lease, not deployment authority. Never use the normal promotion deploy helper.
Private working directory: `/Users/josh/jarvis-production-cold-repair-review-20261231`.
Full private plan and commands bind the real numeric IDs and network; public
evidence deliberately excludes those original infrastructure identifiers.

1. Record actual owner approval in `owner-approval.json` from the false template,
   including manual operator delegation and shortened notice, only after explicit
   approval. Match the frozen review URL, exact canonical plan hash, code hashes,
   USD 1/totalUSD6, and 15:00–16:00Z creation window. Keep raw diagnostics mode 0600.
   Begin only with an attended operator and recovery owner available; retain a
   bounded temporary idle-sleep assertion for this task if needed.
2. Refresh server-field-masked original VM/boot-disk identity/state/size/attachment,
   image ID, metadata startup-key inventory, existing IAP/quota and idle batch
   UID/digest/zero-execution checks. Check the four new disk/VM names absent.
   Source disks must still be attached only to their original stopped VMs. No
   metadata failure is an empty list. Recheck within 60 seconds of each creation/
   attachment. Use `authorize_begin` once; it consumes the phase before any cloud
   command. The guard library performs no cloud mutation itself.
3. Before each of three clone commands from the sealed
   `creation-commands-private.json`, call `authorize_step` once and record intent.
   Run the exact argv once, capture stdout/stderr and duration privately. Keep a
   15-minute phase creation deadline. On uncertain response do not repeat create;
   inspect exact target creation operations and object metadata. Bind each new
   numeric ID, exact sourceDiskId, source URI, type/size and owner task label to
   the original baseline and positive creation proof. Save each verified clone
   metadata receipt before proceeding. Unknown ownership blocks deletion/work.
4. Create the helper **with only its clean 20 GiB boot disk**, pinned stock image,
   private interface, no SA/scopes, no restart, and 60-minute provider DELETE.
   Do not attach a production clone during initial boot. Verify actual new VM/
   boot numeric IDs, source image ID, private interface, absence of SA/scopes,
   requested lifetime/deletion policy and sole boot attachment. Capture exact
   operation IDs and planned termination timestamp when returned.
5. Retrieve the helper's SSH host keys using authenticated GCE guest-attributes
   (`hostkeys/`) for this verified VM ID. Populate a task-local known-hosts file;
   validate its public-key format with established SSH tooling. Use gcloud OS Login
   through existing IAP, strict host-key checking, the task-local known-hosts file,
   and a task-local key with one-hour expiry. No private key or ADC is copied to
   the guest. Failure stops the phase; no new IAM or firewall grant is authorized.
6. Before any clone attachment, verify the running helper root filesystem is its
   verified stock boot disk. Record `helper-clean-boot-verified.json` with VM ID,
   pinned image ID, new boot ID, true root verification and zero clones at boot.
   Do not execute anything from an original/copy filesystem. This proof is required
   by the attach guards; it grants no authority to boot an original host.
7. After fresh source and clone identity checks, authorize/run the three explicit
   `attach-*` commands once, targeting only this already-running helper and only
   the new clones with `--mode=ro`. Verify server attachments and mode after each
   call. RO disks must have autoDelete=false. After all three, run `validate_helper`
   against current VM/disk metadata. No helper restart/reboot is included.
8. Feed the frozen `guest_inspector.py` over the authenticated SSH session to
   stock guest `sudo -n python3 -`, once per role, with the exact `cold-ROLE` by-id
   device. The collector verifies no container daemon is running, sets clone kernel
   RO state, permits one unmounted ext4 filesystem, mounts read-only without replay,
   reads only the allowlist and unmounts in `finally`. Do not install packages,
   chroot, start Docker, run old binaries, repair a filesystem or open runtime.env,
   credentials, notebooks, DB files or backups. Abort on unknown layouts/links/
   excessive inventory. Output is at most 1 MiB per role; retain the sanitized JSON
   privately. Do not turn unreviewed units/custom data roots into an assumed pass.
9. Always clean up within the reserve after success or failure. If helper exists,
   recheck its exact numeric ID and that every attachment is a verified new disk,
   then use the guarded helper delete without overriding arbitrary disk rules.
   Read terminal operation status. Its new boot disk auto-deletes; the three RO
   clones do not. Recheck each remaining clone numeric ID/source ID and no users,
   then authorize its individual disk delete. Never delete an original or unknown
   object, detach its disk, remove its protection or start a production VM.
10. Independently repeat exact-new-name/ID absence observations for at least
    180seconds. Check known create/delete operations terminal via their IDs,
    including pending creations not yet in inventory. A successful command is
    not cleanup proof. Record source originals still stopped, zero active batch
    executions, actual private-file/secret-export boundary and task-key/assertion
    cleanup. Report API/ownership/overrun uncertainty immediately, preserve the
    original freeze and do not consume another start automatically.
11. Use the returned actual boot/restart/storage evidence to produce an exact
    offline forward-repair diff, preservation plan and tests. Do not reuse these
    inspection copies as writable repair targets or retain them past cleanup
    without separate authority. Original host/disk changes, protected image copy,
    fail-closed runtime code integration and production deployment remain new gates.

No command from this runbook has been executed against a new resource. 53 tests
cover parser redaction/confinement and guard scope; they do not claim live Linux
mount, SSH or production boot success. The normal release/private-manifest and
separate named production approval gates remain intact for any later repair.
