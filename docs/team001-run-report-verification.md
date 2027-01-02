# TEAM-001: completed runs and exact reviewed reports

This record covers the run/report milestone. Subsequent owned-workspace delivery
and its evidence are in [the workspace record](team001-workspace-verification.md).

Status: extension implemented and locally verified; TEAM-001 remains in progress.
Base: first-slice commit `d3c6b4e` / PR #194, still a separate review dependency.
Implementer: Codex at Josh's request. Guide: production-project-template `c5b331b`,
its project brief, threat model and verification-loop templates. Source review
remains through the repository PR; production acceptance remains with its owners.

## Outcome and scope

A registered researcher finds a completed research run through a retained
published report, opens the exact run/report references and views the immutable
HTML/PDF with current project and native publication permissions checked again.
Reuse the existing individually authenticated Hub and publication database.
Published report bundles already retain the completed run manifest; this slice
does not introduce a second run history or register arbitrary filesystem/URL data.
Runs without an accessible published report remain outside this adapter.

Dataset and personal checkpoint discovery remain supported. Workspace, dashboard,
document/repository adapters, installed setup-context integration, deployed
login/proxy checks and operational backup/restore qualification remain planned.

## Invariants and threat boundaries

- Hub identity and current project membership select the actor. Query parameters
  cannot choose another user's credentials, environment, publication or origin.
- Use the individual's existing governance credential reference and native
  PublicationStore/RLS for search and open. Project membership supplies no
  publication capability, dataset disclosure right or operator privilege.
- Resolve only that authority credential, off the Hub event loop, without a
  credential/permission cache, files, logs or source-database connections.
- Versions bind the immutable publication bundle. A run reference identifies the
  completed manifest inside that exact bundle; never substitute the latest report.
- Search returns bounded authorized metadata, not metrics, source, endpoints or
  report bytes. Denied/absent/stale/expired/purged objects share unavailability.
- Opening bytes verifies the native bundle and artifact hashes and source closure,
  then rechecks native read permission and current project access before delivery.
- Treat report HTML as untrusted active content: sandbox it with scripts, network,
  forms and same-origin authority blocked; private responses are never cached.
- Existing read grants do not authorize new mutations, deployments, paid workloads
  or changes to native publication/security policy.

## Blocking verification rubric and budget

| Dimension | Required evidence |
|---|---|
| Working journey | Real synthetic execution, reviewed publication, run search, related exact report link, byte-identical HTML/PDF through authenticated HTTP and CLI links |
| Authority | PostgreSQL 16/17: distinct identities, project membership, native capabilities/input disclosure, revocation between search/open and during content verification, disabled identity, foreign scope and backend outage |
| Integrity | Exact bundle/version, incomplete/invalid manifest, hash/source corruption, expiry/purge, duplicate run/report versions, bounded search and no hidden titles/counts |
| Web/client | Auth/scopes, encoded inputs, sandbox/CSP/cache headers on content and errors, no credential URLs, shared bounded off-loop admission and schema consistency |
| Regression/operations | Existing project/workspace/publication tests, lint/types, package/CLI checks, documented credential prerequisites, rollback and remaining rollout gates |

At most three evidence-changing verification passes or one engineering day using
task-owned local synthetic PostgreSQL containers and existing CI. Stop on an
unresolved privilege/disclosure/integrity finding, cleanup failure or exhausted
budget; report the blocker without weakening native policy or production gates.

Rollback restores the prior qualified runtime or disables `project_hub`. No native
schema/grant mutation is required by this extension. Existing publication and
registry backup/restore boundaries remain authoritative.

## Evidence and remaining qualification

Verification on 2027-01-01 used Python 3.12.14, the frozen dev/GCP/workspace extras,
separate task-owned PostgreSQL 16/17 containers and disposable synthetic databases.
Playwright 1.58.0 and cached Chromium were used for the opt-in browser replay.

| Gate | Result |
|---|---|
| PostgreSQL 16: projects + workspaces + publications | 170 passed: 62 project, 70 workspace and 38 publication checks |
| PostgreSQL 17: projects + native publication regression | 67 passed: 62 project and 5 existing native publication checks |
| Chromium report replay | 1 passed: real reviewed HTML is visible, inline report styles work, approved-but-active test HTML cannot execute scripts/read cookies or deliver network requests to the receiving probe |
| Static/source | Ruff passed; mypy passed across 162 source files; toolchain and diff checks passed |
| Contract/package/client | Generated OpenAPI 1.1.0 matches its artifact; installed CLI schema matches; offline wheel builds and contains the exact publication adapter; CLI authorization/link tests pass |

The three passes added distinct evidence: native real-run/reviewed-publication
authority and integrity, HTTP/CLI plus both database regression matrices, then
browser isolation and package/source review. A browser instrumentation correction
measures actual delivery at the receiving HTTP server: request-attempt events
also include CSP-blocked requests and cannot establish network delivery.
No runtime policy or assertion was weakened to obtain the passing result.

Tests exercise explicit publication capability grant/revoke, source disclosure
changes, project revocation during verification, corrupted artifacts/source and
incomplete manifests, expiry/purge, distinct report versions for one completed run,
exact lookup beyond the search window, SQL-role/secret binding and unavailable
native authority. Both API and browser routes return byte-identical native report
artifacts. HTTP tests inject the authentication result into actual Hub handlers;
the publication service and row security use real individual PostgreSQL roles.

The browser replay is explicitly opt-in, with the existing qualification extra
and cached/approved browser installation:

```bash
JARVIS_TEST_PROJECT_REPORT_BROWSER=1 JARVIS_TEST_POSTGRES_PORT=LOCAL_TEST_PORT \
  .venv/bin/python -m pytest -q tests/test_projects/test_report_browser.py
```

The regular PostgreSQL 16/17 workspace-authority CI jobs already include the new
project tests. Browser replay stays outside their default dependency/runtime
requirements. This work ran relevant regression suites, not the complete repository
suite. Full hosted CI and source review remain additional gates.

TEAM-001 remains in progress. Runs without an accessible retained published report,
workspace/dashboard/document/repository references, cross-Hub and installed setup
integration remain later work. Deployed login/proxy behavior, the supported browser
and PDF client matrix, native secret-provider behavior and operational restore
reconciliation still need their accountable rollout qualification. This work
performed no paid workload or production deployment; local synthetic authentication
is not deployed login acceptance.
