# JPR-030 staging acceptance

## Current checkpoint — 2026-12-26

[PR #144](https://github.com/qtrpartners/jarvis/pull/144) is merged. Two-editor
workspace-preserving host replacement, isolated identity-free snapshot restore,
current-host restart and forced-unhealthy rollback passed. Both browser reconnects,
saved-source hashes and both fixtures were verified. Temporary restore resources
were removed, deletion protection restored and the full Terraform plan is clean.
The complete preparation memory window passed; preparation counts as **0/5** days.

The approved five-day pilot runs from this Mac at **10:00 AM Eastern (15:00 UTC)**
on December 28–31 and January 4. Keep it awake and connected with IAP access and
its Eastern timezone. Joshua Myers serves as both operating and research reviewer;
both decisions remain pending. JPR-030 stays open until five real dated observations
and explicit acceptance of their exact evidence. See the
[recovery and scheduled-pilot handoff](notebook-pilot-acceptance-2026-12-26.md)
for measured results, retained failures, the private review entrypoint and cleanup.

## Earlier checkpoints

The live pilot was opened for preparation. On 2026-12-24, read-only IAP inspection found
`qtr-jarvis-stage/us-central1-a/research-stage-notebook` running a healthy Jupyter
service on digest `sha256:1d3d986b100f420c9f65408b677c4541a9a27b38db0b76370e5758d9f61f9252`.
Its older supervisor does not advertise the Marimo capability. This is a baseline
observation, not a two-editor pilot day. No host replacement or rollout was made
by that inspection.

## Native stage checkpoint — 2026-12-25

[Publication 51816525288](https://github.com/qtrpartners/jarvis/actions/runs/51816525288)
passed smoke, both browser editors, scanning, provenance and signing for source
`465d26679ad1203bcce5b4e910a3f2bd9058e515`, GCP digest
`sha256:8979eca260c7a05b4e1135331a517c4740667f1953aa44b8b5abcb30baf3e76e`.
The notebook host was replaced with the verified baked image
`jarvis-host-0d042d3540f5-202612250115`; its supervisor and selector hashes match
the passing deployment source. The original data filesystem UUID and owned
checkpoint checksum survived. Deletion protection is restored; stopped boot/data
snapshots and the prior deployment payload are retained privately for recovery.

Both editors now run that digest with configuration fingerprint
`sha256:4411630a760229b8636f422b00bf7e04563f6809fa557cb5660c93143e0df36a`.
Live loopback IAP/SSH browser checks passed authenticated WebSocket access,
anonymous HTTP/WebSocket denial and edit/save/reopen in both interfaces. Both
containers read identical hashes for the owned saved files. Marimo shell/log
access, strict native validation and clean deterministic execution also passed.
The maintained native and Jupyter fixtures match the declared metrics.

Five same-host Jupyter runs had baseline/candidate medians of 1.626/1.623 seconds
(a 0.2% reduction). Comparable registry-manifest compressed sizes grew 6.4%, within
the 15% budget. Runtime inspection confirmed Marimo's 2 CPU/4 GiB limits,
read-only root, dropped capabilities and 256-PID bound.

The idle-memory stream stopped after twelve observations spanning approximately
eleven minutes; its observed peak was 261 MiB. Its thirty-minute gate remains
incomplete. The recovery-image transfer also broke its SSH connection; its
partial archive was rejected. Failure metadata is retained and no missing
observations are filled in. A later native readback confirmed both editors healthy.

The initial host upgrade verifies preparation and persistence of its checkpoint.
The required two-editor restart, replacement, isolated restore and forced-unhealthy
image/configuration rollback receipts remain open, alongside the full memory
record and five approved working dates. No pilot day or independent operating
acceptance is claimed from these initial measurements.

## Remaining live procedure

### Notebook transaction recovery — 2026-12-26

The earlier forced-unhealthy drill exposed controller-dependent rollback. Its
dispatched reconciliation has now been read back successfully: both editors run
the accepted image/configuration, both browser reconnects pass and all three owned
saved-file hashes match. The disposable identity-free restore VM and its boot
disk were removed after identity/attachment checks; live workspace disks and
retained snapshots remain intact.

The new detached host-owned notebook transaction passed a native unhealthy-candidate
drill with deliberate controller termination during activation. It restored the
exact accepted deployment and service set without the client, with a 152.461-second
submitted-trial duration. See the [recovery record](notebook-deployment-recovery-2026-12-26.md)
and [ADR 0003](adr/0003-disconnect-safe-notebook-deployments.md) for candidate
identity, retained failure evidence and the whole-host/multi-host limitations.

This closes the reported failed deployment-recovery defect in the qualified
staging scope. Two-editor replacement, isolated restored-volume validation and
the five actual working-day observations remain open. No pilot day or independent
operating/research acceptance is claimed from recovery alone.

The operator and research owner must review the candidate's passing CI, immutable
release evidence, baked host manifest, configuration diff, rollback subject,
private secret reference and stage-only Terraform plan before rollout. The host
manifest now records supervisor capabilities and the hashes of `jarvis-compose`
and `compose_selection.py`; host validation verifies the installed bytes.
Do not patch an old host in place to bypass the capability gate.

Declare the host profile and baseline before measuring: current staging is an
`n2-standard-4`. Obtain five clean Jupyter fixture timings on the same host under
the baseline image, then five under the candidate with Marimo idle. Record exact
compressed image sizes using the same provider/architecture and registry manifest
measurement. Do not substitute Docker's uncompressed local size. Agree the
proposed 120-second readiness, 1-GiB idle RSS, 2-CPU/4-GiB limits, 10-percent median
Jupyter regression and 15-percent compressed-image growth budgets before rollout.

Use only a uniquely named synthetic qualification project on the existing verified
workspace. Never read or copy other notebook contents into acceptance evidence.
Record the committed fixture's checksum and the canonical JSON checksum of its
expected metrics. Execute both maintained formats in clean interpreters and compare
all metrics; retain checksums rather than notebook contents or cell output. Browser
acceptance must use owned synthetic files through loopback IAP/SSH tunnels. The
browser runner never records traces, screenshots, login bodies, tokens or signed
URLs. Generic CI save/reopen results do not establish a live tunnel receipt.

For each approved working date, retain the release subject (source SHA, lock hash,
image digest, configuration fingerprint, host image and fixture hash), host ID,
readiness time, measured resource limits, 31 or more RSS samples spanning at least
30 minutes with at most 61 seconds between samples, both timing sets and image
sizes, fixture result checksums, safety checks and the reviewing operator alias.
Five samples on one date cannot stand in for five working days. An observation
from before enablement or for another release cannot count. Agree the calendar,
including holidays, at pilot start; list any excluded working dates and record
UTC observation dates explicitly. Undeclared gaps cannot count as a continuous pilot.

The four drills are separate live gates:

Declare `rollback_image_digest` and `rollback_configuration_sha256` from the
previously accepted release receipt before the failure drill. They are required
independently of the Jupyter performance baseline; no value is inferred when a
receipt is missing. The checker requires observed rollback to match this declared
image/configuration pair and the prior service set.

1. Restart the supervised role and reconnect both editors. Compare both synthetic
   notebook file checksums with their saved versions.
2. Quiesce the notebook role and replace its host using a reviewed Terraform plan,
   preserving the durable PD. Require a different numeric GCE instance ID, the
   approved baked host image and verified attachment before restarting. Reconnect
   both browsers and verify file checksums and fixture results.
3. Restore the retained workspace snapshot to a distinct isolated stage host/disk.
   Never restore over the live workspace. Bind the snapshot resource ID and prove
   both files and fixtures match before retiring the isolated restoration target.
4. Submit an owned, forced-unhealthy candidate through the transactional release
   path. Prove it restores the accepted previous image, configuration fingerprint
   and service set together. Reconnect both editors where enabled in that prior
   subject and verify saved source. Keep the prior secret version/image available.

Missing storage, public exposure, lost source, failed rollback, or an exceeded
budget stops expansion. Preserve failure receipts and return to the accepted
subject; do not erase failed observations to make a report green. A source/runtime
change requires a new reviewed subject and a new observation window.

Use [the evidence schema](../schemas/notebook-pilot.v1.json) and validate the
retained operator report with the frozen runtime:

```sh
uv run --frozen python -m scripts.notebook_pilot /private/operator-evidence/pilot.json
```

The checker fails on missing/duplicate/future days, incomplete sampling, changed
subjects, unequal fixture results, budget failures, missing drills, a reused
replacement host, lost source and image/configuration rollback drift. It validates
the supplied measurements; it does not execute drills or independently attest to
their truth. Retain provider readbacks and protected workflow/reviewer references
outside public reports. Independent operator/research-owner review is still the
acceptance authority. JPR-030 closes only after that review of the full live window.
