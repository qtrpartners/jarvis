# TEAM-001 first slice: project registry and native-reference hub

This record covers the original foundation. Subsequent run/report delivery and
its evidence are recorded in [the extension record](team001-run-report-verification.md).

Status: first slice implemented and locally verified; TEAM-001 in progress.
Implementation baseline: main `56a9c10`; implementer: Codex at Josh's request.
Source review is through the repository PR; production acceptance stays with the
accountable platform, identity/data and operations owners.
Authority: P11 / TEAM-001 in the [team delivery plan](team-research-project-plan.md).
Guide: production-project-template `c5b331b`, specifically its project brief,
threat model, verification-loop and release-readiness templates. This record
contains requirements and verification evidence, not private reasoning or raw logs.

## Objective and bounded scope

An authenticated researcher discovers their registered project, opens its hub
page, searches authorized dataset/checkpoint references and inspects an exact
reference version. Project metadata is persisted under owner control; visibility
uses the existing native workspace/research identity plus explicit project grants.
Use the existing Hub, PostgreSQL and installed controller; add no service,
identity provider, model integration or search platform.

This first slice serves each Hub's existing project/environment scope. Dataset
references bind registered mappings and the current native governance Rule,
including approval revision, classification/purpose and full-mapping query grants. Checkpoint
references are the current user's retained immutable source, never a peer home.
Metadata discovery does not claim the underlying database endpoint is reachable
or grant a data query/download. Broader run/report/dashboard/repository adapters,
cross-Hub project aggregation, editing/membership self-service, lifecycle records
and agent tools remain later TEAM work. No study record is required.

## Invariants and threat model

- The existing Hub authenticates the human; user/project identifiers in URLs or
  query arguments cannot select another actor or environment.
- Project visibility does not supply dataset/checkpoint access. Recheck current
  native permissions on search and exact-version open; no permission cache.
- Denied titles, snippets, counts and existence do not enter results. Missing,
  changed and denied references return the same unavailable response rather than
  silently selecting a newer object/version.
- Only the reviewed schema owner provisions metadata/grants. Runtime controllers
  get selected functions, no project-table mutation/DDL, owner membership or
  credential material. Existing controller trust remains explicit.
- Search metadata is data: bound request/result sizes, parameterize SQL, escape
  HTML and generate only fixed internal links. Serve no active user HTML or scripts.
- Database work runs off the shared Hub event loop with bounded concurrent work;
  connections live/close in their owning worker. Failure/overload stays explicit.
- The feature is opt-in and source-only here. No paid resources, production
  deployment, live user data or changes to branch/release protections.

## Blocking rubric

| Dimension | Pass threshold / evidence |
|---|---|
| Working user journey | Owner registers a project, native users with distinct grants list/open/search it through typed API and browser page; installed CLI uses the same API |
| Native authority | Real PostgreSQL 16/17 tests deny project/object/actor/controller/grant drift, stale versions, cross-user scope and runtime writes; revoke is effective on the next request |
| Integrity/concurrency | Expected-version owner edits reject stale changes; project events accompany changes; native references are rebuilt from authoritative records, not client metadata |
| Web/input handling | Auth/scope denial, safe errors, size/limit validation, XSS/URL payloads, cache headers and bounded worker admission are tested |
| Operability | Additive owner migration, disabled-by-default configuration, schema/CLI docs, compatible old Hub behavior and rollback/restore procedure; project/source versions appear in responses |
| Regression | Focused tests, relevant existing workspace/dashboard/client tests, lint/types, API schema consistency and full applicable suite pass |

## Verification budget and stop conditions

At most three evidence-changing correction passes or one engineering day for
this bounded slice, using local synthetic PostgreSQL containers and existing CI.
Stop on any privilege/disclosure/source-loss issue, unresolved cleanup or rubric
failure; do not weaken a test or declare production acceptance. Source integration
and production rollout retain existing accountable owner/release approvals.

Rollback disables the Hub feature flag and reinstalls the prior qualified wheel/
image. Keep project records/grants/events for forward recovery; do not drop native
workspace/publication authorities. Before production enablement, an operator must
qualify backup/restore of the added registry and actual Hub/proxy/client behavior.

## Evidence and remaining work

Local verification used Python 3.12.14 and `uv sync --frozen --extra dev --extra
workspace --extra gcp --offline --no-install-package ray`, with separate task-owned
PostgreSQL 16 and 17 containers, synthetic users and disposable databases.

| Check | Result |
|---|---|
| Final project suite, PostgreSQL 16 | 38 passed; executed with the affected dashboard regression below, 39 total passed |
| Final project suite, PostgreSQL 17 | 38 passed |
| Workspace, collaboration, dashboard and host startup/notebook regressions, PostgreSQL 16 | 430 passed, 1 native-mode skip and 1 dashboard fixture setup error in the initial combined run; the affected case passed on targeted rerun |
| Source lint and types | `ruff check .` passed; `mypy jobs ctl` passed, 161 source files. A clean-cache type run also passed after installing the full extras. |
| Contract and packaging | Published API and Hub schemas match generators; project example validates; installed `ctl projects schema` matches the artifact; offline wheel build succeeds and includes the exact migration and CLI/Hub modules |
| Repository checks | `git diff --check` and `scripts/toolchain.py --check` passed |

Three verification passes covered native authority/integrity, HTTP/CLI behavior,
and final source/packaging/regressions. Native verification established that
mapping revisions and owner approval revisions are separate concepts: exact
dataset references now bind the mapping hash and strict native Rule digest.
Metadata revisions and member targets/states are retained in owner-only audit
events. HTTP tests inject only a synthetic authentication result into the actual
handlers; the working native journey uses real PostgreSQL service calls. They
exercise scope denial, actor binding, successful list/search/open, stale versions,
escaping, private cache headers and off-loop cancellation/admission behavior.

The initial broad regression setup error was `QueryError` while the existing
dashboard `test_fallback_recognizes_viewer_without_live_grant_or_session` fixture
prepared its synthetic research run. That case passed in isolation alongside all
38 final project tests; no existing product behavior or assertion was changed.
The full repository suite was not run locally; hosted CI remains additional
evidence. New tests are included in the existing PostgreSQL 16/17 workspace
authority CI jobs without changing check names or protections.

TEAM-001 remains in progress. Remaining work includes other native adapters,
cross-Hub aggregation, installed setup-context integration and supported
browser/provider rollout. Actual deployed login/proxy behavior, operational
backup/restore reconciliation and accountable source/data/operations acceptance
are still required before production enablement. No paid workload or deployment
was performed. Local synthetic tests are not a production acceptance record.
