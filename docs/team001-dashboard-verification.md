# TEAM-001: exact dashboard references and native viewer handoff

Integration update 2027-01-02: merged current main's bounded registry/deadline
controls while retaining exact release pins and per-session runtime paths. The
candidate launcher used that new path but the probe still requested the retired
`/candidate/dashboard/` route, so candidates waited until lease expiry. The probe
now derives the exact session path with the same helper, retains anonymous denial
and authenticated readiness checks, and rechecks native authority after execution.
The route/authority regression subset passed 11 checks; merged dashboard/project
native suites passed 357 with four explicit fixture skips. Foundation/project and
registry merge checks passed 57. Hosted Linux/browser checks must rerun before
merge; this correction does not widen routes, credentials or egress.

Status: locally implemented and verified; base `8f07233` / PR #197.
Guide: production-project-template `c5b331b`, its brief/threat/verification templates.
Implementation: Codex at Josh's request. Source review and deployed qualification
remain separate from local synthetic verification.

## Outcome and invariants

Find an authorized active dashboard, inspect its exact release/deployment and
recorded viewer state, then open the existing run-mode viewer. Reuse current
native dashboard user/group grants, reviewer validity and approved data disclosure.
Project membership supplies no dashboard or underlying data permission.

- Discover only currently authorized active releases when dashboards are enabled.
  Bind reference versions to immutable release identity/digest and deployment
  generation. No latest-release substitution after a stale reference is opened.
- Recheck project, individual, viewer/group and data-disclosure authority during
  discovery/inspection/handoff and in the existing viewer. An inactive, revoked,
  recovery-blocked, missing or changed target remains unavailable.
- Keep native viewer startup/admission/readiness controls. Reads perform no
  publish/grant/start mutation. Existing explicit viewer POST starts the backend.
- Carry exact release pins across native GET/POST and startup. Use a native
  session-specific runtime prefix so HTML/assets/API/WebSocket requests from an
  old viewer cannot be routed into a replacement session under a different release.
- Return bounded authorized metadata/disclosure, no source, credentials, synthetic
  account names or private session identifiers in project discovery.
- Retain existing backend route/origin/token defenses and native authority checks
  for every request/socket event. The session prefix supplies context, not access.
- No paid workload, new service, native policy weakening or production deployment.

## Blocking rubric and verification budget

| Dimension | Required evidence |
|---|---|
| Journey | Native approved release and user/group audiences; hub search/detail and exact existing-viewer handoff; positive session-prefixed run-mode routing |
| Authority | PostgreSQL 16/17 user/group removal, reviewer/identity/data-binding/disclosure change, source grant revoke, project revocation, disabled feature and unavailable authority |
| Integrity | Wrong release/digest/generation, republish/rollback/recovery block, payload/source corruption, replacement-session paths and revocation during startup |
| Web/client | Auth/scope, fixed credential-free URLs, request limits/escaping/private headers, pin preservation, runtime HTTP/WebSocket route isolation and CLI response validation |
| Regression/operations | Existing project/dashboard/viewer/runtime suites, types/lint/contracts/package checks and documented qualification/rollback requirements |

Three evidence-changing verification passes or one engineering day; bounded
task-owned synthetic PostgreSQL fixtures and existing local runtime/browser tools.
Stop on unresolved authority/disclosure/version isolation or cleanup failures.
Do not declare deployed qualification from local fixtures. Rollback disables the
project feature/restores the prior qualified matched Hub/runtime artifact; retain
native releases and grants. This extension requires matched controller/runtime
source for session-specific viewer routing.

## Follow-on work and evidence

After this milestone, continue with existing authorized shared notebooks and
retained research source commits (as selected by the user), installed setup
context, broader run history/cross-Hub discovery, then deployed login/proxy and
backup/restore qualification on the existing nonproduction Hub whose URL/access
the user will provide.

## Verification results — 2027-01-01

- PostgreSQL 16: project and native dashboard registry/Hub/reopening/boundary/
  launcher suites: **212 passed, 1 skipped** (the explicit report-browser replay).
- PostgreSQL 16 and 17 final focused dashboard adapter/HTTP/client/exact-routing/
  reopening suites: **106 passed on each**. PostgreSQL 17 native registry/exact
  adapter/routing pass: **32 passed**.
- Explicit local installed Marimo 0.26.1 and Chromium replay: **1 passed**.
  Authenticated run-mode widget recomputation used the session-specific asset,
  HTTP API and WebSocket paths; a different session path returned 404; no editor
  rendered. This is a local backend/frontend check, not deployed proxy acceptance.
- Ruff passed; mypy passed for **165 source files**; frozen/offline wheel build
  passed; generated project OpenAPI 1.3.0 matches its model/route contract.
- Actual native HTTP handlers were exercised with synthetic authentication,
  independently granted and denied users, native current-group checks and copied
  link denial after revoke. CLI rejects substituted object/release/version/pin/
  origin responses. Startup and ready-page checks preserve the validated session
  URL even if a replacement appears during the final asynchronous release check.

Commands: set `JARVIS_TEST_POSTGRES_PORT` to the task-owned loopback PostgreSQL
service and run the tests under `tests/test_projects`, plus dashboard registry,
Hub, reopening, exact-routing, boundary and launcher suites. Opt in to the local
browser replay with `JARVIS_TEST_PROJECT_DASHBOARD_BROWSER=1` and run
`tests/test_projects/test_dashboard_browser.py`. Existing Linux/native runtime
and supported-client harnesses retain their separate deployment requirements.

No owner migration, grants, production service or cloud resources changed.
Both task-owned PostgreSQL containers are removed after verification. Source
review and operations/data-owner acceptance remain outstanding. Before rollout,
build matched Hub/runtime artifacts from this source; qualify native login,
cross-origin proxy/OAuth, GET/POST pins, widget/socket traffic, replacement and
revocation on the selected staging Hub. Restore its complete native authority
in isolation and reconcile current grants before enabling restored discovery.
TEAM-001 is still in progress; these checks do not close its operating gates.
