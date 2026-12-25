# JPR-030 staging acceptance

The live pilot is open. On 2026-12-24, read-only IAP inspection found
`qtr-jarvis-stage/us-central1-a/research-stage-notebook` running a healthy Jupyter
service on digest `sha256:1d3d986b100f420c9f65408b677c4541a9a27b38db0b76370e5758d9f61f9252`.
Its older supervisor does not advertise the Marimo capability. This is a baseline
observation, not a two-editor pilot day. No host replacement or rollout was made
by that inspection.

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
