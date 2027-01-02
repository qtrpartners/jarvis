# Packaged terminal startup: bounded implementation and verification

Authority: UX-001/002/006 and the [terminal startup plan](terminal-start-project-plan.md).
Baseline: `5cc39d4`, stacked on UX-007/008 PR 180. Guidance: production-project-template
`c5b331b82355a6dca150f0b1730e9f0cd6133361`, project brief and bounded verification loop.

Outcome: installed `jarvis` and `ctl start` work outside a checkout, resolve explicit
project/environment context with a safe development default, reuse retained owned
workspaces, report safe human/JSON diagnostics, and restrict production to inspection.

## Blocking rubric

| Requirement | Acceptance evidence |
|---|---|
| Installation | Build/install the wheel into an isolated environment; run both entry points from an unrelated directory without repository configuration or runtime extras. |
| Context and setup | Strict versioned non-secret target bundles, private atomic settings, rerunnable setup, explicit project/environment selection, no ambient production inheritance, no repository-supplied authority or executable hooks. |
| Local lifecycle | Exact immutable image/profile verification, deterministic owned container identity, bounded CPU/memory/PIDs/lifetime, retained private files, safe concurrent starts, explicit owned stop, no builds or silent refresh/fallback. |
| Remote lifecycle | Current authenticated workspace policy and context are checked before start/attach; existing Hub authorization/admission/storage govern reuse/start/stop; uncertain submissions reconcile rather than blindly repeat. Remote-only use does not invoke Docker. |
| Production boundary | Only authorized read requests and a scoped inspection summary; no creation, shell, terminal API, credentials in output, or environment mutation. |
| Diagnostics | Stable schema and safe codes/repair commands for missing configuration/runtime/image/login, stale/wrong context, unavailable endpoints, denied/busy requests and absent TTY; no raw provider tracebacks. |
| Fault handling | Dry-run performs no mutations; noninteractive attachment fails before mutation; interruption/disconnection preserves saved work and reports unresolved cleanup; native path and argument boundaries are tested. |

Budget: at most three evidence-changing correction passes or one engineering day;
local checks and existing CI only, no cloud provisioning/paid target activation.
Stop on privilege expansion, credential disclosure or saved-work loss. Rollback:
revert the feature change and reinstall the prior wheel; preserve private user
settings/workspaces and existing Hub storage. No database migration is required.

Trust boundaries: target bundles are explicitly supplied configuration, not new
cloud authorization. Managed authority remains the Hub's current user/policy;
local mode is a single-user development sandbox using a local Docker daemon and
synthetic/local files. Repository metadata chooses a project only. Tokens stay
in private per-user files, are bound to the chosen origin, and are sent only in
headers without redirects. Full OIDC/device discovery, additional editor adapters,
release-image distribution and the complete cross-platform release qualification
remain independently tracked deliverables.

## Observed evidence

Local host: macOS ARM64, Python 3.12.14. The installer check also ran with the
reviewed uv 0.13.4. The dependency lock adds only the already-locked WebSocket
client to host requirements; no package version was upgraded.

| Gate | Observation |
|---|---|
| `.venv/bin/ruff check .` | Passed. |
| `.venv/bin/mypy jobs ctl scripts/check_installed_startup.py scripts/check_local_startup.py` | Passed, 155 source files. |
| `python scripts/toolchain.py --check`, workflow YAML syntax, `git diff --check` | Passed. |
| Host-only native tests before runtime extras | 98 passed; the two final owner/clock regressions are additionally covered by the final full/focused gates. |
| Final `.venv/bin/python -m pytest -q --tb=short`, with required local sockets/signals permitted | **1,367 passed, 270 skipped**. Skipped native/cloud/database fixtures do not establish qualification. |
| Focused startup/terminal and existing workspace-client compatibility gate | **49 passed**, including real loopback WebSocket transport and redirect rejection. |
| Actual constrained tool installer outside the source tree | Passed with uv 0.13.4; wheel installed in an isolated tool directory, both entry points worked from an unrelated Unicode/space path, no host Airflow/Marimo/JupyterLab, and ambient production did not change the default. |

Three local evidence-changing passes covered context/lifecycle implementation,
fault and transport fixtures, and installed/native-boundary review. Corrections
included canonicalizing the macOS installation fixture's system temporary path
without weakening private-path validation, serializing local admission across
projects, stopping only inspected owned IDs, preserving existing credentials on
failed login, rejecting missing saved owner identity, capping leases after a clock
rollback, and excluding authentication headers from WebSocket debug logging.
The legacy workspace client's proxy behavior and status JSON remain unchanged;
the startup context/readiness fields are opt-in through `?startup=1`, and explicit
startup targets do not inherit ambient proxy context.

Local fault fixtures cover reuse/stop, image absence, owned versus foreign/stale
containers, concurrent starts, retained files, interrupted creation, exact target
matching, production-only reads, HTTP authentication/permission/capacity failures,
unresolved remote responses, cross-user/redirect/token URL denial and dry-run.
The terminal fixture tests actual HTTP/WebSocket upgrade, header authentication,
resize/input/output frames and refusal to follow redirects. Fixture identities
and tokens are explicitly synthetic and never production/evaluation evidence.

## Remaining native/release qualification

Implementation and local host gates passed. The real Docker daemon is unavailable
on this macOS host. `scripts/check_local_startup.py` is wired into the existing
Linux core-image CI cell to verify actual image/profile selection, first start,
warm reuse, stop/restart, retained files and a real Docker PTY child exit of 42.
The native host matrix now invokes the actual isolated constrained installer on
each existing runner. The existing two-user Hub qualification now checks the
current startup context/readiness contract before using the running workspace.
Those native observations are pending until their actual CI runs finish.

This is a bounded startup slice, not full UX-002/006, P9, P10 or P12 completion.
Full automated identity/discovery/renewal, OS keychain storage, additional editor
clients, approved image distribution and the complete supported release matrix
remain required. Jupyter's terminal protocol does not expose the shell's exit
status; a clean remote protocol disconnect is a client result, not a durable
batch outcome. Existing run interfaces remain authoritative for batch results.
No production deployment, cloud provisioning, paid-target activation or release
approval was performed. Revert/reinstall preserves saved work and backend history.
