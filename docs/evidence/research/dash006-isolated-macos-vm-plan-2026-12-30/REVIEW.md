# Isolated macOS Safari preparation — owner resource decision pending

The owner selected this alternative **for preparation**, without approving an
image download, local VM start or GCP start. The proposed subject is plan.json,
with its SHA256 in artifact-index.json. No owner-vm-lease.json exists. The guard
refuses work without an exact-plan owner receipt. Thirteen guard/watchdog tests
pass; actual guest provisioning and Safari routing have not been tested.

## Proposed bounded local lease

| Resource | Bound |
|---|---|
| Hypervisor | Existing Parallels Desktop26.1.2; stop if existing license is insufficient; no paid license/upgrade |
| Guest | One task-owned macOS installation lifecycle, 2 CPUs, 4096MiB RAM; installation reboots allowed within the same deadline |
| Storage | New task-only APFS scratch volume, maximum44GiB including installer and guest; retain16GiB host free reserve; recheck before allocation |
| Restore download | One official Apple macOS15.1/24B83 IPSW,15,738,221,177 bytes, at most1800 seconds; exact SHA256 pinned in plan.json |
| Guest work | At most3600 seconds from first boot, then300 seconds for stopping/readback/cleanup; no automatic retry or second installation lifecycle |
| Guest disk | Logical65536MiB plain disk only if sparse physical allocation fits the scratch cap; fail before boot if full allocation is required |
| Cloud/Windows | Zero GCP starts, no Windows action, no paid CI |
| Operator settings | Host trust, proxy, DNS and Safari automation unchanged |

Read-only preparation found about65.40GB host free space, above the60GiB floor,
and a1GiB sparse-file probe allocated zero blocks and was removed. No APFS image
or VM was created. The Parallels guest disk's actual physical behavior remains a
live gate. Stop on insufficient capacity; never enlarge the reviewed cap.

## Execution and isolation gates after approval

1. Recheck free space, existing-license sufficiency and UUID/name/path absence.
   Never repair, start or delete another registered VM. Create only the reviewed
   bounded scratch image and mount beneath the exact task storage root.
2. Download once into that volume, with byte/time bounds. Match SHA256, then use
   the included Apple Virtualization metadata helper on that local file. Require
   matching15.1/24B83, supported host and fitting minimum CPU/memory. The earlier
   catalog API failed with VZErrorDomain10001; it downloaded nothing. Local
   metadata parsing is not a claim of full installer-signature validation; the
   Apple installation verification remains required.
3. Create only UUID1e8aab58-3e9c-4f6f-b951-8970aa5c42ba and the reviewed name/path.
   Use prlctl create with macOS, --no-hdd, the pinned --restore-image, --dst and
   --uuid; add a plain65536MiB disk and set2 CPUs/4096MiB. Unsupported CLI or
   allocation behavior stops preparation rather than changing the scope.
4. Disable host home/folder, clipboard, application, cloud and profile sharing;
   verify guest configuration before first boot. Shared/NAT networking only,
   no bridged ingress or public port forwarding. Never copy owner credentials,
   host profiles or gcloud configuration. Only a sanitized task payload may be
   transferred. If these controls cannot be verified, do not boot.
5. Record first-boot time and a fixed3600-second deadline. Install a task-owned
   launchd observer polling at most60 seconds before boot, with a verified full
   system PATH. The included watchdog verifies exact UUID/name/storage identity,
   requests a graceful stop and then forced stop of only this guest if required;
   it records independent stopped readback. It never starts or deletes a VM.
   No claim of instantaneous deadline enforcement through host sleep or a hung
   hypervisor is made; operator stop/readback is required if it cannot verify stop.
6. Complete guest Setup Assistant with a new task-local account, without Apple ID.
   Owner interaction may be needed. Prove guest-only local CA trust and routing,
   strict negative/positive TLS controls, corrected editor check and isolated
   viewer cookies. Host IAP authority stays on the operator; this lease starts no
   cloud resource. Browser/guest security updates or GCP execution need a later
   pinned plan.15.1 is a compatibility bootstrap, not maintained production support.
7. Stop early on a required failure or at deadline; stop/read back the guest,
   remove only the task observer and transient local controls. Retain the stopped
   task guest for next review, unregister it before detaching its bounded storage,
   and report exact retained paths/bytes. Do not delete unrelated VMs or backups.

The owner receipt, mounted volume, VM registration, runtime deadline and observer
do not exist yet. Approval would cover this one local lifecycle only. A later
GCP attempt requires proved prerequisites and a separate fresh bounded cloud lease.
