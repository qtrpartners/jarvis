# DASH-006 installer correction and additional-start amendment

Status: **prepared; additional Linux start not yet approved**. PR160 stays draft
and on hold. Prepared 2026-12-29T11:47:43.256743+00:00. Implementation: Codex. Resource and final
research/security/data/operations decision: Joshua Myers.

## What the approved phase established

The owner explicitly approved the frozen [two-phase plan](../dash006-admission-clients-2026-12-29/REVIEW.md).
Its first Linux start, operation `9ee72cdf9eb04813aecf7984ed9dee9b`, passed exact-source,
50/50 fresh-CI and stopped-VM checks. Private TLS Hub readiness passed. The overlay
installer then failed with `FileExistsError` on `overlay/workspaces` while adding
the third of four runtime modules. It created that shared directory for the
workspace Hub and attempted to create it again for workspace models. The installer
had omitted `exist_ok=True`; its prior AST/import controls did not execute this
installation path. This preparation defect was missed and is corrected here.

No candidate override or loaded-module proof was reached. **Neither Firefox nor
Chrome began testing.** This run supplies no evidence that the earlier application
HTTP500 is fixed or still present. Exact runtime candidate remains
`dc6188a9fab4e2c865299c7326d9213b2dfba563`, with all50 PR checks passing at this
run's preflight; the original CI/browser artifact review remains applicable to
that unchanged source. No application code, image, lock, authority, quota or numeric
gate changes in this correction.

The [retained failed-run records](failed-linux-run/evidence-binding.json) bind the
original owner approval and manifest, execution, CI clearance and cleanup evidence.
The [controlled error](failed-linux-run/controlled-error.json) excludes private
command logs, configs and credentials. No private backup is accessed or included.

## Cleanup and accounting

Cleanup passed with zero live registry sessions and zero owned viewer/client
containers, networks and home images. The operation directory was removed; only
task-owned images were eligible for removal. The candidate override had not been
installed. The VM is **TERMINATED** and original1800-second STOP scheduling is
restored, as verified by both execution and an [independent provider readback](independent-stopped-vm-readback.json).

This attempt used **124 conservative seconds**, bringing the aggregate to
**4,242 of6,600** and leaving **2,358 seconds**. The macOS start was not consumed
and its Linux full-pass gate remains closed. The USD2 incremental cap, USD11 GCP,
USD25 combined and USD5 cleanup reserve stay unchanged.

## Exact correction and controls

The generated installer creates the owned overlay directory, reuses the owned
shared workspace directory and rejects symlinked overlay/workspace parents and
existing destination files before moving modules. It still verifies every payload
hash before any move and never edits the frozen application source. Runtime
activation still requires all four loaded module hashes and live MainPID proof.

Seven filesystem cases execute the generated installer in a fresh Python process
against real isolated files. Both valid empty/preexisting shared-directory cases
reproduce the old failure and pass after the correction; negative controls cover
corrupt models/store hashes, foreign directory symlinks and existing target files.
The [validation summary](validation.json) records **99 passing tests plus2 subtests**
and passing Ruff, including the existing four-module import, normal TLS, native
authorization, terminal-error, budget, cleanup and Linux-to-macOS binding controls.

[Amended manifest](candidate-manifest.json) SHA256 `86caffa016b4dbed83ea4b24d7074cb6946b7593b371b2d778a8567be25d3501`.
[Prepared source archive](prepared-client-source.tar.gz) SHA256 `9b58aa607c34795f613ce74d178e2cb0acee439fe25cb77ed69e30d285fd4047`.
The archive contains only frozen qualification source/tests and manifest. It contains
no owner receipt for this amendment, start reservation, private config, browser
profile, credentials, execution records or raw logs. The earlier approved packet
and failed run remain immutable; no previous start reservation is reset.

## Requested amendment

Approve **one replacement Linux start** for this installer correction, retaining
the already-approved **one gated macOS start**, each at most1,000 provider seconds.
This makes at most **three starts across the plan**, of which one is already consumed.
No time or cost ceiling increase is requested. Conservative worst reservation:
`4242 + 2 × (1000 + 120) = 6482 ≤ 6600`. The retained full6600-second quote model
is USD1.9162, not an invoice/current-price guarantee; USD2 remains binding.

Linux runs default-profile Firefox146.0.1 then actual Chrome159.0.8154.112 if time
permits. MacOS15.1 arm64 runs native Firefox146.0.1 then signed actual
Chrome159.0.8154.113 only after **both Linux clients fully pass** and exact execution,
manifest and cleanup bindings verify. An incomplete Linux phase keeps macOS blocked.
No automatic repeated Linux start, third remaining phase or merge is authorized.
The new strict owner receipt requires explicit additional-start approval bound to
this amended manifest; the previous approval cannot pass that gate.

All original TLS/CSP, default Firefox preferences, native authority/quota checks,
120-second cold /30-second query /5-second denial, test-stop880 seconds, provider
hard-stop1000 seconds, task-only trust/relay and cleanup rules remain. Stop on the
first failed required assertion, wrong source/client, insufficient budget or cleanup
uncertainty. Each consumed start is retained regardless of its result. Safari
remote automation stays **Disabled**; Windows stays held with no billing change.
The current [acceptance matrix](../dash006-admission-clients-2026-12-29/REVIEW.md#remaining-owner-acceptance-boundaries)
remains open; the current exact-subject GCP500/reopening gate still blocks merge
and no full owner acceptance is requested or supplied.
