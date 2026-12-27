# Jarvis: next completion work

> Historical snapshot from 2026-12-24, retained for its evidence and prioritization
> rationale. Its queue, implementation gaps and recommended next tasks describe
> that date. For current completion status and remaining work, use
> [the production plan](../PRODUCTION_PLAN.md),
> [the research delivery plan](required-research-delivery-plan.md) and
> [the provider matrix](provider-capabilities.md).

Surveyed 2026-12-24 against upstream main
`888ce4be89e7e6dac5618ad6c3e1338162bf223c` and the open pull requests.
This is a prioritization and evidence review, not a new deployment acceptance.

The next closeout is review and integration of **P7.3 acceptance PR #131**.
The next bounded feature implementation is **JPR-024, followed by JPR-025**:
qualify Marimo and prove a deterministic notebook in the shared locked runtime.
The next provider implementation is **P7.4, Azure job-service/runtime parity**.
These are separate workstreams; finishing every provider is not a prerequisite
for starting GCP research work. Begin the P10 support/dependency feasibility work
alongside them, before new controller features increase the portability debt.

## Basis and limits

Compared [PLAN](../PLAN.md), [PRODUCTION_PLAN](../PRODUCTION_PLAN.md), the
[provider matrix](provider-capabilities.md), the research/Marimo/IDE/cross-platform
delivery plans, implementation entry points, representative tests, and GitHub
PR/check/settings metadata. The production-project-template guidance used was:

- `templates/PROJECT_BRIEF.md`: measurable journey, constraints, owner and evidence;
- `docs/PRODUCTION_BLUEPRINT.md`: deliver a small end-to-end skeleton and verify
  failures and recovery;
- `templates/IMPROVEMENT_PLAN.md`: ordered slices with acceptance and ownership;
- `checklists/RELEASE_READINESS.md` and
  `standards/PRODUCTION_REPOSITORY_STANDARD.md`: distinguish implemented controls
  from enforced settings and exercised operational acceptance.

The template was read from the local `production-project-template` checkout,
including its existing working edits. It is guidance, not evidence that Jarvis
passes a gate. No private operating ledger or live cloud resource was inspected;
native results below are attributed to retained documentation or the PR author.
No runtime suite, image build, notification, paid workload or cloud apply ran in
this survey. Documentation verification is recorded at the end.

The original `jarvis` checkout was based on `4fa50df` with six modified files.
Its changes are preserved verbatim in commit
[`a4bbd22`](https://github.com/qtrpartners/jarvis/commit/a4bbd22) on
`archive/jarvis-local-edits-20261224`. Its older M8–M13 draft is historical input;
it must not replace current main. The current
[IDE reconciliation](ide-integration-project-plan.md) already maps the useful
requirements and identifies conflicting vendor-ingestion assumptions. The
proprietary-license changes in that snapshot are already present on current main.

## What is actually complete

| Area | Evidence-backed state | Remaining boundary |
|---|---|---|
| Build, infrastructure and GCP release foundations | Extensive implementation plus scoped native staging, production promotion and rollback receipts | Those receipts do not establish acceptance of every later runtime change or full production readiness. |
| P5 data and research | P5.1–P5.8 are recorded as complete locally; database plugins, publication contracts, admission, governed analysis and research lifecycle exist | Approved real source/model, live workload/research qualification, representative capacity and the 30-day proving gate remain. |
| P6 operations | SLO, metric, dashboard, canary, runbook, drill and cadence implementations exist; provider matrix records bounded GCP live coverage | Accepted backup coverage, whole-cloud fault qualification, critical paging and the 30-day operating review remain. Respect existing paging deferral. |
| AWS P7.1/P7.2 | Local worker contracts and bounded synthetic native staging acceptance are recorded | Production maturity, real-market inputs and expanded research remain separate. |
| AWS P7.3 | Main says native qualification pending; [PR #131](https://github.com/qtrpartners/jarvis/pull/131) reports all 18 bounded native gates accepted, with passing head checks | Review/integrate the acceptance record; verify the referenced private evidence through its existing review process. This survey did not independently verify its 38 evidence hashes. |
| Azure P7.4/P7.5 | Experimental implementation with ACI dispatch | Container Apps Jobs migration or an explicitly evidenced ACI decision, live roots/private networking/admission, native contracts, operations, release and recovery. |
| P8 research expansion | Required and planned; existing P5.8 work is credited | Marimo, MLflow/OpenLineage, locked profiles/accelerator, expanded governance/report/cache/retention, per-user isolation, collaboration and integrated provider acceptance. |
| P9 desktop/browser IDEs | Required and planned | Environment/workspace and shared-run contracts, desktop clients, remote lifecycle, browser gateway, production inspection and provider acceptance. |
| P10 macOS/Windows/Linux | Required and planned; merged into main on this survey date | Exact support matrix, isolated host CLI, portability, architecture/filesystem tests, native CI and release lifecycle acceptance. |

Source inspection supports the distinction between planned and implemented:
`ctl/main.py` registers configuration, run and research operations but no `env`
or `ide` group; `pyproject.toml` has Jupyter/Jupytext but no Marimo, MLflow,
OpenLineage or JupyterHub dependency. Marimo has no entrypoint/service delivery.
`ctl/commands/run.py` and `ctl/research/backends.py` call POSIX-only UID/GID APIs,
and `ctl/commands/build.py` defaults to `linux/amd64`. These are concrete P8–P10
gaps, not reasons to rebuild the already working research harness.

## Ordered next actions

Owners below are the roles defined in the plans, not invented named assignees.
Assign an accountable person before implementation or acceptance starts.

| Order | Work item and owner | Smallest useful action | Completion evidence |
|---:|---|---|---|
| 1 | P7.3 closeout — platform/operator and acceptance owner | Review PR #131 at its exact head and reconcile main's P7.3/provider status with the accepted synthetic scope. Refresh any overview that still describes native qualification as entirely pending. | Reviewed private evidence references, passing exact revision/resulting-main checks, consistent public status, preserved experimental maturity and explicit production/EFS/paging limits. Do not repeat paid native drills just to fix documentation. |
| 2 | Production readiness reconciliation — platform/repository owner | Replace stale P0 status with current evidence and create one current release-readiness record mapping all outstanding gates to owners and dates. | Current source/CI/host settings distinguished from historical receipts; no pending item disappears solely because implementation exists. |
| 3 | JPR-024 / REX-001 — platform/runtime | Qualify a released Marimo version with Python 3.12, locked Airflow and all provider extras; record ADR 0002 for authentication, HTTP/WebSocket readiness, limits and image budget. | Resolver-produced candidate lock; installed CLI/authentication behavior verified; unresolved authentication blocks the service. Recheck current upstream contracts during implementation. |
| 4 | JPR-025, then JPR-026–030 — runtime, research and operations | First add role dispatch and one synthetic native notebook sharing a pure function with the Jupyter fixture. Then deliver configuration/storage, health/supervision, CI, documentation and staged recovery. | Frozen provider installs, bounded headless execution with explicit numeric assertions, signal/exit handling, then authenticated browser save/reopen and saved-source replacement/rollback evidence. A local skeleton does not close the pilot. |
| 5 | XPL-001/002 feasibility, then XPL-003–005 — platform/developer experience | Pin the required host/CPU/shell combinations and decide host-controller versus Linux-runtime packaging. Probe Windows import/install and arm64 dependency feasibility before adding more CLI behavior. | Documented support contract and budgets; frozen host install without runtime-only Airflow dependencies; planned tests for UID/GID, quoting, paths, permissions and mounts. Missing OS/GUI runners remain untested cells. |
| 6 | P7.4, then P7.5 — provider/platform | Design Azure Container Apps Jobs dispatch and explicit environment/admission foundations using the same existing worker contracts. | Native success/failure/retry/timeout, all resource classes, exact digests, allow/deny, durable output/logs and accounting; then release/rollback/restore/operations receipts. Offline SDK tests do not promote maturity. |
| 7 | P8/P9 shared foundations — research/data/workspace | Start REX-002 tracking/catalog/lineage from existing manifests; implement IDE-001/002 around existing configuration/run contracts. Design REX-006/IDE-004 identity/storage provisioning once. | Recoverable tracking and bounded lineage-outage behavior; one durable run identity across clients; tested environment isolation. Qualify per-user isolation before collaboration and browser workspace exposure. |

Orders 3–6 can overlap under the plan's dependency rules. Order 1 is the smallest
current closeout; order 3 is the recommended next feature ticket. Start with its
qualification spike instead of installing several research services at once.
Keep MLflow/OpenLineage, tenancy, IDEs and OS qualification as separately
reviewable milestones with their own acceptance records.

## Production blockers and elapsed-time gates

These cannot be closed by another documentation or feature commit:

- Obtain source/data/risk-owner approval for the actual database dataset, historical
  publications, correction/calendar semantics and model. Run the changed database
  feed and derived workflow in the approved environment. The December 20 heartbeat
  release does not qualify the later database-consumer implementation.
- Complete the P5 scheduled real database-to-derived workflow for 30 days and the
  P6 30-day operating review with complete denominators and visible unknowns.
  The policy/calendar is not a completed review. Record the actual start window;
  do not backdate it to the first infrastructure deployment.
- Accept backup coverage and full-service recovery/incident responsibilities.
  Scoped synthetic SQL/object/state/notebook restores are useful evidence, but
  are not a blanket production-scale recovery claim.
- Preserve the user's existing paging and AWS MFA/real-source deferrals. Track
  critical delivery/acknowledgement and applicable MFA as open acceptance gates;
  do not enable notifications or expand cloud spending as part of this survey.
- Independently qualify each provider for the expanded P8/P9 contract and every
  required P10 host/architecture cell. One successful GCP/Linux workflow cannot
  establish AWS, Azure or native Windows support.

## Template comparison: concrete gaps

| Finding | Evidence | Recommended disposition |
|---|---|---|
| P0 status is stale | P0.5 still says MIT and P0.6 says personal ownership; current license is proprietary and `origin` is `qtrpartners/jarvis`. P0.2/P0.4 retain September CI-pending text despite successful current main CI. | Reconcile each row individually. Organization ownership alone does not establish team/access audit or enforced reviews. |
| Main has no enforced PR/check gate | On 2026-12-24 GitHub returned an empty repository ruleset list and `Branch not protected` for main's legacy protection. All merge methods are enabled and automatic branch deletion is off. | Repository owner should select/enforce the intended PR/check/review policy, approved merge method and cleanup policy; document any solo-owner exception. No settings were changed. |
| Native secret controls are disabled | GitHub metadata reports secret scanning and push protection disabled; Dependabot security updates enabled. | Enable supported controls or record an owned availability exception and compensating checks. Committed scanner configuration does not prove host enforcement. |
| No unified local quality command | `Makefile` has separate lint/test/build targets and no `make check`; CI additionally covers database, AWS, Terraform, host and provider-image contracts. | Define/document one applicable local gate with explicit infrastructure/container prerequisites and CI-only coverage. Avoid a command that silently skips unavailable prerequisites. |
| Continuity and release evidence are scattered | No root `AGENTS.md`, `PROJECT_MEMORY.md`, or maintained `checklists/RELEASE_READINESS.md` in the surveyed upstream tree; operational and release docs provide much of the substance. | Add a compact evidence index and release checklist referencing existing contracts. Preserve existing runbooks and user metadata restrictions; do not copy private logs or operational payloads into memory. |
| New phases have role owners but unresolved assignees and platform decisions | P8–P10 explicitly remain planned; Marimo ADR 0002, browser engine/identity/session decisions, profile/accelerator and OS/tool matrices are not delivered. | Assign people, bound the spikes and keep decision deadlines tied to dependent tickets. Do not treat proposed command examples as available commands. |

The repository has substantial architecture, security, recovery and operational
documentation already. Apply the template by linking and reconciling that
evidence, not by replacing it with a second generic framework.

## Current GitHub queue and effort

- [PR #131](https://github.com/qtrpartners/jarvis/pull/131): acceptance closeout;
  mergeable and all 11 reported checks successful when surveyed. No approval
  decision was reported. Passing checks do not substitute for acceptance review.
- [PR #115](https://github.com/qtrpartners/jarvis/pull/115): sqlparse patch bump;
  reported checks successful. Review the dependency update through the normal gate.
- [PR #114](https://github.com/qtrpartners/jarvis/pull/114): Airflow 3.4 update;
  lint/test failed and image tests skipped. Keep it out of the accepted runtime
  until the failure and compatibility are resolved.
- No open GitHub issues were returned. The plan IDs remain the actual backlog;
  create focused issues when assigning execution rather than assuming they exist.

The plan's existing remaining-work estimate is 1,090–1,870 engineering hours,
or roughly 1,300–2,300 with its integration allowance. This survey does not
re-estimate those figures: P7.3 progress and unresolved feasibility choices make
a refreshed bottom-up estimate appropriate. The required 30-day observation
window adds elapsed time that cannot be compressed into feature implementation.

## Verification and handoff

The surveyed main revision's
[CI run 51619849984](https://github.com/qtrpartners/jarvis/actions/runs/51619849984)
reported success. PR/check/issue metadata and repository settings were read
directly from GitHub. Code and representative tests were inspected to verify
feature boundaries; their execution was not repeated for this documentation-only
change. New local documentation links and whitespace were checked before commit.

Next smallest execution task: assign JPR-024 and produce the Marimo
qualification/ADR decision with a candidate resolver lock. Keep P7.3 integration
and the owned production acceptance ledger as explicit closeout work.
