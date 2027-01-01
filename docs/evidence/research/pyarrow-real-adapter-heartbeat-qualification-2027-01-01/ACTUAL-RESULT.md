# Actual result: TLS handshake failed before worker preparation

**Qualification FAILED. Native entry and the intended worker-loss/cancellation case were NOT REACHED.**

The approved single phase began 2027-01-01T02:35:34.377804+00:00, using source
`4d93d42290990f9f2b0ec977647ee54af76caaa2` with all 50 exact-head checks passing. The frozen forty assets
and fresh original-state, quota, pricing, registry and key checks passed before
begin. All four clean private VMs/boots and twelve scoped grants were verified.
The real fixed-image job create was DONE/error-free, ready and idle. All three
role bootstraps proved the exact source/image, ten masks and zero containers;
their initial STOPs completed. Closed scope derivation passed the exact source
constructor before one one-hour key registration. The separate watcher proved
its identity and fresh heartbeat before the one worker launch.

## Exact failure and limits of diagnosis

The first worker storage GET failed inside `WorkerPulse.__enter__`, at
`ssl.do_handshake`, with `URLError` wrapping `TimeoutError: [Errno 60]` after
18.852846 seconds. The separate read-only observer's first GET failed at the same
TLS stage after 18.177663 seconds. Neither received an HTTP response. No source
preparation journal, forward mutation, native authentication, runtime version
probe, job PATCH/submission/execution or intended SIGKILL occurred. Worker exit
was 1; the worker was never relaunched. The first failure marker is preserved.
[Timing](ENTRY-CONNECTION-TIMING.json), [safe exception frames](ENTRY-EXCEPTION-FRAMES.json).

The failure stage is established; the underlying network cause is **unresolved**.
The failed peer addresses were not captured. Later read-only GETs passed from
the operator directory (0.519440 seconds) and an otherwise matching isolated
source-directory child (0.466950 seconds). Strict certificate/hostname-validated
TLS also passed against all eight resolved addresses, without HTTP or credentials.
These later successes do not explain or resolve the earlier failure. No timeout,
retry, source transport, certificate trust or validation setting was changed.
The corrected source heartbeat was checked during arming; the worker did not
reach runtime qualification of that correction.

## Containment and cleanup

Operator readback confirmed the exact three roles still stopped and same-UID job
idle with zero executions. One abort tombstone requested containment. The existing
independent GCE watcher used its own identity/credential and verified containment
for **200.064743 real seconds / ten samples**,
with no errors. All three trace parts and 590 records were scope/hash verified.
This proves containment after an entry failure; it does not prove worker-loss
detection or actual owned execution cancellation.

The exact task OSLogin key was removed once, preserving other keys. There were
no task native/IAP processes or known-host files. The keypair and three owned
empty control directories were removed. All twelve grants, including both staged
readers, were removed; the managed identity/role and prior baseline were preserved.
All four task VMs/auto-delete boots, idle job, 29 generation-bound state
objects/bucket and three task accounts were deleted; four custom roles remain
inactive in provider retention. All **13 known provider operations are DONE and
error-free**: eleven Compute (four inserts, three initial stops, four deletes)
and two Run (create/delete). All 82 manual provisioning/initialization/cleanup
mutation replies were HTTP accepted, with no unknown reply; this is a subset
excluding separately captured arming, abort/supervisor state and SDK key actions.

Independent cleanup passed **220.087073 real seconds /
10 samples**, at 2027-01-01T03:00:01.936317+00:00. It verifies task resource,
account, grant, key, local-file and process absence, inactive custom roles,
managed identity/baseline preservation, and the unchanged stopped/protected
originals and idle original batch. Cleanup completed within the 90-minute lease.
[Structured evidence](ACTUAL-RESULT.json).

The phase is consumed. USD 1.50 phase / USD 17.50 cumulative ceilings remain the
approved bounds; every worst-case reservation totaling USD 16.9101809850 is
retained, with no reclaimed amount or final-bill claim. No replacement start is
approved. Further qualification needs a separately reviewed lease; the TLS route
failure remains an explicit unresolved risk. Finding OPEN, original deadline
2027-01-02T01:19:15Z unchanged. No merge, image publication/promotion, original
production boot/write, deployment or full DASH-006 acceptance is granted.
Windows remains held/required; patched clients and Safari's full Hub journey
remain separate gates.
