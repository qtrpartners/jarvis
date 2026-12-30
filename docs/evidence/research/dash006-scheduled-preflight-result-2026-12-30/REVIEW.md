# Scheduled qualification: local preflight failure

**The job ran once, but GCP/browser qualification did not start.**
The worker began2026-12-30T00:01:05.162015Z (7:01:05pm Indianapolis December29)
and completed00:01:11.206809Z, exit1. [Worker result](scheduled-worker-result.json),
[execution](execution.json), [verification](verification.json).

Exact frozen manifest1bdf2fbf78fee7ec163126f94fe2e75f501b8e5c74888290fd9cf9c423601f2e
and all79 source bindings remain intact. Candidate46add40 CI clearance completed
with all50 checks passing. Native macOS browser preflight then raised
FileNotFoundError. Its code invokes bare `spctl` after successful `codesign`.
The frozen LaunchAgent PATH is `/opt/homebrew/bin:/usr/bin:/bin`; `spctl` is
present at `/usr/sbin/spctl` and cannot resolve under that PATH. The first four
command receipts exist; the fifth is absent because process creation failed.
No new private log or backup contents are published to establish this diagnosis.

`vm_start_attempted=false`, no one-start-macos claim, no browser report and no
snapshot/policy deployment. Independent [GCP readback](stopped-vm-readback.json)
confirms the same VM remains TERMINATED, original1800s STOP/no automatic restart,
with unchanged earlier start/stop timestamps. Local cleanup reports success and
no errors; generic full-run resource/snapshot readiness remain false because their
required live stages were never reached. No new load, restore, client or acceptance
claim is made.

The one-shot worker unloaded itself and removed its owned plist. No automatic
retry occurred. Its one worker invocation is consumed; the GCP start itself remains
unused. Usage stays8573/10800 seconds, USD2.65 cap, with no VM time added.
Next: prepare and verify an explicit-system-tool-path/noninteractive-environment
correction, then review a replacement invocation bound to that corrected plan.
Do not edit the approved frozen files or reuse the existing worker claim.
No retry, merge or full owner acceptance is authorized by this result.
