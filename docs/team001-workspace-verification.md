# TEAM-001: workspace discovery and guarded notebook handoff

Status: workspace extension implemented and locally verified; TEAM-001 in progress.
Base: `0e5ff7c` / PR #196, on foundation #194; both are separate review dependencies.
Implementer: Codex at Josh's request. Guide: production-project-template `c5b331b`,
its brief, threat model and verification-loop templates. Source review remains
through the repository PR; deployed acceptance remains with accountable owners.

## Outcome, scope and invariants

An individually authenticated researcher finds their native managed workspace
in the project hub, sees recorded session state and latest checkpoint availability,
and opens the existing owned notebook entrypoint. Discovery, inspection and
handoff recheck native workspace identity and project membership.

- Scope is the existing one private managed workspace per registered user/Hub.
  Project membership, operator roles and source-sharing grants do not confer
  another person's private workspace or kernel access.
- Native workspace/session/checkpoint authorities remain the source of truth.
  The reference version binds approved identity/policy, not mutable session state.
  State/checkpoint metadata refreshes without silently selecting another identity.
- Latest means the newest native checkpoint record. If its payload is unavailable,
  report that explicitly instead of presenting an older checkpoint as latest.
- Read paths create no sessions, change no lifecycle state and recover no files.
  Explicit opening hands off to the existing credential-free Hub notebook route;
  that route retains native authentication, admission, readiness and recovery rules.
- Preserve production editor restrictions. An expired active session or one still
  using an older policy is unavailable until native reconciliation; do not claim
  process health from recorded state.
- Return bounded own-user metadata without container/attempt IDs, paths, credentials,
  source contents or foreign checkpoint details. Missing/denied/stale targets share
  unavailability. Native outages fail closed, with no stale authorization cache.
- Run database work through the existing bounded off-loop workers. No new schema,
  controller privileges, services, policy mutations or paid deployment are required.

## Blocking rubric and budget

| Dimension | Required evidence |
|---|---|
| Working journey | Real PostgreSQL own-workspace search, running/stopped metadata, latest checkpoint and exact notebook handoff through actual Hub HTTP handlers and portable CLI |
| Authority | Distinct users, peer/copied links, project/workspace/identity/controller revocation, issuer/scope drift, revoked grants between discovery/open and during handoff |
| Integrity/state | Stable approved-binding versions, current session transitions, policy/binding drift, latest/purged/missing checkpoint, native scope, expired active sessions and production read-only behavior |
| Web/input | Encoded/bad IDs and versions, no actor override/open redirect/token URL, escaped metadata, private headers and safe errors; reads do not spawn or restore |
| Regression/operations | Both PostgreSQL 16/17 project suites, relevant workspace/startup/publication regressions, lint/types, generated schema and wheel/CLI checks; documented limits and rollback |

At most three evidence-changing verification passes or one engineering day, using
only task-owned synthetic PostgreSQL fixtures and existing CI. Stop on unresolved
authority/disclosure/integrity findings, cleanup failure or exhausted budget;
report the blocker without weakening native controls or acceptance gates.

Rollback restores the prior qualified runtime or disables `project_hub`; retain
native workspace, checkpoint and project records. Deployment, browser/provider
login/proxy and operational restore qualification remain separate gates.

## Evidence and remaining work

Verification on 2027-01-01 used Python 3.12.14, frozen dev/GCP/workspace extras,
separate task-owned PostgreSQL 16/17 containers and disposable synthetic databases.

| Gate | Result |
|---|---|
| Initial broad PostgreSQL 16 regression | 280 passed, 1 optional browser-module skip: 97 project, 70 workspace, 38 publication and 75 installed startup/notebook-client checks |
| Initial broad PostgreSQL 17 regression | 167 passed, 1 optional browser-module skip: 97 project and 70 workspace checks |
| Final workspace/HTTP/client/project checks after the stale-session-policy correction | 77 passed on PostgreSQL 16; 77 passed on PostgreSQL 17 |
| Static/source | Ruff and mypy passed, 163 source files; toolchain and diff checks passed |
| Contract/package | Generated and installed CLI contract 1.2.0 match; offline wheel builds and contains the exact final workspace adapter |

The three passes added native state/permission evidence, actual HTTP/client and
database regression matrices, then final integrity/source review. The last pass
found that an active session could still name an older policy after controlled
owner-side policy-assignment drift. It now becomes unavailable until native
reconciliation, even when the new approved workspace reference is current. The
native fault replay verifies the block and subsequent stopped-session handoff;
it adds no policy-assignment API and does not relax immutable owner provisioning.
Both final focused suites passed after this correction. Unchanged publication,
workspace and installed-startup code was covered by the broader runs above.

Native tests cover never-started and active/terminal states, live metadata under
a stable binding version, a retained/latest/purged checkpoint without fallback,
peer access denial despite project/operator/source-share rights, revocation after
discovery and during projection, binding/policy version changes, expired sessions,
production editor denial, unavailable publication credentials and large-memory
resource representation. The HTTP journey uses actual Hub handlers and real
PostgreSQL service calls, with only the authenticated user/scopes injected. It
verifies current metadata, checkpoint links, guarded JSON/browser handoff, fixed
owned notebook Location, no lifecycle writes, private headers and denied/stale
or expired copied links. It does not start a native kernel or qualify deployed
Hub login/proxy behavior.

The CLI checks identity/project/version, allowed context and the fixed native
entrypoint before opening a credential-free guarded project URL. Tests reject
external/peer/token-bearing destinations and mismatched response metadata.
The browser then rechecks authority independently before notebook redirection.

Existing PostgreSQL 16/17 workspace-authority CI jobs already include these project
tests. Hosted CI and source review remain additional gates. This work ran the
relevant regression suites, not the complete repository suite, and performed no
paid workload or production deployment.

TEAM-001 remains in progress. Next priorities are dashboard releases;
document/repository references; installed setup context; broader run history and
cross-Hub discovery; then deployed login/proxy, supported-client and backup/restore
qualification. Native recorded state is not proof of live process health or
successful source recovery; those controls remain with the existing managed
workspace and its operating acceptance.
