# TEAM-001: installed context and cross-Hub discovery

Status: locally implemented and verified; base document/source extension `e438cf5` / PR #199.
Guide: production-project-template `c5b331b` brief/threat/verification loop.

Use installed `jarvis setup` targets and their origin/project/environment-bound
saved logins for project CLI reads. Select only remote approved targets, validate
the current native startup context before project metadata, and validate response
scope. Every browser URL uses the selected fixed origin and guarded project route.
Preserve existing explicit legacy environment transport; explicit installed
selection overrides it. Any failure stays at the selected target without fallback.
Reading/listing/searching must never start, attach or restore a workspace.

Cross-Hub discovery is a bounded client query over the selected project's installed
remote targets, with separate per-target credentials/current context checks.
Expose available, denied and unavailable results explicitly; never combine native
authority or silently omit failures. Links stay bound to their fixed Hub and exact
object version and recheck native permissions when opened. Limit concurrency to
four, reuse existing bounded no-redirect/no-ambient-proxy transport and reveal no
credentials or restricted metadata from failed targets. Local runtimes have no
Hub and are not searched. No arbitrary supplied origins or remote calls in setup.

Blocking evidence: checkout-independent setup selection; explicit environment/
project, local-versus-remote and mismatched response contexts; credential isolation,
no fallback or mutation; fixed browser links for all existing opens; bounded
parallel distinct-Hub available/denied/unavailable search; CLI JSON/contracts,
startup/project regressions, lint/types and installed wheel execution. Three
evidence-changing passes or one engineering day. No live configured Hub exists in
this workspace; selected staging URL/access remain pending. These local transport
fixtures do not close deployed login/proxy/client/backup-restore qualification.

## Verification results — 2027-01-01

- Context/CLI/client/startup suite: **94 passed**. Existing real loopback terminal
  and redirect-denial regressions: **2 passed** with local socket access enabled.
- Frozen/offline wheel replay from an empty directory: **1 passed** using a
  task-owned loopback HTTP fixture, private synthetic saved login and wheel imports
  confirmed outside the checkout. No real provider login/Hub was used.
- Tests cover explicit installed/legacy precedence, remote selection despite a
  local default, wrong current Hub/project context, denied/redirected endpoints,
  no fallback or cached acceptance after failed context checks, all five guarded
  browser-open commands and parallel distinct-environment Hub results. Credential
  canaries stay out of CLI JSON; requests retain explicit origin/token file,
  no redirects/ambient proxies and 15-second transport timeouts.
- Ruff passed; mypy passed (**167 source files**); offline wheel build and diff
  checks passed. No Hub/server schema, grants, configured target or native lifecycle
  state changed. Context selection lives only for one CLI invocation.

Reproduce the local suites under `tests/test_projects/test_context.py`,
`test_clients.py` and `tests/test_host/test_startup*.py`. Build the wheel, set
`JARVIS_TEST_PROJECT_CLIENT_WHEEL` to its absolute path, and run
`tests/test_projects/test_installed_context.py` with loopback socket access.
Cross-Hub support is the installed CLI; no server-side aggregate API is added.
Source review and deployed acceptance remain outstanding. Rollback restores the
prior qualified client; approved settings/logins remain in their existing format.
