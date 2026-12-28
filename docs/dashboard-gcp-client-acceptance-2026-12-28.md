# DASH-006 GCP client qualification and owner handoff

Status: in progress; acceptance is blocked pending required client evidence.
Owner: Joshua Myers, synthetic research/security/data/operations decision.
Implementation: Codex under the December 28 instruction to complete qualification.

## Subject and blocking rubric

PR #158 subject: `e990417eba5bd0fc968fb2d7ccc3425f040006fe`, based on main
`86dc67246e012f90b87f0d9b9b92f6c9293e60b9`. Client harness changes are isolated on
`feat/dash006-client-qualification-20261228` so they do not silently change that
candidate. Ordinary CI/review and explicit acceptance remain required.

The application subject is the previously qualified synthetic GCP release at
source `d50690b81d07510b22980cb3d6c93a938ac43031`, runtime
`us-central1-docker.pkg.dev/qtr-jarvis-stage/dash005-20261228/core@sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`.
Use the [retained qualification](dashboard-gcp-qualification-2026-12-28.md),
[build manifest](evidence/research/dash005-gcp-2026-12-28/build-manifest.json) and
[current acceptance rubric](dashboard-pilot.md).

| Blocking dimension | Required evidence | Current boundary |
|---|---|---|
| Candidate | Full current-head CI; reviewed code/evidence; retained first failures | #158 checks running at start of this work |
| Browser compatibility | Actual widget/authentication and independent viewer backends in each declared browser | Chromium Linux exists; native Safari and Firefox being added; Chromium/WebKit never count as Chrome/Safari |
| GCP client path | Real private hostname/TLS, Hub login, individual/group audience, independent state, third-user denial, live revoke, update/unpublish/recovery | Existing fixed-GCP Linux Chromium evidence; additional native client paths remain open |
| Host/client support | Actual declared macOS/Windows/Linux cells and exact versions | Existing host CLI CI is narrower than dashboard/browser acceptance; owner reports no usable Windows client |
| Security and cleanup | Current grants; unchanged numeric gates; task-scoped trust; zero owned resource residue; retained charges | Reuse matching retained evidence; no global trust change or arbitrary permission expansion |
| Owner decision | Explicit response to the frozen packet and its residual risks | Pending; task authorization and pilot withdrawal supply no acceptance |

## Verification scope and stop rules

Extend the existing run-mode prototype and managed Linux fixture, keeping original
readiness, query, revocation, capacity and cleanup assertions. Record actual browser
version, native OS/build/architecture, image/profile/lock and evidence scope. Add
isolated Firefox CI lanes without removing the existing Chromium lanes. Native
Safari uses SafariDriver with certificate validation enabled; a loopback component
probe does not establish GCP TLS/ingress or multi-user Hub acceptance.

Use at most three evidence-changing corrections per coherent slice before
reassessing. Stop on disclosure, authority ambiguity, wrong artifact, unbounded
cost or cleanup failure. Do not weaken thresholds or silently omit a required
client. A missing Windows machine remains an untested required cell. No replacement
pilot calendar is introduced.

Reuse the immutable image for local component tests; local emulated amd64 runtime
execution on an arm64 Mac must be recorded and is not native arm64 image acceptance.
No GCP VM start or new cloud cohort is authorized by this document. Prepare any
additional bounded provider run with exact identity, conservative costs, automatic
stop, retained originals and cleanup before execution under applicable authority.

## Handoff decision

Full DASH-006 completion requires the required technical/client rows and an actual
owner decision. If required cells remain unavailable, present a narrower GCP
engineering handoff with those cells explicitly open. A narrower decision cannot
mark the full milestone complete, change provider maturity or supply JPR-030's
independent editor acceptance.

Retain browser-setting changes and restoration status in the final handoff. The
owner approved Safari remote automation, then enabled it directly after the native
enable command required administrator authentication. No administrator credential
was collected. No task CA or global browser proxy/trust setting has been changed.

## Execution checkpoint

- PR #158: 45 current-head checks pass. macOS 26 was cancelled before any step
  executed; its original job is retained and one targeted retry is queued. No
  cancelled check is counted as success. The focused diagnostic/privacy tests
  pass (12); all 112 qualification and 13 withdrawal manifest entries verify.
- macOS 15.1 arm64 / Safari 18.1: native login, real widget recomputation and
  independent backends pass in 14.51 seconds; zero owned containers remain.
  The first probe used an insufficient editor selector; its editor-absence claim
  is superseded by the maintained `.cm-content` assertion in the current harness.
  A fresh current-harness native run is required before crediting that assertion.
- macOS 15.1 arm64 / Firefox 146.0.1: the existing authentication, recomputation,
  viewer isolation and editor-absence component assertions pass in 18.36 seconds;
  zero owned containers remain. The task-installed Firefox cache was removed
  after retaining the result to relieve disk pressure.
- Both local probes used the exact GCP image under Docker Desktop amd64 emulation.
  They establish loopback components, not private GCP TLS, Hub roles or provider
  acceptance. Original local reports did not record the dirty harness identity;
  future runs record Git revision, dirty status and exact harness file hashes.
- macOS Chrome: download/extraction failed from local disk exhaustion. The
  partial task directory and archive were removed; no Chrome pass is claimed.
- New CI adds separate actual Chrome and Firefox lanes for both the run-mode
  prototype and the full managed Linux dashboard fixture, preserving the existing
  Chromium check names, assertions and shared-runner functional scope. Results
  remain pending until actual CI finishes.
- Windows: the owner reports no usable client. Native host CLI CI passes, while
  the Windows browser/GCP dashboard journey remains untested and required.
- Further local native execution is blocked by disk capacity and a Docker daemon
  error. Removing only this task's pulled image was attempted but timed out;
  its local-cache disposition is unresolved. No unrelated files were removed.
- GCP VM remains stopped according to the read-only provider check. No new
  cloud VM run, rollout, IAM change, global trust change or replacement pilot
  schedule occurred. Existing retention cleanup remains applicable.

[Controlled client records](evidence/research/dash006-clients-2026-12-28/)
retain original results and open gates. No full acceptance is recorded.
