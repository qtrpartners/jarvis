# JPR-030 recovery and pilot handoff — 2026-12-26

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


JPR-030 remains open until five actual approved working-date observations and
explicit operating/research acceptance are complete. Recovery drills and
preparation measurements do not stand in for the pilot. Joshua Myers is the
named operating reviewer and research reviewer; neither decision is prefilled.

## Source integration

[PR #144](https://github.com/qtrpartners/jarvis/pull/144) was integrated at the
owner's explicit instruction, at exact source head `9bfbcaa`, into main
`2bcbcf4`. Eighteen checks passed; the macOS 26 hosted-runner acquisition gap
remained recorded rather than represented as a pass. This source integration
does not qualify the missing OS cell or authorize a production rollout.

## Two-editor replacement

The reviewed full staging plan changed only the notebook VM and its DNS record.
The original independently managed workspace disk, attached identity, N2 host
profile and accepted baked image were preserved. Fresh stopped-service boot and
workspace snapshots and a private deployment backup preceded replacement.

The new numeric instance ID differs from the source host. Its baked supervisor
and selector hashes match the host manifest; the workspace filesystem UUID is
unchanged. Both accepted editor services became healthy in 10.453 seconds.
Authenticated browser/WebSocket reconnect, the three owned saved-file hashes,
and both deterministic fixtures passed. Deletion protection was restored and
the final full Terraform plan has zero changes.

The effective configuration remains
`sha256:4411630a760229b8636f422b00bf7e04563f6809fa557cb5660c93143e0df36a`.
The operator manifest was refreshed using the original `staging-acceptance`
group and Marimo overlay; an initial render with the default group was not used.
The accepted application digest remains
`sha256:8979eca260c7a05b4e1135331a517c4740667f1953aa44b8b5abcb30baf3e76e`.

## Isolated snapshot restore

The fresh workspace snapshot was restored to a different disk on a disposable
private VM with no service account or external IP. The clone was attached and
mounted read-only. Only the owned synthetic project was mounted into the
qualification container; its network was disabled, root filesystem read-only,
capabilities dropped and CPU/memory/PID limits explicit. No cloud credential or
Marimo token was supplied to that container.

Saved-source hashes matched, and clean Jupyter and native Marimo execution
matched the retained expected result hash. The retained non-secret configuration
was verified separately. After verification, the temporary VM, boot disk and
cloned workspace disk were deleted and their absence checked. The live disk and
retained rollback snapshots remain in place.

The first image lookup used the OCI configuration digest as a Docker handle.
Docker's importer reports the manifest digest as the handle for this digest-only
archive. Both raw manifest/configuration blob hashes and their relationship were
verified, then the already-loaded manifest image was used. No runtime rebuild,
credential transfer or changed source bytes were substituted. The earlier
lookup/connection failures remain in private evidence.

## Local observation and review workflow

The operator selected this Mac for the five dated checks. It must remain awake
and connected with valid IAP/OS Login access. The observer uses a frozen local
qualification environment and pinned source files. It verifies the exact host,
image/configuration/lock identity and owned source, performs both browser
save/reopen and anonymous-access denial checks, executes both fixtures, then
collects 31 host-local RSS measurements over at least 30 minutes. Collection
survives a tunnel interruption; incomplete measurements and failures are retained.

Baseline timings were remeasured on the replacement host before either candidate
editor was enabled. Image-size evidence remains bound to the same immutable
linux/amd64 registry manifests. Readiness in a daily observation measures the
operator connection plus service/browser readiness journey; the separately timed
startup and recovery receipts remain explicit.

The observer writes **unreviewed measurements**, never a human sign-off. Its date
guard rejects non-calendar days and never backfills missed observations. The
packet builder rejects preparation data in pilot slots, future/mismatched dates,
changed subjects, budget failures and incomplete drills. A human acceptance
record must bind the exact completed packet hash, the assigned reviewer alias,
both reviewer roles and an actual review time after the measurements.

The approved checks start at **10:00 AM Eastern (15:00 UTC)** on December 28–31,
2026 and January 4, 2027; January 1 is excluded. The Mac's calendar timezone is
`America/Indiana/Indianapolis`; retain that timezone and keep this Mac awake and
connected. The job uses `caffeinate` while running, but that cannot wake a closed
or sleeping Mac before its start. Evidence records the actual UTC observation
date. No December 26 preparation measurement counts as one of those dates.
The local job retires after the approved window; it does not stop or delete the
live notebook or its recovery snapshots. Missing dates or failed measurements
require an explicit revised plan rather than a synthetic replacement receipt.

Private evidence, plans, job definition and review packets are retained in the
operator's ignored `.runtime/jpr030/` directory. They contain safe identities,
checksums, timings and measurements rather than notebook contents, token values
or raw unrestricted logs. The packet's `REVIEW.md` is the human review entrypoint.

The full preparation run passed with 31 real samples spanning
1800.024 seconds; peak RSS was 286.281 MiB.
The operator/browser readiness journey took 20.516 seconds.
Same-host baseline/candidate Jupyter medians were
1.639/1.698 seconds;
all agreed preparation budgets passed. This remains **preparation, 0/5 pilot days**.

Fresh current-host restart and forced-unhealthy rollback both passed, followed
immediately by both fixture executions, both existing-file browser reconnects,
authenticated WebSocket checks and unchanged saved-source hashes. Restart recovery
took 10.559 seconds; submitted unhealthy-trial recovery
took 146.255 seconds, with subsequent verification time
recorded separately. Rollback restored the exact accepted image, configuration
and two-service set through the integrated durable host transaction.

The local LaunchAgent was registered and read back successfully for the five
10:00 AM Eastern checks and January 5 cleanup. A real December 26 invocation
collected no pilot day and generated the pending **0/5** review packet. See the
[bounded evidence summary](evidence/research/jpr030-recovery-2026-12-26.json)
for unreviewed drill records, exact identities, timings and private-receipt hashes.
Neither the recovery results nor schedule registration is human acceptance.

## Operating the retained job

The private `scheduled-plan.json` pins the stage instance, release/configuration,
owned fixture/source hashes, SSH routing and the six frozen runner files.
The dedicated `observer-venv` was synchronized from the frozen lock with the
qualification dependencies. Its minimal environment pins `CLOUDSDK_PYTHON` to
that Python 3.12 interpreter; a preflight under that environment verified exact
instance lookup and IAP SSH after detecting an unsupported system Python.
The earlier preparation permission failure and this failed preflight remain
retained. The LaunchAgent runs only the five approved dates,
plus a January 5 invocation to refresh the review packet and retire its own
schedule. Other LaunchAgents are outside its cleanup scope.

Inspect `schedule-registration.json` for actual registration status,
`pilot-job.stdout.log` / `pilot-job.stderr.log` for job dispatch, and
`review/REVIEW.md` with `review/status.json` for actual measured days and blockers.
An incomplete/failed date retains its first attempt and requires reconciliation;
the scheduled runner does not overwrite or silently retry it. An expired login
session, lost IAP access or sleeping/offline Mac can prevent collection.

After all five real days pass, Joshua Myers reviews the exact
`review/bundle-<sha256>.json` and retained failures in both assigned roles.
The hash-specific `review-request-<sha256>.json` remains a pending template.
Only an explicit acceptance, actual review timestamp, both role names and the
assigned alias bound to that bundle may be placed in `review/review.json`.
From the repository root, rebuild with the retained helper after recording that
decision:

```bash
.runtime/jpr030/observer-venv/bin/python .runtime/jpr030/refresh_review.py
```

The helper invokes the pinned packet runner;
`accepted-evidence.json` is written only when all measurement and review gates
pass. The evidence checker then validates that accepted file. A local notification
request signals attention; it does not establish that the reviewer saw or accepted
anything. JPR-030 and its project-plan gate remain open until this review.
