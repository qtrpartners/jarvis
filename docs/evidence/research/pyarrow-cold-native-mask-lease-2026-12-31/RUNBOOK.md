# Manual execution of the fresh native mask/restore lease

This is a reviewable operator procedure, not an automatic dispatcher. Begin only
after approval of the immutable review, exact private plan and cost ceiling.
Stop on any required failure. No action below authorizes original VM starts,
production writes, a second authentication/resource attempt or another key.

1. Set process umask077 and use the private task directory (mode0700). Verify
   every asset against `PLAN.code_sha256`, the local private key mode0600 and its
   public half. Confirm the immutable source head still has all50 checks passing.
   Check the approved creation window. Read the existing OS Login profile and
   verify the frozen primary POSIX username/UID before registering a key.
2. Run `preflight.collect()` and `inspection_controls.validate_admission` with
   the exact private plan. Require all five proposed objects absent (helper VM,
   new helper boot and three copies), unchanged stopped originals/attachments,
   idle same-ID/same-image batch, sufficient full-phase regional quota and a
   live quote at/below allowance. Confirm current standard-disk pricing is below
   the reserved rate. Retain provider read failures privately; no automatic
   retry, quota change, alternate identity or stale-quote substitution.
3. Call `authorize_key_registration` once; execute only its returned one-hour
   key-add argv. Read the profile again, match the exact public key, and save
   `key-registration-verified.json` with public-file SHA and expiry epoch.
   If blocked before acquisition, remove that exact key and verify absence.
4. Refresh admission after registration. Call `authorize_begin` once to consume
   the phase; it only writes the intent and returns planned commands. Do not
   execute all commands at once. Call `authorize_step(..., 'create-helper', ...)`
   using a fresh source snapshot and run only that clean-helper creation.
   Capture both stdout/stderr even for nonzero exit. Record numeric helper/boot
   IDs immediately in the private resource ledger from authenticated readback.
   Do not create copies yet. Validate clean helper shape/image/timer and sole boot.
5. Poll `runtime_reads.guest_snapshot()` at least15seconds apart, only within the
   first300seconds from the helper-create call. Wait for one exact observer
   envelope with visible task key, stock authorized-key hook ready, DEBUG3,
   expected source hash and fresh server clock. Absence is readiness-pending,
   never permission to authenticate. Unsupported hooks, required read errors or
   exhausted reserve stop. One response reads all namespaces together.
6. Use `native_entry.pin` to bind the authenticated GCE metadata to the exact
   helper ID and write the custom known-hosts file once. Validate that file with
   native `ssh-keygen -lf`; save `known-hosts-native-validation.json` with its
   SHA and actual returncode0. Do not infer success or use ssh-keyscan.
7. Create one owned short control directory under `/private/tmp` (mode0700).
   Use `native_entry.authorize_master` once, then `open_master` once with the
   exact returned argv. It records an additional execution intent and captures
   the background master's descriptors to files, with a45-second opening bound.
   The initial SSH/proxy launch is isolated with start_new_session=True; opening
   timeout kills only its owned launch group. Do not remove that isolation.
   The intent consumes the only authentication attempt even if the open fails.
   No gcloud compute SSH, key refresh or fallback. Inspect the captured client
   trace for the intended key and exact pinned helper.
8. Instantiate the unchanged `bounded_master.Master` for the exact socket,
   destination `compute.<helper-id>` and frozen username. All remaining commands
   use that mux; its dead/missing socket refuses new authentication/proxy use.
   Through `native_capture.native`, run `/usr/bin/id -u` as `native-user-probe`.
   It must equal the frozen non-root UID. Run the frozen `root_probe.py` through
   `sudo -n /usr/bin/python3 -c <shlex-quoted frozen source>` as
   `native-root-probe`, supplying only the expected new boot deviceName from
   the authenticated helper metadata as JSON stdin. Capture JSON privately.
   `record_root_proof` accepts only successful actual master/user/root receipts,
   exact helper/boot ledger, expected UID and the strict root-probe fields.
9. Only after those proofs and a live mux check, create each of the three
   copies separately through its one-use `authorize_step`. Before every create
   or attachment, refresh/validate the original stopped source snapshot.
   Validate each copy's sourceDiskId/new ID/size/label and record its numeric ID
   before continuing. Save `clone-<role>-metadata.json`. Never use the notebook
   data disk. Attach through the three scoped attachment argvs and validate the
   complete helper: one auto-delete20GiB boot plus exactly three intended copies,
   named `cold-<role>`, READ_WRITE/autoDelete=false. Preserve the original
   clean-boot proof from before any copy existed.
10. Before each guest action, call `authorize_guest_action` with a fresh source
    snapshot, exact helper/clone metadata and the chosen timeout (at most180s).
    It requires that entire timeout plus120s fit before helper deletion. Before
    each rehearsal it additionally reserves all remaining full180-second role/model
    windows plus120s: first control by elapsed660s, feed840s, notebook1020s.
    Run control/feed/notebook in order, stop on the first failure, and never use
    a shorter chosen timeout to evade the aggregate reserve. Only
    inventory/rehearse/fault-model and the three fixed roles are allowed. Pass
    the frozen bootstrap as safely quoted Python source through the mux under
    noninteractive sudo. JSON stdin contains exactly `payload_base64`, matching
    `payload_sha256`, `action`, `role`, `reviewed_inventory_sha256`. Payload is
    only the frozen scripts zip; never add a clone path to Python's import path.
11. Run inventory for all three roles, save restricted JSON and inspect each
    exact unit/alias/drop-in/dependency/mount/preimage record. Account for every
    previously omitted unit name against its frozen name hash. Trace Docker
    Binds/Mounts, Compose hashes and fstab mappings; unknown targets or unexplained
    persistent mappings stop copy writes. For each role create a review receipt
    only after inspection: exact guest wire binding, canonical inventory SHA,
    `all_previously_omitted_units_accounted=true`,
    `persistent_mount_mappings_reviewed=true`,
    `known_mask_set_sufficient_for_copy_rehearsal=true`,
    `original_writes_or_boots_authorized=false`. Do not prefill success.
12. Once all three reviews pass and840seconds remain including stop/readback,
    run control, feed, then notebook rehearsal once each. The frozen
    helper driver repeats the RO inventory/hash, refuses dirty ext4/recovery,
    enables only the inert copy's write mode, applies/verifies all ten masks,
    restores the inert preimages for comparison, compares inventory and leaves
    it inhibited again. Require every returned comparison/native mask assertion.
    No boot/chroot/container start/fsck/journal replay. Run the stateful36-case
    model once; it makes no real cloud calls and is not adapter qualification.
13. On completion or first failure, stop further guest actions. Close only the
    owned master, without reconnecting, and inspect its process/socket state.
    Delete the exact helper and verify its auto-delete boot absent, then delete
    copies individually only after proving their IDs match the ledger and users
    are empty. Use `cleanup_command`; missing source reads must not block known
    task cleanup. Capture server operation IDs from API receipts, verify each
    exact operation DONE/error-free through direct REST readback, and preserve
    their insert/start/end times separately from client invocation times.
    An uncertain call is reconciled by reads, never a duplicate create/auth call.
14. Remove only the task OS Login key by its exact matched fingerprint and verify
    that key absent with unrelated keys unchanged. Remove local key pair,
    custom known-hosts file, exact IAP/master process and owned empty socket
    directory. No listener, host setting change or idle assertion is planned;
    if a task assertion was introduced explicitly, remove only that one.
15. After all resources read absent, run `cleanup_observer.py` as a separate
    read-only process. It requires at least180seconds/ten observations of absence,
    unchanged original identities/attachments/metadata and idle same batch.
    It exits on read failure or its deadline; missing reads are not absence.
    Finish by the earlier of phase begin+75minutes and the absolute cleanup
    deadline. Retain any failure and any later manual proof separately.
16. Publish only normalized aggregates and restricted-evidence hashes, not raw
    production IDs/IPs/configuration, environment values, credentials or auth
    logs. Record actual result versus every gate, resource/key counts, costs as
    reservations (not bill), and remaining production/cloud-adapter boundaries.
    Do not request production approval based on this inert rehearsal alone.

The revised root probe explicitly requests `lsblk --tree` and MOUNTPOINTS and
records a bounded JSON diagnostic to stderr before layout assertions. Capture
that stderr on success and failure. Do not reuse the failed probe or suppress
the final root/boot assertion. Its stdout success schema is unchanged.

Only a read-only pre-acquisition admission429 may get one later manual recheck
within the approved window, before any key/resource intent. Preserve the failed
read and use the same identity/quota. This does not consume another resource
start. If it fails again, remain unstarted. After key registration/acquisition,
stop on the first required failure; no registration/create/auth/action retry.

Fresh binding and execution notes:

- All14 assets include manual_ops.py. Verify the private plan hash and every
  asset immediately before acquisition. The fresh unregistered key and private
  resource names differ from every consumed phase; no old key/master/receipt is reused.
- The frozen manual helper only obtains mutation argv from the bound guards. Its
  initializer stops after all three inventories. Operator review/receipts are a
  separate explicit step, followed by guest("rehearse", role, timeout=180),
  then guest("fault-model", "control", timeout=180). It never automates review.
- Approval must match USD0.50/USD8.50,21:00–23:00Z phase begin today and the new
  private plan. Prior USD8 approval fails. Until approval, no owner-approval.json,
  registration intent, execution intent, resource ledger or master exists.
- Resource/key cleanup is mandatory on interruption or uncertainty. The helper
  reports cleanup errors separately; if a read/delete stage fails, reconcile exact
  owned identities and continue only necessary scoped cleanup. Do not treat
  successful control calls as proof of absence. Preserve independent observer failures.
- Freeze actual last server insert/start/end times separately from invocation
  times. A remote-close/Broken pipe line alone is not proof of a server-side cause.
- When unused/declined/expired, remove only this task's unregistered local key;
  no GCP resources exist to stop. A later window or replacement needs a fresh review.
