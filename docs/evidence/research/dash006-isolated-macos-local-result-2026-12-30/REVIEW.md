# Isolated macOS result — installed client, native adapter blocked

**The VM installation and isolation pass. The native guest Safari probe did not
run.** The owner approved one bounded local installation lifecycle against plan
SHA256 `6459de7a1fdb36801f296139e0f9955ff598770868720d51b7eadb8213631865` and
review commit `dfd4a6150af8fa769034a246c41def9e3098a9ad`. This is a local prerequisite
result, not private-GCP qualification, merge approval or full owner acceptance.
No GCP resource, Windows client or paid CI was started.

## What was established

| Phase | Result and boundary |
|---|---|
| Existing license/storage | Parallels26.1.2 Pro license ACTIVE; initial free-space floor passed. One bounded44GiB APFS image was created, with16GiB host reserve. |
| Apple download | One transfer,15,738,221,177 bytes, SHA256 `62aad6a3849eca5f368dc6768356f7d9a939f05463989d18c04d36990dec105a`;1,331.952 seconds under1,800. No retry. |
| Metadata diagnosis | Initial VZError10004 meant installation-service connection failure. The task helper lacked Apple's required virtualization entitlement. Ad-hoc signing only that helper corrected it; the same local image then passed supported-hardware,15.1/24B83,2-CPU/4GiB minimum checks. No host trust store changed. |
| Guest configuration | Exact task UUID/name/home;2 CPUs/4096MiB with automatic sizing off; one65536MiB logical plain disk with explicit sparse allocation. Preboot bundle allocation60,014,592 bytes. Folder/home/profile/app/clipboard/cloud/location/camera and automount channels disabled, shared/NAT networking and automatic startup off. Readbacks pass. |
| Installation | First boot02:36:08Z; installer log reached100% with completion and no recorded installation failure. Setup Assistant and then the normal guest desktop were observed. Postboot OS/browser CLI identity was not obtained. |
| Deadline observer | Temporary launchd observer independently read the stopped identity before boot, then running/stopping state under the original03:36:08Z work deadline. No reset or extension. |
| Private route fixture | Host-side HTTPX controls prove trusted TLS, untrusted-certificate rejection with zero application connections, and denial of an unlisted CONNECT target. These are fixture checks, not a native guest browser pass. |
| Guest adapter | **Blocked.** Parallels guest exec returned255 and reported Tools not installed; this does not establish permanent platform incompatibility. The alternative guest-only, key-only forwarding bootstrap never supplied its host key/native metadata, and its private port was independently refused. No SafariDriver session/probe was started by the qualification client. |

The owner reported desktop/Tools/adapter readiness, but those reports were not
used as technical pass evidence. Screens confirmed setup was still in progress
after early confirmations, and later confirmed the desktop. The bootstrap
handoff was not corroborated by live receipts. Keyboard delivery did not visibly
open Terminal; a guest-only command page was prepared to preserve disabled host
clipboard sharing. Its server self-check passed, but no guest adapter readiness
followed before the prepared bootstrap's20-minute remaining-window gate closed
at03:16:08Z. Work was closed at03:18:13Z. Native strict TLS, same-origin cookie
isolation and the maintained Marimo editor probe remain **unexecuted in this guest**.

The earlier [operator Safari TLS/editor result](../dash006-safari-prerequisite-result-2026-12-30/REVIEW.md)
retains its narrow passing scope. Operator Safari remote automation is now
owner-confirmed **Disabled**. Host trust, proxy, DNS and firewall settings were
not changed. Public Apple OS restore metadata was inspected; existing private
project backup contents were not read.

## Cleanup and retention

The first forced-stop call returned255 while readback still showed `stopping`;
its error body was not retained, so no more specific cause is claimed. A subsequent
authorized task-only forced stop returned0. Independent stopped readback preceded
unregistration. The temporary observer was unloaded/removed and only the task's
storage image was detached. Both fixture workers/backends/listeners stopped and
their temporary TLS keys were removed. The unused task SSH private key and raw
temporary license capture were deleted. No other VM was stopped or repaired.

Cleanup to detach took210.634 seconds; independent registration/image/observer/
listener/process checks completed283.756 seconds after the same original cleanup
start, under the300-second reservation. The two pre-existing VM IDs/states were
unchanged. Conservative guest lifecycle through detach:2,736.369 seconds, under
3,600. The one local start is consumed and lease-closed.json prevents receipt reuse.

Retained, unmounted:
`/Users/josh/jarvis-dash006-client-qualification-2026-12-28/safari-isolated-macos-storage-20261230/qualification.sparsebundle`
at38,468,386,816 allocated bytes (35.8GiB), including the verified installer and
installed task guest. Host free readback:25,572,786,176 bytes, above the16GiB actual
reserve. No guest registration points to detached storage.

## Next gate and evidence accounting

A fresh bounded local start is required to resume this retained guest; no new
installer download is needed. Establish the actual guest bootstrap/driver control
handoff before spending a browser or GCP qualification window. A future storage
preflight must account for existing allocation plus maximum remaining growth:
the final readback was383,336,448 bytes short of that worst-case headroom floor.
Resolve and recheck that gate before presenting another executable start lease;
do not delete unrelated data or silently enlarge the cap. No additional start is
approved here.

GCP usage remains9,399/10,800 seconds and the USD2.65 incremental client-plan cap
is unchanged; all earlier GCP start allowances remain consumed. The critical
PyArrow baseline/security disposition, remaining client/support cells,
load/physical-recovery applicability and named owner review remain open.

The artifact index binds controlled results and sources. Private keys, token
state, raw browser/backend logs, screenshots, other-VM metadata and license serials
are excluded. The generated bootstrap remains bound by its hash; the published
template omits its inactive per-attempt nonce/public-key values. The native guest
probe source is prepared but **not executed**.26 final guard tests and Ruff pass;
some deadline/consumption hardening followed cleanup and is not relabelled as
preboot validation. Original source bindings/failures remain retained. Runtime
candidate46add40 is unchanged, all50 CI checks still pass, draft/open with zero
formal reviews and no merge.
