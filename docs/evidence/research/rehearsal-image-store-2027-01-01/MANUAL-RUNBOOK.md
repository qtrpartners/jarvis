# Corrected disposable original-host rehearsal — concrete execution review

Status: PREPARED, NOT APPROVED OR STARTED. Earlier attempts remain failed.
This packet replaces the consumed phase for a fresh namespace only. Runtime
source is 58ff76d4ac3a60c1a922cde4cb8a95e05c51c5ab (21 exact modules);
corrected source-tool hashes and every local asset are bound in plan-private.json.
The named owner is joshuamyers22. Engineering validation does not record that
owner's release or paid-phase approval.

## Fresh scope and authorization

1. Require the exact final packet hash, all local asset/runtime/tool hashes, all
   51 successful source checks at the corrected candidate head, unchanged current
   main 75d5b176a2d684e3e2eb0b746417c1e1dc9b9225, and active main protection with
   the 50 required Actions checks. No merge or protection bypass is delegated.
2. Require named approval of this exact plan: ONE new GCP phase, USD 5 maximum
   incremental reservation and USD 47 cumulative ceiling. Retain all earlier
   USD 41.7938798050 reservations; full worst case becomes USD 46.7938798050.
   No free tier, refund or unused previous maximum is reclaimed. The existing
   per-resource estimate ceiling is retained conservatively; no new registry
   storage/copy, image build, proposal or release-workflow dispatch is permitted.
3. Start only January 1 2027, 22:30 <= T < 23:00 UTC; final cleanup must finish
   before min(T+7200 seconds,01:00 UTC January 2). Provider role STOP=T+5400 and helper/watch
   DELETE=T+7200. Start/create/worker/action/cleanup reserves below remain fixed.
   Approval explicitly covers shortened maintenance notice and the new window.
   Failure or expiry stops forward work, without replacement starts or retries.
4. Preserve earlier unresolved acceptance of helper request
   45ecd9ec-2639-4931-8ee0-5e29b5316381 and diagnostic metadata request
   a8e076a1-5750-4ec3-b53b-dfafb6060a31. Empty complete requestId lookups do not
   resolve that history. Before each phase admission, read exact old and new
   resource namespaces and exact acknowledged operations. Any observed old
   residue, pending/error operation or original drift blocks new forward work.
   The owner must acknowledge the retained historical uncertainty. A new-phase
   cleanup pass will not be called complete estate-wide cleanup certainty.
5. Verify the already published production image from run 53155920976 and the
   retained protected signature/provenance evidence. Exact application digest is
   f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d;
   config a9282aaf8bf4b268e732eba573e703f4ec5fadfe0b59b14f687e3b047aae5415.
   No proposal, private desired-state merge, registry copy or production dispatch.
6. Before every HTTP Compute mutation, persist its exact scope/requestId in the
   exclusive transaction directory. Preserve the matching acknowledgement as
   compute-operation.json. Reconcile all such receipts by exact operation ID;
   unacknowledged calls use complete paginated requestId lookup, with no timestamp
   filter. Missing/unknown acceptance, pending/error/identity drift/read gaps block
   forward work and cleanup qualification. Never replay a mutation to reconcile.
7. Use only fresh prefix jarvis-forward-271c22c3 and the unregistered new local
   task key bound in this packet. Helper/watch payloads are 106165/102671 bytes;
   every embedded file and launch command matches the fresh configuration.
   Compression is an experimental mitigation, not a proved fix for provider RPC
   deadlines. Do not reuse the previous packet's metadata or task identity.

## GCP setup — one phase,120 minutes including cleanup

8. Before the first resource mutation, record one exclusive phase-intent.json containing exact plan hash, owner approval hash, actual UTC startT and no_retry. It consumes the one GCP phase. Provider stop deadline for role VMs=T+5400; helper/watch delete deadline=T+7200. Reject if cleanup would exceed01:00Z January 2. Repair segment is[T+1800,T+5400]; cleanup reserve endsT+7200. No creation afterT+1800. No worker launch afterT+1980; every source action must still have its full per-action budget. A slow prerequisite leads to containment/cleanup, not a longer lease.
9. Before each forward cloud mutation, obtain fresh (<60second) original VM/boot/data disk and batch readbacks using readonly_originals.Reader and original_guard. Compare all four source IDs/sizes/types, exact original attachments/metadata/network/tags, all three stopped/protected, same idle batch, and no project startup/shutdown script metadata. Do not repair a changed baseline. Read all 23 task-name endpoints as absent before setup (5 VMs,6 disks,3 SAs,5 roles,2 firewalls,bucket,job); retained deleted-role names are also collisions.
10. Use rehearsal_policy.requests(plan,T) for exact create bodies. Write the exclusive authorize_creation intent before each one-use dispatch; preserve a separate dispatch intent before HTTP, complete private bounded response/elapsed-time capture, actual create operation/target IDs and immutable resource-ledger entries. GCE mutations get one recorded requestId; an unknown write is read-reconciled, never replayed. No sourceDiskId in disks.insert (output-only); freshly verify it after each clone. VM initial HTTP reply budget180seconds; other manual replies45seconds; provider operation completion is separate.
11. Create three new keyless SAs(host/watch/probe), five exact custom roles, one private non-versioned/no-soft-delete bucket, and the one fixed-image task job(no data/secret/VPC handles,maxRetries0,oneCPU/512MiB,120seconds). Require actual CreateJob operation DONE/noerror, exact UID/etag/template, import readiness and zero executions before any VM. Production managed Cloud Run service-agent repository capability must already be present; no new broad managed-agent/project reader grant is delegated.
12. IAM changes use fresh etags and policy_change's exact resource/role/member set, preserving all unrelated bindings. Grant watch bucket creator/viewer, project operation reads, three new VM stop/read grants, three new boot-disk reads and one new job cancel/read grant. Grant host CopyRead on only the new helper and four new clones. Grant only the new host SA an unconditional production-repository reader(binding-condition exception); remove it explicitly at cleanup. All other temporary bindings expire atT+7200. No secret, SQL, existing-data bucket, original VM/disk or service-account key grant. Total scoped additions16. Apply each resource-specific grant only after that new resource exists and its creation ID has been recorded; this list is an allowlist, not permission to grant against a missing resource.
13. Create helper/watch from the frozen clean Debian image: helper n1-standard-1/30GiB, watch n1-standard-1/20GiB. Private IPv4-only NICs, no automatic restart, provider DELETE atT+7200. The helper has only its clean boot disk during package/fixture prefetch. Frozen bootstrap checks this before installation, pins Docker package SHA256s and PostgreSQL16 image/config digest, saves/hash-verifies <=1GiB tar, then stops/masks its old daemons. It starts no PG application container. Read authenticated guest readiness and exact bootstrap/source hashes; do not infer readiness from a running VM.
14. Register the one task key once, TTL1hour, verify exact profile/primary POSIX identity and preserve other keys. Use Connector(helper_only=True) with only the real helper name/ID, exact source image/boot/network/SA and one strictly pinned IAP master. Require current observer hash, DEBUG3/key visibility, authenticated GCE host-key blobs and actual key offer/acceptance. No ssh-keyscan, agent fallback, second key or authentication retry. Three later role authentications use the same key before expiration and the default role-only connector.
15. Create exactly the two task-tagged firewall rules. On the clean helper only, install the frozen Google API hosts block, add its unique copy tag with a fresh fingerprint using control_request, verify both actual rule IDs/effective-policy response, private API reachability and negative non-API egress. No copied data may be attached before isolation passes. No shared DNS/route/NAT/proxy/trust change.

## Exact inert preparation and inhibited boot

16. Clone each of the four original stopped-host disks once, same zone/type/size:control30/feed30/notebook200/data200GiB. Verify each new ID, original sourceDiskId/sourceDisk, size/type/labels and positive creation record; originals stay attached solely to the protected stopped originals. Only new copies attach to the helper, nonboot READ_WRITE/autoDelete=false, exact aliases copy-control/feed/notebook/notebook-data. Kernel read-only is established before every inspection. Cloud attachment write capability is not a claim of kernel read-only state.
17. On the one helper master, run the hash-bound maintenance_copy_offline.stage(action=inspect) for all three boot copies; use fresh provider helper/disk descriptions, not stale receipts. Establish exact prior inventory/preimage hashes, extra boot-surface review, retained Compose/API-bootstrap hashes and measured filesystem UUIDs. Inspect data-clone block layout/clean ext4 header/UUID only; mount no old notebook content and read no notebook files. Derive exact whole-disk or-part1 alias, not an assumed layout. Any dirty filesystem, changed inventory/config/script, unknown startup route or missing proof stops BEFORE RW transitions. No chroot, fsck, journal replay or clone code execution on the helper.
18. After ALL inspection passes, call offline.stage(action=stage) once per boot role, using frozen9-module copy payload and identities derived only from the newly measured copies and original role map. Control additionally stages the prefetched tar/hash. Preserve original environment/tag/fstab/Compose bytes/mode/owner; keep all ten original units masked and original preimages private. Copy-only machine/SSH identity reset, cloud-init disable, hostname/hosts routing and task files are explicit allowed changes. Require native systemd masked readbacks, archive completion receipt, fsync, successful unmount and kernel RO readback. No partial transaction can produce ready_copy or native activation authority.
19. Detach all four helper copies only after unmount/RO proof, then prove users[] and unchanged source/config bindings. Create control(n1-standard-2),feed(n1-standard-1),notebook(n1-standard-1) from NEW BOOT COPIES ONLY; attach the NEW data clone to notebook as jarvis-notebooks. Role VM disks autoDelete=true; no original disk/source image substitution. Task isolation tag from creation, private IPv4 only, new host SA, autoRestartfalse, STOP atT+5400.
20. Initial inhibited copy boot runs the frozen metadata wrapper, verifies all installed source hashes/complete offline receipt, configuration/all ten masks, inactive retained daemons and application unit; generates new copy host keys and publishes authenticated readiness. No native authentication/application action on these first boots. Stop all three once via owned control_request; require STOP operation DONE and TERMINATED before scope derivation.

## Closed scope, independent supervisor and application run

21. Derive scope only through rehearsal_policy.derive_scope with real owned stopped-role/readiness/staging/disk/firewall/job/watch IDs and measured data layout. Validate the exact source OriginalCopyAdapter constructor before role authentication/worker use. Keep kind=qualification and original flags false. Freeze immutable scope/derived approval under the already approved parent hash; retain constructor receipt. No missing IDs/UUIDs/hashes may be inferred. Use private short mode0700 native socket directories, exact plan key and one authentication per role.
22. The watcher cannot arm before not_before. Keep scope unpublished untilT+1800, then use source GCSState(create-only) to publish exact scope/derived approval once. Require authenticated watcher identity, same scope hash, fresh supervisor heartbeat and independently exported readiness before launching the worker. If prerequisites have not completed with sufficient reserve, no worker is launched and all owned resources are cleaned up.
23. Launch source-exact scripts.maintenance_original_copy_runner once with correct cwd/PYTHONPATH and private capture/journal. No alternative source/module import. It starts the three inhibited roles, authenticates each once, prepares ALL roles before any activation, pulls exact signed production F460/config identity into a NEW daemon root, migrates only the fresh PG fixture, and proves metadata/public egress denial from each internal application network.
24. Actual retained commands activate scheduler/API/DAG processor, WebSocket feed and Jupyter. Require complete preservation checks; exact container ID/image/config/command/entrypoint/user/env/network/ports/mount/capability readbacks; Airflow3.3.2/PyArrow26.0.1/ArrowC++26.0.1; current fixture schema; synthetic Parquet rows; healthy scheduler/API/DAG processor and loopback Jupyter status. Notebook binds only its NEW task directory on the measured data copy. Original environment is never executed; no production DB/secret/integration is reachable from application containers.
25. After those pass, the existing qualifier submits the one owned120second probe and SIGKILLs only its worker after durable submission/fault intent. No worker restart. Require actual started execution ownership, cancellation before natural timeout, terminal canceled-only evidence, independent stop/containment and persistent observer success over >=180real seconds/10fresh samples. Preserve full digest-verified supervisor trace/manifest. Report server event timing separately from HTTP/control-call latency. Missing completionTime regression is not claimed newly reproduced unless that actual response occurs.

## Forward-only containment and cleanup

26. First required failure or unknown write stops forward work. The independent watch can only stop the new three roles/cancel the exact owned probe and uses its own metadata credentials/state. Manual fallback uses only positively owned task IDs and STOP/cancel; no vulnerable restart, production batch change, quota reset, replacement or new resource phase. A failure before derived watcher authority uses the provider stop/delete schedules plus the same owned manual cleanup, never a fictitious supervisor pass.
27. Export complete independent evidence before deleting state/watch. Close all FOUR owned native masters and terminate only their recorded task IAP/SSH processes; verify exact key absence preserving other OSLogin keys; delete only this task's local key/known-hosts/socket directories. An expired key may already be absent: confirm absence without treating expiry as a successful removal RPC. Do not create or re-register a key for cleanup.
28. Reconcile every accepted/unknown operation by exact requestId/target ID. Verify all role VMs stopped and probe inactive. Delete only owned job/terminal execution, five VMs, all six new disks(including orphan/non-auto-deleted copies), two firewalls after tagged VMs are gone, new state objects with exact generations/bucket, three SAs and five custom roles(etag/definition-bound; inactive retention may remain). control_request/owned require positive ledger identity and disk users[] before an explicit disk delete. Unmount failure forbids force-detach; stop the helper first and read-reconcile safe disk disposition. Never delete original disk, original image/tag, backup or unrelated IAM/key/process.
29. Remove all16 task-owned grants, including the unconditional repository reader, preserving unrelated etag-bound bindings and any preexisting managed-agent access. Read back absence of new accounts, inactive/deleted custom roles, grants, job/execution, VMs/disks/firewalls/bucket, local access and all operations DONE/error-free. Use exact absence/retained-inactive proof. Use the corrected dispatch journal for every Compute call; no timestamp filter or empty unknown-request lookup proves nonacceptance.
30. Final independent cleanup observer: ten fresh complete samples spaced60seconds, reset the sampling interval after any429/read gap, always withinT+7200/01:00Z January 2. Include originals stopped/protected/unchanged, fourth disk unchanged, batch idle and every owned remote/local residue absent. Failure to complete this is an unresolved cleanup/qualification result, never a pass or automatic lease extension. Keep all prior maximum reservations; final billing is not inferred from runtime cleanup.

## Evidence and next authority

31. Freeze sanitized actual results, operations/resource/grant/key/trace evidence hashes and honest failures. This run may qualify copied original-host boot/preservation/mount/application activation and forward-only failure containment. It cannot establish live production integration, fresh production database schema/restore, patched-browser cells, Windows support or owner acceptance.
32. Only after passing evidence, assemble separate original-host production repair review: fresh schema/backup admission, reviewed forward-only original-host adapter and gate changes, exact private desired state, named operator/recovery owner, bounded original-host write/start window and protected production approval. No deployment request while those are unresolved. The critical finding remains OPEN until the deployed fixed-image repair is verified; deadline2027-01-02T01:19:15Z is unchanged.

## New final-observer requirements

Before the one worker launch, exclusively save runtime-launched.json with the
actual PID and exact scope SHA256, and scope-private.json with the closed-derived
scope. After the parent has reaped that exact worker, save worker-exited.json
with its PID/returncode. Run export_runtime_traces.py before deleting state/watch:
it GETs the frozen supervisor manifest/parts, verifies scope/canonical digests/
counts, and saves hash-bound exports for both worker and supervisor. Final
cleanup must reconcile their Compute writes as well as every operator call.
A missing/partial actor export blocks a complete operation-inventory claim.

The actual corrected cleanup_observer.py runs only after an exclusive
FORWARD-CLOSED.json and matching phase-intent exist. It verifies the packet's
assets and actual runtime/tool bytes, polls the complete exact task namespace,
originals/data/batch/IAM/key state and every new Compute dispatch. Require ten
fresh complete samples at least60 seconds apart; a read gap resets the full
streak. A sample finishing beyond the deadline cannot count. Unknown new writes
cannot count as success even when all named resources are absent.

New phase result and historical helper uncertainty are separate fields. The new
phase must have complete operation reconciliation and scope-specific cleanup
before a rehearsal pass; historical uncertainty remains explicit. No original
VM/disk write/boot, production database/secret access, production deployment,
critical-finding closure, browser support or DASH-006 owner acceptance is included.
The recorded critical-finding deadline2027-01-02T01:19:15Z is unchanged.

## Historical prerequisite and final-audit corrections

The preceding phase created both compact-payload VMs successfully but failed
at dpkg because Docker29.10.2 requires nftables. Its resources were cleaned;
no copied disks, SSH registration or application activation occurred. This
fresh helper installs nftables with its declared prerequisites before dpkg.
The source-controlled helper and dependency-failure tests are required inputs.

The preceding frozen audit wrapper required key/client.pub after mandatory key
cleanup removed it. That wrapper remains unqualified. The new final-only verifier
requires both key files absent and binds the public-key identity through its
reviewed in-plan value/hash. All other local/runtime/tooling assets must still
exist and match. Forward/mutation verification retains the strict present-key
requirement; the final mode grants no mutation authority.

This is ONE new phase and USD 5 additional reservation under a USD 47 cumulative
ceiling. The previous USD 41.7938798050 is retained in full; combined worst-case
reservation USD 46.7938798050. No prior phase or cloud write may be replayed.

## Historical acknowledged-account visibility correction

The preceding approved phase stopped after the acknowledged watcher account
returned 404 on its immediate GET. It created only two keyless accounts, both
subsequently reconciled by exact uniqueId and deleted; no VM, disk, grant, job,
bucket, SSH registration or application started. Its USD5 maximum remains retained.

Before consuming any new phase, require that predecessor's ten-sample cleanup
result and exact candidate CI. One-use source-bound manual_step.py now invokes
maintenance_account_readiness.wait_for_account after each acknowledged account
create. Only an absent GET is pending for up to120 seconds; all GETs retain the
fixed account name, successful readback must match name/email/project/uniqueId,
and any other error, identity drift or exhausted budget closes forward work.
The create is never repeated, no replacement account is permitted and the
30-minute creation/120-minute phase clocks are not extended. Pending/matched
read events are private durable evidence. All original admission, operation,
first-required-failure, application and cleanup constraints remain.

## Verified Docker29 image-store correction and native admission

The preceding approved phase installed nftables and pulled the exact PostgreSQL
fixture, then rejected Docker29 containerd-store Id(manifest) as though it were
the config digest. That phase remains failed; its full USD5 remains retained.
The clean helper now installs an exclusive daemon policy before dpkg can start
Docker. Both helper and new copy-only private daemons select classic overlay2
with containerd-snapshotter=false and require actual backend readback before
image use. Exact config IDs, image pins and all preservation/isolation checks
remain unchanged. No original daemon configuration/root is modified.

Native Docker29.10.2 testing of the exact public fixture passed config-ID/layer
closure, creation of the476142080-byte archive and owned-container cleanup with
no network/host mounts/production-registry pull/cloud call. These three native
result files are frozen inputs. The same pinned native qualification is a new
required candidate check alongside all50 existing checks. Main protection
remains the existing50-check set; its additional check is an owned review/merge
follow-up, not a claim of current51-check main enforcement.

The successful helper HTTP reply took116.893seconds against120seconds. For this
new packet only, VM initial reply budget is180seconds; the creation30-minute,
worker33-minute, STOP90-minute and final120-minute bounds do not move. This is
a bounded margin change, not proof that provider transport failures are fixed.
All earlier known operations and four prior task namespaces are re-read. The
current phase has no approval or start; named owner must approve this exact
new packet and USD47 ceiling. All prior USD41.7938798050 remains retained.

Admission main75d5b176a2d684e3e2eb0b746417c1e1dc9b9225 includes the documentation-only PR188 merge. Publication provenance remains from3e26d6b8e77abf7ffded6d59c04c6fe9a3177580; no publisher history is rewritten. Require fresh protected-main readback before starting.
