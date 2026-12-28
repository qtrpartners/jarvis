# Marimo alongside Jupyter: survey and delivery plan

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

Status: mandatory delivery under P8.1; JPR-024–027 are implemented and locally
qualified on 2026-12-24. The three provider image checks for PR #135 passed before
merge. JPR-028 browser/release gates and JPR-029 both-format research workflows
passed all three provider image/browser gates in #141, which is merged. The GCP
staging publication and live tunneled browser checks also pass. JPR-030 recovery
drills and full preparation passed on December 26; explicit operating/research acceptance remains open; the mandatory pilot
duration and calendar were withdrawn on December 28. See the
[recovery and pilot handoff](notebook-pilot-acceptance-2026-12-26.md). See [deployment and operations](marimo-operations.md).
Original survey: 2026-12-18. Scope updated: 2026-12-22.
Baseline: GitHub `qtrpartners/jarvis` main at
[`01c98888e8fb363f2bd036e3879f3520d916e6b8`](https://github.com/qtrpartners/jarvis/tree/01c98888e8fb363f2bd036e3879f3520d916e6b8).
Planning owner: Jarvis maintainer; implementation and operations assignees must be
named before their milestone starts. Estimates below are sequencing guidance,
not commitments. This document adds scope to P5.8 and Tier 1 of
[the production plan](../PRODUCTION_PLAN.md); it does not declare those complete.

The 2026-12-22 completion decision makes JPR-024–030 required. Preserve these
merged IDs; the unmerged IDE draft's reuse of them is superseded by IDE-001–007.
See the [version survey](ide-integration-project-plan.md) and
[required research matrix](required-research-delivery-plan.md). The historical
single-user pilot below is an incremental stage: per-user isolation and Jupyter
collaboration are now required separately under P8.6/P8.7. General desktop/browser
IDE delivery is required under P9. Service flags control staged deployment rather
than making project delivery optional. No new implementation or acceptance is
claimed by this scope update.

## 1. Survey of plan and implemented code

Current implementation: [ADR 0002](adr/0002-marimo-runtime.md) records the pinned
0.26.1 runtime, private-file/stdin authentication and lazy editor policy. The
`marimo` image role and deterministic Jupyter/native fixture are implemented.
All three provider extras have passing separate frozen local qualification;
the local full gate passed 611 tests with 118 environment-dependent skips.
The tables and workflow observations below retain the original survey baseline;
they are not current deployment observations.

The original [PLAN.md](../PLAN.md) establishes one image, portable jobs,
provider-neutral storage, disposable compute, and single-user tunneled notebooks.
The production plan supersedes its GCP provider question and extends its build
sequence. In particular, the original named-volume-only storage and simple
rollback descriptions are no longer an adequate account of the implementation.

| Area | Implemented evidence | Remaining acceptance boundary |
|---|---|---|
| Shared runtime | `pyproject.toml`, `uv.lock`, `docker/Dockerfile`, `docker/entrypoint.sh`; Python 3.12, scientific stack, Jupyter, Airflow, provider extras; non-root UID 50000 | Marimo is absent from manifest, lock, entrypoint, and smoke suite. The Dockerfile is still single-stage; template build hardening is a separate task. |
| Portable computation | `jobs/common/harness.py`, `storage.py`, `cloud.py`; `dags/_common.py`, `_providers.py`; `tests/test_jobs/`, `tests/test_dags/` | Database-backed market-data and incremental-consumer production work, point-in-time contracts, validated derived results, and the 30-day proving period remain Phase 5 work. Example P&L/VaR implementations are not evidence of domain acceptance. |
| Notebook services | `compose/notebook.yml`, `docker/jupyter/jupyter_server_config.py`, `scripts/smoke-image.sh` | One Jupyter service, host loopback port 8888, root `/data/notebooks`; no Marimo editor, tests, or workflow. Jupyter disables token/password and relies on host loopback and SSH/IAP. |
| Durable workspace | `compose/notebook.storage.yml`, `terraform/gcp/compute.tf`, `terraform/aws/notebook_efs.tf`, `packer/gcp/files/jarvis-notebook-storage`, `docs/notebooks.md` | GCP disk/snapshots and optional AWS EFS are implemented. Live replacement/restore evidence and AWS host-image/EFS acceptance remain distinct from configuration presence. |
| Deployment/configuration | `ctl/configuration.py`, `ctl/commands/deploy.py`, `ctl/release.py`, `packer/gcp/files/jarvis-compose`; configuration, release, deployment and supervisor tests | Notebook is a host role; Jupyter is a service. Compose overlay selection must be shared by deployment, supervisor, shell and logs. Supervisor currently accepts running containers with no Docker healthcheck, so process liveness alone cannot qualify Marimo readiness. |
| Release and recovery | `.github/workflows/ci.yml`, `release.yml`, `staging-integration.yml`, `recovery-drill.yml`, `scripts/release_evidence.py`, `gcp_staging_integration.py`, `gcp_recovery_drill.py` | Latest baseline CI succeeded. Recent staging runs were skipped; latest listed recovery run failed. Neither demonstrates a successful live acceptance exercise. |
| Research roadmap | Production-plan P5.8, JPR-018 through JPR-023, section 12 | P5.8 now implements Jupytext/project generation, manifests, notebook-to-batch API, catalog discovery and UTC point-in-time guards locally. Live cloud acceptance, tracking and OpenLineage remain pending. Marimo integration is mandatory and planned under P8.1. |

GitHub observations, retrieved on the survey date:

- [Baseline CI passed](https://github.com/qtrpartners/jarvis/actions/runs/36932028277).
- [Latest listed staging integration was skipped](https://github.com/qtrpartners/jarvis/actions/runs/36933611281).
- [Latest listed recovery drill failed](https://github.com/qtrpartners/jarvis/actions/runs/36910209703), on an earlier commit. Root cause was not investigated in this planning task.

These are workflow observations, not an audit of cloud resources or GitHub host
controls. Local implementation coverage below refers to source and existing
tests inspected, not a fresh full-suite certification. For this documentation
change, 34 existing architecture, configuration, release and service-supervisor
tests passed using the existing local Jarvis environment; this was not a fresh
frozen install, image build or cloud drill.

## 2. Outcome, constraints, and design proposal

A researcher can continue using Jupyter `.ipynb` notebooks and must be able to
edit native Marimo `.py` notebooks on the same Jarvis notebook host. Both import
the same maintained Python functions and access storage through existing helpers.
A disposable example in each interface must produce the same deterministic
result from a synthetic local database fixture in a clean locked environment.
All raw and derived market data must use an approved cloud or local database
connection, including notebook examples and batch promotion. Direct vendor calls
and direct market-data file reads cannot serve as alternate input paths. The
P5.1 plugin interface supplies portable queries/results and configuration-selected
cloud/local database adapters; engine and dataset choices remain open. Jupyter,
Marimo, and batch consumers use the same interface without provider-specific code.

Proposed architecture:

- Keep host/deployment role `notebook` and existing `ctl deploy notebook` semantics.
  Keep Jupyter enabled by default. Add deployment-gated Marimo as a second Compose service
  on that host, using the same exact image digest and attached notebook identity.
- Add Marimo to the shared runtime dependencies, regenerate `uv.lock` with the
  resolver, and verify each existing provider extra independently. Preserve the
  shared-image invariant; evaluate image growth before approving rollout.
- Add an explicit `marimo` entrypoint branch for `marimo edit` using `/data/notebooks`
  as the workspace. Use container interface `0.0.0.0`, container port 2718, and
  host mapping `127.0.0.1:2718:2718`; retain Jupyter's 8888 mapping. Document
  SSH/IAP forwards for both ports. No new public firewall rule is needed.
- Use `RP_NOTEBOOK_MARIMO_ENABLED`, default false, as validated non-secret policy.
  Plan `compose/notebook.marimo.yml` as a deployment-controlled overlay. A single resolved
  Compose-file list must include it consistently in every operational command.
  Avoid profiles that accidentally include disabled services in health checks.
- Mount the same verified workspace at `/data/notebooks`, including the GCP
  persistent-disk and AWS EFS paths. Apply storage and systemd restart-policy
  overlays to both enabled services. Mount failure must prevent either service
  starting. Production storage requirements remain unchanged.
- Retain single-user SSH/IAP as the access boundary. Explicitly enable Marimo
  token authentication and verify HTTP and WebSocket behavior through the tunnel
  against the pinned version. Keep tokens out of URLs in retained logs, CLI
  arguments/process listings, rendered policy, image layers and evidence. Qualify
  a supported file/environment-based secret mechanism before implementation is
  accepted; do not guess flags or inherit Jupyter's token-disabled configuration.
- Preserve `ctl shell notebook`'s Jupyter default. Support explicit
  `--service marimo` for shell/logs; reject a disabled/unknown service clearly.
  Include all enabled services in status, doctor, candidate preflight, deployment,
  release evidence and rollback, without introducing a new Terraform host role.

Native Marimo files belong under `notebooks/marimo/` in the private research
repository; Jupyter files remain under `notebooks/jupyter/`. Shared domain code
belongs in the research project's importable package. Jupytext pairing applies
to Jupyter sources only: its percent-format Python is not a native Marimo app.
Never treat the two formats as automatically interchangeable.

No notebook conversion is required to adopt the editor. Optional conversion
creates a new file, retains the original, reviews unsupported magics/widgets,
cell order and reactive dependencies, and compares designated results. Conversion
and export can execute code depending on options; execute only reviewed fixtures
in an isolated test context. Do not promise lossless round trips or UI equivalence.

This runtime slice retains Jupyter and delivers a staged single-user Marimo service.
P8.6/P8.7 subsequently deliver required isolated tenancy and Jupyter collaboration;
P9 delivers desktop/browser IDE workspaces. Public Marimo applications and automatic
promotion of reactive cells to production jobs remain outside this slice.
Authenticated live dashboards at shared URLs are separately required under
[P8.9 / REX-009](marimo-dashboard-project-plan.md), with reviewed releases,
individual/group grants, governed data identity, isolated viewers and app lifecycle
acceptance. Existing editor delivery does not establish that publishing service.
Browser closure may end private interactive work; durable computation continues
through existing job modules and batch services.

## 3. Production-template guidance applied

Use the production-project-template's outcome/constraints/acceptance brief,
small reversible milestones, evidence-linked findings, explicit ADR, frozen
dependencies, release checklist and rollback contract. References reviewed:

- [Project brief](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/PROJECT_BRIEF.md)
- [Improvement plan](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/IMPROVEMENT_PLAN.md)
- [ADR](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/ADR.md)
- [Release readiness](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/checklists/RELEASE_READINESS.md)

The guide used was the local `production-project-template` checkout at
`c5b331b82355a6dca150f0b1730e9f0cd6133361`; links above pin that revision. Adapt the guide to Jarvis rather than copying
a generated scaffold over the existing platform. In particular, keep financial
logic in tested modules, use synthetic fixtures, and leave production data and
credentials out of examples and public reports.

## 4. Ordered implementation backlog

JPR-024–029 are implemented and locally qualified. JPR-028 now gates both browser
editors in every provider image and in immutable staging publication; all nineteen
checks passed before #141 merged. JPR-029 provides separate native files and clean deterministic
research execution. [JPR-030 pilot tooling and the live procedure](notebook-pilot.md)
are implemented. GCP stage now runs both editors with verified live browser access;
all four recovery drills and full preparation passed on December 26. The approved
December 28–31 and January 4 observations run from this Mac at 10:00 AM Eastern.
Joshua Myers serves as both assigned reviewers; acceptance remains pending.
Joshua Myers is the accountable maintainer for this implementation; downstream
operating and release acceptance still require their named owners. See ADR 0002
and the maintained fixture tests for evidence and remaining artifact/live gates.

| ID / dependency | Smallest deliverable and files | Acceptance evidence | Owner / target |
|---|---|---|---|
| JPR-024 / none | Record ADR 0002; qualify a released Marimo version with Python 3.12, Airflow and each provider extra; choose secure token delivery, HTTP/WebSocket probes, proposed limits and image-size budget. | Resolver-generated candidate lock; CLI behavior against installed version; threat review of host, container network and browser boundary; explicit decision on limits and secret source. Block on unresolved authentication. | Platform maintainer / M0 |
| JPR-025 / 024 | Add dependency/lock and `marimo` dispatch; add synthetic native notebook and shared pure-function fixture outside ignored private `notebooks/`. | Frozen installs for GCP/AWS/Azure; native notebook validates and executes headlessly with bounded timeout and no cloud/network dependency; deterministic result matches Jupyter example. Test entrypoint argument handling and exit/SIGTERM behavior. | Runtime maintainer / M1 |
| JPR-026 / 025 | Add deployment-controlled Compose overlay and typed enablement key; update `ctl/configuration.py`, `ctl/commands/_util.py` allowlists, runtime base/example configuration, deployment packaging, storage/systemd overlays. | Missing key defaults to Jupyter only; bad values rejected; fingerprint changes on toggle; Compose render verifies digest equality, loopback ports, UID 50000, verified volume, resource limits, bounded log rotation and no secrets. Missing PD/EFS mount fails closed for both services. | Platform maintainer / M2 |
| JPR-027 / 026 | Share effective Compose selection across deploy, `ctl/release.py`, shell/logs and baked `jarvis-compose`; add authenticated editor readiness probe and explicit enabled-service inventory. | Existing Jupyter CLI defaults pass; Marimo shell/log selection works; disabled Marimo omitted from health; a running but unresponsive Marimo fails readiness; failed candidate restores prior digest AND prior configuration/service set. Probe has timeout and no notebook execution. | Platform maintainer / M2 |
| JPR-028 / 027 | Extend `scripts/smoke-image.sh`, relevant tests and pinned reusable CI in `jarvis-automation`; update release/staging evidence and baked-host artifact inputs. | All three image variants start both editors; unauthenticated Marimo access denied; tunneled HTTP/WebSocket interaction and save/reopen work; both services use identical release identity; no credentials in logs/evidence. Update reusable workflow full SHA in Jarvis if it changes. | CI/release maintainer / M3 |
| JPR-029 / 025 | Extend JPR-018 research-template design for both notebook types; add format-specific hygiene and a conversion guide for user-selected migrations; update README, notebook, configuration and reproducibility documentation. | Fresh research example imports shared code from both interfaces; clean execution matches fixture result; outputs/metadata reviewed; conversion preserves original and documents unsupported cases. Document exact frozen commands, stop/start and tunnel steps. | Research maintainer / M3 |
| JPR-030 / 028,029 | Required GCP staging technical qualification and owner acceptance; restart, host replacement/restore and rollback drills; review metrics before wider enablement. | Retained evidence binds source SHA, lock hash, image digest, config fingerprint, host image, fixture checksum and both results. Saved files survive replacement; each editor reconnects; forced unhealthy candidate rolls back; agreed budgets pass. | Operator and research owner / M4 |

M0 is a qualification spike; M1 is the local walking skeleton; M2 completes
operations; M3 qualifies artifacts and workflows; M4 is a separately evidenced
technical qualification. The production plan records a remaining-effort estimate.
No minimum pilot duration or calendar is required; normal owner acceptance completes M4. JPR-024
through JPR-030 extend, rather than replace, JPR-018 through JPR-023. Basic editor
support need not wait for experiment tracking, catalog, or a future research CLI.

## 5. Verification and operating contract

Proposed stage budgets, to accept or revise in M0 using a declared host profile:
readiness within 120 seconds; idle Marimo container below 1 GiB RSS over a
30-minute sample; CPU cap 2 cores and memory cap 4 GiB; existing Jupyter fixture
median runtime regression at most 10% across five same-host clean executions;
compressed image growth at most 15% relative to the baseline provider image.
Record baseline values and measurement conditions first. These are proposed
acceptance thresholds, not observations or universal performance claims.

Run focused configuration, deployment, release, supervisor and architecture
regressions after each coherent slice. At M3 run Jarvis's documented Ruff, mypy,
pytest, package build and provider-image smoke gates from frozen installs. Do
not invent a `make check` target that the current Makefile does not provide.
Keep default tests independent of production services; isolate cloud drills and
browser/WebSocket checks in explicitly selected integration jobs.

Top failure cases and required checks:

1. Port/authentication exposure: host listener inspection, unauthenticated denial,
   token leakage checks and a successful authenticated tunneled WebSocket session.
2. False readiness: alive-but-hung editor fails a bounded application-level probe;
   disabled services are excluded. Health must not execute user notebooks.
3. Lost source: missing storage prevents startup; save/reopen and restored-host
   checks verify Git revision plus file hashes for both notebook formats.
4. Configuration/release drift: every enabled editor uses the desired digest and
   fingerprint; failed update restores the prior service set and image.
5. Reactive rerun side effects: examples call pure shared functions; explicit
   reviewed actions own writes/submissions. Test that recomputation does not
   duplicate a batch submission or overwrite published results.

Emit bounded service startup/readiness/shutdown outcomes and error codes with
service, image and configuration identity; exclude notebook contents, outputs,
tokens, signed URLs and private paths. Reuse existing log collection and retention.
During bounded staging qualification and normal operations, review readiness
latency, restart failures, memory and Jupyter regressions. A missing mount, exposure,
data loss, failed rollback or exceeded agreed resource limit stops expansion.

Rollback: save/commit private source, disable the overlay in reviewed policy,
render configuration and use the existing transactional release path to restore
the last accepted image/configuration. Stop Marimo before restoring workspace
snapshots. Do not delete the shared volume or convert notebook files in place.
No database migration is required. A newer native notebook may not run on an
older Marimo version; retain source revisions and qualify this compatibility in
rollback testing. Closing Marimo must not stop Jupyter or delete its files.

Bounded verification: each implementation PR declares its relevant acceptance
rows, makes at most three evidence-changing correction passes and uses at most
one engineering day before reassessing scope. Stop once the rows pass; escalate
unresolved authentication, corruption or production-control findings to the
accountable owner. The bound is a review checkpoint, not permission to skip gates.

## 6. External contracts to recheck at implementation time

Marimo supports native Python notebooks, a browser editor, script execution and
exports. Exact flags, authentication mechanisms and compatibility must be checked
against the version selected in M0; do not copy current documentation defaults
into the launcher without verifying the installed CLI.

- [Marimo CLI](https://docs.marimo.io/cli/): editor, run, conversion and export interfaces.
- [Security model](https://docs.marimo.io/security/): edit/run trust differences and authentication.
- [Jupyter migration](https://docs.marimo.io/guides/coming_from/jupyter/): migration limitations and format differences.
- [Exporting](https://docs.marimo.io/guides/exporting/): supported export workflows.

Authenticated shared run-mode applications are required in the separate
[dashboard delivery plan](marimo-dashboard-project-plan.md) under P8.9 / REX-009;
anonymous/public-internet apps remain outside the initial contract. Required
per-user isolation/collaboration, provider qualification and notebook-to-batch
acceptance are owned by P8.6–P8.8, with dashboard integration required for REX-008
exit. Required general desktop/browser IDE acceptance is P9.
Track their separate receipts rather than treating this editor service as proof.
