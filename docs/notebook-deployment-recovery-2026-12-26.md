# Notebook deployment recovery — 2026-12-26

## Current authority — December 28, 2026

The owner [withdrew both mandatory five-day pilots](pilot-requirement-removal-2026-12-28.md).
No five-date/day-count requirement or January 4 wait remains. The observation jobs
and pilot-dependent review/handoff jobs are cancelled. Technical qualification,
normal CI/release controls, retention/cleanup and explicit owner acceptance remain.
The withdrawal is not a passing observation, acceptance or automatic rollout.

## Historical checkpoints before the withdrawal

The recorded plans, schedules, costs and pending pilot gates below describe their
pre-withdrawal checkpoint. Their mandatory calendar/duration statements are
superseded by the decision above; measured results and failures remain retained.


Scope: priority 1 from the December 26 Jarvis completion survey. Recover the
accepted notebook state, retire the failed drill's disposable restore host, and
qualify a notebook deployment transaction that survives controller loss.

## Initial recovery verified

Live IAP readback confirmed that the previously dispatched reconciliation unit
finished successfully. The notebook supervisor is active; Jupyter and Marimo
run the retained accepted GCP digest
`sha256:8979eca260c7a05b4e1135331a517c4740667f1953aa44b8b5abcb30baf3e76e`
and configuration fingerprint
`sha256:4411630a760229b8636f422b00bf7e04563f6809fa557cb5660c93143e0df36a`.
Both browsers reconnected through loopback IAP tunnels. The three owned synthetic
saved-file hashes match their retained values in both containers.

The exact identity-free temporary restore VM was checked against its retained
numeric ID, purpose label, lack of service account/external IP and its sole
disposable boot disk. That VM and boot disk were deleted and their absence was
verified. The protected live notebook VM, live workspace disk and retained
snapshots were not deleted or replaced. This cleanup does not constitute an
isolated-volume restore acceptance receipt.

## Implementation and checks

[ADR 0003](adr/0003-disconnect-safe-notebook-deployments.md) describes the versioned
host-owned transaction and its limits. GCP notebook deploy/rollback now uses a
detached systemd service, independent of the controller connection, with retained
status, exclusive locking, expected-state/file identity checks and complete prior
image/configuration/service/evidence restoration. SSH, commands and diagnostics
have deadlines. Uncertain submissions are inspected under the same operation ID.

Verification on the affected CLI, native host, architecture and supervisor suites:
**183 passed, 12 skipped**. The skips retain their existing provider/platform
prerequisites; they are not native-cloud acceptance. The first sandboxed broad
run hit two localhost-socket permission failures; both passed with the needed
access, and the complete affected suites then passed with that access. The
focused deployment suite has **42 passing tests**. Ruff passes; mypy passes for
all 79 `jobs`/`ctl` source files.
Offline source-distribution and wheel builds passed; the wheel contains both new
deployment modules. Documentation links and whitespace checks passed.

Tests include controller termination before promotion and during successful and
failed health checks, stale/tampered/symlinked payloads, concurrent submissions,
repeat submission, previous-state rollback, visible failed recovery, child
deadlines, bounded failure diagnostics and no client compensation against an
uncertain running host operation.

## Native qualification

The first native attempt failed before activation: macOS openrsync rejected an
upload permission option. No host transaction started and the active deployment
was unchanged. The upload now sets private file modes locally and uses portable
archive transfer. That failure remains retained separately.

The corrected native trial started at 19:33:03 UTC. The invoking controller was
deliberately killed after the host entered activation. The host independently
rejected the unhealthy candidate and reached `rolled_back` at 19:35:35 UTC,
152.461 seconds for the complete submitted trial. Native readback verified the
accepted image, configuration and both services, plus unchanged owned saved-file
hashes. The retained active/previous deployment-state hash exactly matches the
pre-trial state. No controller reconnect was needed to perform rollback.

The qualified runner SHA-256 is
`1d6da8bddcf01085e78466a5e3ecf258c8f41aae01a946577db86dba2f92aa6c`.
This identifies the coordinator payload independently of the unchanged signed
application image. A same-subject successful deployment then reached `committed`
in 26.596 seconds, from 19:36:22 to 19:36:48 UTC, using the same accepted
application image and configuration. Final browser checks passed authenticated
Marimo WebSocket access and Jupyter/Marimo reopen through loopback IAP tunnels;
both containers still expose the original three saved-file hashes. Tunnels and
local drill processes were closed after verification.

Priority 1's recovery and disconnect-safe notebook transaction are complete for
this qualified staging scope. The source change remains subject to normal PR
review; no production deployment or independent JPR-030 acceptance is claimed.

## Evidence and remaining gates

Private operator evidence retains the failed submission, operation IDs, exact
runner SHA-256, candidate/accepted image and configuration, UTC observations,
state hashes, file checksums, cleanup and browser results. Public documentation
contains safe summaries rather than environment payloads, credentials, notebook
contents or raw logs.

JPR-030's replacement, isolated restored-volume validation, five actual approved
working dates and required operating/research review remain distinct. This work
does not close P8 tenancy, provider production acceptance or the 30-day reviews.
