# Marimo alongside Jupyter: survey and delivery plan

Status: proposed; implementation not started. Surveyed 2026-12-18.
Baseline: GitHub `qtrpartners/jarvis` main at
[`01c98888e8fb363f2bd036e3879f3520d916e6b8`](https://github.com/qtrpartners/jarvis/tree/01c98888e8fb363f2bd036e3879f3520d916e6b8).
Planning owner: Jarvis maintainer; implementation and operations assignees must be
named before their milestone starts. Estimates below are sequencing guidance,
not commitments. This document adds scope to P5.8 and Tier 1 of
[the production plan](../PRODUCTION_PLAN.md); it does not declare those complete.

**Mos Eisley integration extension, 2026-12-20:** [section 7](#7-mos-eisley-authoring-and-publication-integration)
adds JPR-031–034 and shared acceptance with Mos's MJI-001–006. This extension is
planned; neither marimo service delivery nor agent authoring is implemented.
Source recheck used Jarvis `f60a51221a88234d0a863cd54c97006ab8a6430c` and Mos
`64c02a82fe7bfefdb1afda84a14e5a9df23d5747`. The observations below are the dated
December 18 baseline; later [staging/recovery](persistent-staging-acceptance-2026-12-20.md)
and [production/rollback](production-rollback-2026-12-20.md) records supersede
those historical operational observations for their exact Jupyter scope, not
for the proposed marimo service.
The [Mos/Jarvis integration survey](mos-marimo-integration-survey-2026-12-20.md)
records the source-policy experiment and the cross-project gaps behind section 7.

## 1. Survey of plan and implemented code

The original [PLAN.md](../PLAN.md) establishes one image, portable jobs,
provider-neutral storage, disposable compute, and single-user tunneled notebooks.
The production plan supersedes its GCP provider question and extends its build
sequence. In particular, the original named-volume-only storage and simple
rollback descriptions are no longer an adequate account of the implementation.

| Area | Implemented evidence | Remaining acceptance boundary |
|---|---|---|
| Shared runtime | `pyproject.toml`, `uv.lock`, `docker/Dockerfile`, `docker/entrypoint.sh`; Python 3.12, scientific stack, Jupyter, Airflow, provider extras; non-root UID 50000 | Marimo is absent from manifest, lock, entrypoint, and smoke suite. The Dockerfile is still single-stage; template build hardening is a separate task. |
| Portable computation | `jobs/common/harness.py`, `storage.py`, `cloud.py`; `dags/_common.py`, `_providers.py`; `tests/test_jobs/`, `tests/test_dags/` | OHLCV/vendor and feed production work, point-in-time contracts, validated derived results, and the 30-day proving period remain Phase 5 work. Example P&L/VaR implementations are not evidence of domain acceptance. |
| Notebook services | `compose/notebook.yml`, `docker/jupyter/jupyter_server_config.py`, `scripts/smoke-image.sh` | One Jupyter service, host loopback port 8888, root `/data/notebooks`; no Marimo editor, tests, or workflow. Jupyter disables token/password and relies on host loopback and SSH/IAP. |
| Durable workspace | `compose/notebook.storage.yml`, `terraform/gcp/compute.tf`, `terraform/aws/notebook_efs.tf`, `packer/gcp/files/jarvis-notebook-storage`, `docs/notebooks.md` | GCP disk/snapshots and optional AWS EFS are implemented. Live replacement/restore evidence and AWS host-image/EFS acceptance remain distinct from configuration presence. |
| Deployment/configuration | `ctl/configuration.py`, `ctl/commands/deploy.py`, `ctl/release.py`, `packer/gcp/files/jarvis-compose`; configuration, release, deployment and supervisor tests | Notebook is a host role; Jupyter is a service. Compose overlay selection must be shared by deployment, supervisor, shell and logs. Supervisor currently accepts running containers with no Docker healthcheck, so process liveness alone cannot qualify Marimo readiness. |
| Release and recovery | `.github/workflows/ci.yml`, `release.yml`, `staging-integration.yml`, `recovery-drill.yml`, `scripts/release_evidence.py`, `gcp_staging_integration.py`, `gcp_recovery_drill.py` | Latest baseline CI succeeded. Recent staging runs were skipped; latest listed recovery run failed. Neither demonstrates a successful live acceptance exercise. |
| Research roadmap | Production-plan P5.8, JPR-018 through JPR-023, section 12 | Jupytext/project generation, run manifests, notebook-to-batch API, tracking and catalog are planned; Marimo must not depend on pretending those are available. |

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

A single researcher can continue using Jupyter `.ipynb` notebooks and optionally
edit native Marimo `.py` notebooks on the same Jarvis notebook host. Both import
the same maintained Python functions and access storage through existing helpers.
A disposable example in each interface must produce the same deterministic
result from a synthetic Parquet fixture in a clean locked environment.

Proposed architecture:

- Keep host/deployment role `notebook` and existing `ctl deploy notebook` semantics.
  Keep Jupyter enabled by default. Add opt-in Marimo as a second Compose service
  on that host, using the same exact image digest and attached notebook identity.
- Add Marimo to the shared runtime dependencies, regenerate `uv.lock` with the
  resolver, and verify each existing provider extra independently. Preserve the
  shared-image invariant; evaluate image growth before approving rollout.
- Add an explicit `marimo` entrypoint branch for `marimo edit` using `/data/notebooks`
  as the workspace. Use container interface `0.0.0.0`, container port 2718, and
  host mapping `127.0.0.1:2718:2718`; retain Jupyter's 8888 mapping. Document
  SSH/IAP forwards for both ports. No new public firewall rule is needed.
- Use `RP_NOTEBOOK_MARIMO_ENABLED`, default false, as validated non-secret policy.
  Plan `compose/notebook.marimo.yml` as an optional overlay. A single resolved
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

Non-goals: replacing Jupyter, public Marimo apps, multi-user tenancy, collaborative
editing, a second image/environment, a new scheduler, or automatic promotion of
reactive cells to production jobs. Browser closure may end interactive work;
durable computation continues to use existing job modules and batch services.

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

All entries are **not started**. Owners are accountable roles pending assignment.

| ID / dependency | Smallest deliverable and files | Acceptance evidence | Owner / target |
|---|---|---|---|
| JPR-024 / none | Record ADR 0002; qualify a released Marimo version with Python 3.12, Airflow and each provider extra; choose secure token delivery, HTTP/WebSocket probes, proposed limits and image-size budget. | Resolver-generated candidate lock; CLI behavior against installed version; threat review of host, container network and browser boundary; explicit decision on limits and secret source. Block on unresolved authentication. | Platform maintainer / M0 |
| JPR-025 / 024 | Add dependency/lock and `marimo` dispatch; add synthetic native notebook and shared pure-function fixture outside ignored private `notebooks/`. | Frozen installs for GCP/AWS/Azure; native notebook validates and executes headlessly with bounded timeout and no cloud/network dependency; deterministic result matches Jupyter example. Test entrypoint argument handling and exit/SIGTERM behavior. | Runtime maintainer / M1 |
| JPR-026 / 025 | Add optional Compose overlay and typed enablement key; update `ctl/configuration.py`, `ctl/commands/_util.py` allowlists, runtime base/example configuration, deployment packaging, storage/systemd overlays. | Missing key defaults to Jupyter only; bad values rejected; fingerprint changes on toggle; Compose render verifies digest equality, loopback ports, UID 50000, verified volume, resource limits, bounded log rotation and no secrets. Missing PD/EFS mount fails closed for both services. | Platform maintainer / M2 |
| JPR-027 / 026 | Share effective Compose selection across deploy, `ctl/release.py`, shell/logs and baked `jarvis-compose`; add authenticated editor readiness probe and explicit enabled-service inventory. | Existing Jupyter CLI defaults pass; Marimo shell/log selection works; disabled Marimo omitted from health; a running but unresponsive Marimo fails readiness; failed candidate restores prior digest AND prior configuration/service set. Probe has timeout and no notebook execution. | Platform maintainer / M2 |
| JPR-028 / 027 | Extend `scripts/smoke-image.sh`, relevant tests and pinned reusable CI in `jarvis-automation`; update release/staging evidence and baked-host artifact inputs. | All three image variants start both editors; unauthenticated Marimo access denied; tunneled HTTP/WebSocket interaction and save/reopen work; both services use identical release identity; no credentials in logs/evidence. Update reusable workflow full SHA in Jarvis if it changes. | CI/release maintainer / M3 |
| JPR-029 / 025 | Extend JPR-018 research-template design for both notebook types; add format-specific hygiene and optional conversion guide; update README, notebook, configuration and reproducibility documentation. | Fresh research example imports shared code from both interfaces; clean execution matches fixture result; outputs/metadata reviewed; conversion preserves original and documents unsupported cases. Document exact frozen commands, stop/start and tunnel steps. | Research maintainer / M3 |
| JPR-030 / 028,029 | Opt-in GCP stage pilot; restart, host replacement/restore and rollback drills; review metrics before wider enablement. | Retained evidence binds source SHA, lock hash, image digest, config fingerprint, host image, fixture checksum and both results. Saved files survive replacement; each editor reconnects; forced unhealthy candidate rolls back; agreed budgets pass. | Operator and research owner / M4 |

M0 is a qualification spike; M1 is the local walking skeleton; M2 completes
operations; M3 qualifies artifacts and workflows; M4 is a separately evidenced
live pilot. No calendar deadline or engineering estimate is approved. JPR-024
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
During a five-working-day stage pilot the operator reviews readiness latency,
restart failures, memory and Jupyter regressions daily. A missing mount, exposure,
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
- [External file watching](https://docs.marimo.io/guides/editor_features/watching/):
  external saves, stale cells and optional autorun behavior.
- [Reactivity](https://docs.marimo.io/guides/reactivity/): cell dependencies,
  unique global definitions and mutation limitations.
- [Coding agents](https://docs.marimo.io/guides/generate_with_ai/) and
  [experimental MCP](https://docs.marimo.io/guides/editor_features/mcp/): optional
  runtime inspection; version-specific capability and authentication qualification.

Public run-mode applications, multi-user isolation, AWS/Azure live qualification,
and notebook-to-batch convenience controls remain separate work. Revisit them
only with a named user requirement and an owned acceptance plan.

## 7. Mos Eisley authoring and publication integration

Status: planned; not started. The researcher requests an edit through Mos, which
validates a candidate in isolation and publishes approved native source to the
private research checkout mounted into Jarvis. Jarvis watches that exact saved
file; the researcher explicitly runs stale cells and obtains the asserted result.
The companion [Mos main plan §33](https://github.com/joshuamyers22/mos-eisley/blob/main/docs/mos-eisley-plan.md#33-marimo-notebook-authoring-in-jarvis)
and [delivery plan](https://github.com/joshuamyers22/mos-eisley/blob/main/docs/MARIMO_JARVIS_PROJECT_PLAN.md)
define MJI-001–006. Both plan additions must land for the cross-project references.

### Ownership and necessary Mos changes

Mos's current `pure_python_v1` source validator rejects imports, top-level app
initialization and decorators required by native marimo notebooks. Its Git broker
also rejects ambient ignored/untracked files. A validator-only survey experiment
confirmed the source-policy rejection; this is not merely missing prompt guidance.
Mos owns a separately admitted notebook profile, brief/patch/worker validation,
actual delivered guidance, selected API/subscription route integration, protected
tests, independent implementation review, creator integration decision, spending
and invocation ceilings, and one-use publication/recovery. Existing pure-source
restrictions remain intact. Mos must qualify the new worker rather than reuse
old pure-Python evidence as notebook qualification.

Jarvis owns the pinned runtime, optional editor service, verified durable storage,
host/container path and UID 50000 access, authentication, health, supervision,
release and recovery. The private research project owns notebook source, importable
domain functions, synthetic fixtures and approved results. Editor service delivery
alone does not make Mos capable of authoring the notebook.

### Workspace and execution contract

**Selected GitHub boundary, 2026-12-20:** [ADR 0003](adr/0003-external-research-github-broker.md)
and [JPR-035–039](git-github-broker-plan.md) choose an external research credential
broker. Notebook editing/local Git need no GitHub credential. Publication to GitHub
is a separate exact-content approved operation through a human host client;
no token, agent socket or reusable broker-write session is exposed to kernels or
Mos. The first slice creates a broker-owned branch/commit/draft PR, not transparent
notebook push/pull. JPR-031–034 remain local notebook acceptance; JPR-038 extends
the fixture with GitHub publication. Broker implementation is pending.

- Use native `.py` source under `notebooks/marimo/` in the private research repo,
  separate from Jupyter/Jupytext formats. Do not publish research to Jarvis's
  ignored platform `notebooks/` directory or have production clone the private repo.
- Prefer Mos on the notebook host with explicit access to the declared private
  checkout mounted at `/data/notebooks`. Remote Mos requires a reviewed sync or
  publication step; a local workspace flag supplies no remote filesystem access.
  Verify actual host/container path mapping and UID/GID ownership with save/readback.
  Provider clients and credentials need not be added to Jarvis's shared image.
- Keep candidate source clean in isolated staging; place caches, environments and
  generated artifacts outside that source tree. Agree the publication boundary
  with Mos rather than disabling ambient-file protection to accommodate caches.
  Support explicit new-file ownership and fail on a destination collision.
- Use expected live revision/content hashes at publication, with one writer per
  notebook initially. Intervening browser saves block publication. Never overwrite
  or silently merge uncommitted browser work. Cancellation and lost acknowledgement
  retain known applied identity/uncertainty without automatically repeating writes.
- Serve native notebooks with `marimo edit --watch`, qualifying exact flags in
  JPR-024. External saves should mark cells stale initially; keep execution an
  explicit researcher action. Test browser save/reopen and external reload together.
  Autorun is a separate reviewed setting because reactive cells may perform writes
  or submit jobs. Existing health/readiness probes must never execute user notebooks.
- Ship a known-good native template and concise authoring guidance: valid cell
  structure, unique globals, acyclic dependencies, consistent inputs/returns,
  underscore-local variables and cross-cell mutation limits. Keep shared domain
  functions in importable modules, use existing storage helpers and explicit dates.
- Validate in a pinned Jarvis-compatible worker with the declared research package
  and synthetic local data. Use notebook diagnostics (`marimo check --strict` after
  CLI qualification), protected domain tests and bounded clean headless execution
  with asserted values. HTML export adds a presentation check, not a correctness
  oracle. No cloud credentials/network are needed in the initial worker. Record
  lock/image identity and enforce declared resource/output/time ceilings.

### Additional ordered backlog

All entries are **not started**. Accountable roles require named assignees before
implementation. JPR-024–030 retain their original service-delivery scope; these
rows add agent integration rather than renumbering or completing those milestones.

| ID / dependency | Deliverable | Acceptance evidence | Owner / target |
|---|---|---|---|
| JPR-031 / 024,025; Mos MJI-001 | Publish the synthetic native notebook/shared-transform fixture and pinned runtime contract used by Mos's new profile and worker. | Frozen dependency compatibility; deterministic input checksum/result; notebook checks and clean execution; absent dependencies and wrong results fail. Shared contract includes explicit resource limits and no credential/network requirement. | Runtime maintainer + Mos execution maintainer / local skeleton |
| JPR-032 / 026,029,031; Mos MJI-002,003 | Define private research checkout mapping, clean candidate staging, cache locations, UID/GID access and revision-checked publication; document local-host and explicit remote-sync options. | New-file and existing-cell publication; stale/concurrent browser saves and collisions refused; actual mounted-file readback; wrong permissions, missing mounts and ambient-file contamination fail safely. Mos MJI-004 validates cancellation/uncertainty and both-store no replay. | Workspace maintainer + Mos VCS maintainer / integration |
| JPR-033 / 027,028,032; Mos MJI-004 | Qualify watched browser workflow and the shared MJI-005 acceptance slice. | Mos edits cell plus shared transform; reviewed result reaches exact mounted file; browser reflects source, explicit execution yields asserted table/chart; save/reopen/restart and Jupyter regression pass; reactive reruns do not duplicate side effects. | Both maintainers + research owner / joint fixture |
| JPR-034 / 030,033; Mos MJI-005 | Extend GCP pilot, installed-route evidence, restore and rollback to agent-authored native source. | MJI-006 binds source/lock/worker/service identities, configuration fingerprint, host image and fixture checksum; source survives replacement/restore; rollback restores compatible source/runtime/service configuration; incompatible profile/version refuses. | Release maintainer + operator / joint pilot |

The runtime skeleton and Mos profile spike may proceed independently with one
shared fixture. JPR-033 depends on Mos MJI-004 and closes jointly with MJI-005;
JPR-034 closes jointly with MJI-006. These are paired acceptance gates, not circular
implementation prerequisites. Basic editor delivery need not wait for optional
pairing, MCP, tracking/catalog or notebook-to-batch convenience APIs.

### Joint exit and failure evidence

Use one synthetic dataset, native notebook, shared pure transform and deterministic
table/chart result. Mos must change both source components, validate in clean
staging, review and publish, then show matching source and values in the watched
browser. Negative checks include duplicate globals, cycles, missing dependencies,
failed assertions, stale/concurrent edits, ownership/mount failures, cancellation
and lost publication acknowledgements. A running editor alone does not pass.

Retain source revision/content identity, dependency-lock hash, worker/service image
digests, fixture checksum, bounded execution outcomes and applied publication
status. Pilot evidence adds configuration fingerprint and host-image identity.
Keep private notebook contents/outputs, tokens and credentials out of public
evidence. These synthetic checks establish this functional slice only.

File-based authoring requires no browser automation. Evaluate marimo pairing or
experimental MCP later only if runtime variable/error/UI inspection is required.
Mos then owns a scoped tool adapter and data-egress policy; Jarvis owns endpoint
authentication/access. Qualify tool allowlists, execution limits, version support,
cancellation and recovery separately. Existing generic data-MCP support is not a
marimo adapter, and current documentation is not proof of installed compatibility.

Planning verification is limited to consistent ownership, milestone dependencies,
links/anchors and documentation diff checks. No runtime or cloud acceptance is
claimed by this plan update. Next action: assign owners, freeze JPR-024/MJI-001,
and implement the shared synthetic runtime/profile skeleton.
