# Terminal-first environment startup

Status: required, planned; added 2027-01-01. These commands describe the target
interface, not installed functionality. The [production plan](../PRODUCTION_PLAN.md)
owns delivery under IDE-001/003/004 and XPL-002/003/006. Preserve those work IDs;
this adds a simple entry point over their workspace/runtime contracts.

## User experience

After one-time setup, one command starts or resumes an authorized environment
and opens its terminal. No console, project-hub page, study record, editor or
browser is required for ordinary terminal use. Support individual, segregated
and joint work without prescribing a research process.

Planned examples, using the installed host CLI:

```text
ctl setup                         # one-time setup and prerequisite guidance
ctl login                         # authenticate when needed
ctl start                         # resume/start the configured development workspace
ctl start dev                     # explicitly select development
ctl start --open marimo            # same environment, open Marimo
ctl start --open jupyter           # same environment, open Jupyter
ctl start --open vscode            # same environment, open VS Code
ctl stop                          # stop the selected owned workspace; retain saved work
```

`ctl start` defaults to attaching an interactive shell. `--open` selects a client
instead; qualify supported Jupyter, Marimo and IDE adapters independently. The
terminal, notebook and IDE use the same workspace source, runtime profile and
authorized data mappings. They do not share Python interpreter memory.

Keep `uv run ctl ...` available for repository contributors. Normal installed
use must not require cloning the infrastructure repository, activating a Python
virtual environment, installing the Airflow runtime on the host, writing `.env`
files by hand, finding hostnames, copying SSH/tunnel commands or assigning ports.
Package the required CLI assets and configuration lookup accordingly.

## One-time setup and context

XPL-002 supplies one documented installation step for the pinned host CLI, with
the executable on the user's PATH. `ctl setup` handles the remaining onboarding;
users should not need to choose Python environments or discover packaging extras.

`ctl setup` guides installation/configuration of the native controller and required
prerequisites, using the supported macOS, PowerShell/WSL and Linux paths. Detect
existing tools and offer actionable next steps for anything missing. Re-running
setup preserves valid settings. Required installation elevation remains explicit;
routine startup uses an ordinary terminal.

Save non-secret per-user/project defaults for development target, local or remote
workspace, approved runtime profile and preferred clients. Select a provider and
remote target only from configured, authorized choices. Default to `dev` on first
use; never implicitly select production or reuse a last-used production target.
Local startup is a first-class option and requires no cloud account when using
approved local fixtures. Remote-only use must not require local Docker.

An explicit environment argument wins over the per-project development default.
Resolve project context from an explicit `--project`, a reviewed repository
manifest, or the user's configured project. If it remains ambiguous, show a short
selector in an interactive terminal; noninteractive use returns an actionable
error. Repository metadata supplies context, not permission or executable hooks.
Show the resolved project, environment, actor, local/remote target and profile
before attachment. Avoid repeated selectors once an unambiguous default exists.

`ctl login` uses the approved identity provider and OS credential storage where
supported; no secrets in repository files, command history or shared URLs.
Startup detects expired authentication and offers the supported sign-in flow.
Headless operation uses only explicitly supported authentication methods.

## Start, reuse and stop behavior

1. Resolve and validate the requested context and current authorization. Support
   `--local` and `--remote` overrides and `--profile` for an approved runtime.
   Never silently fall back to another provider, environment, image or account.
2. Run focused prerequisite checks for that target: local runtime connectivity,
   architecture and mount access, or remote identity/connectivity/capacity.
   Check source/configuration/image compatibility without rebuilding every time.
3. Reuse a compatible workspace owned by the invoking user. Otherwise create it
   through the existing workspace API using an idempotent request, bounded quotas
   and the configured cost/lifetime policy. Concurrent starts must converge on
   the same intended workspace rather than creating duplicate billable resources.
4. Prepare the retained project checkout, approved runtime and data mappings;
   establish the managed connection and attach the shell or selected client.
   Pull a missing approved image as needed. A new build is an explicit operation;
   restarting does not silently upgrade the workspace or replace source changes.
5. Print concise progress and the resulting workspace identity. On failure give
   the specific cause, next command and cleanup state. Do not print credentials
   or require users to interpret a raw provider traceback.

Exiting a shell disconnects the client; configured idle/maximum-lifetime policy
continues to apply. Re-running `ctl start` reconnects to compatible retained work.
`ctl stop` stops only the resolved owned workspace and its managed connections;
it preserves saved source and declared persistent storage and does not cancel
durable runs, stop another user's workspace or unpublish a dashboard. Unsaved
process memory is ephemeral. Destructive reset/deletion remains a separate,
explicit operation. Ambiguous workspace selection must not guess.

Startup manages only bounded user workspaces under existing entitlements. It does
not run Terraform, deploy shared services, expand IAM, create arbitrary networks
or provision an unapproved paid target. Authorization, quotas, data restrictions
and production release controls remain enforced by the existing backend APIs.
An explicit production request follows P9's inspection-only surface; it cannot
open an arbitrary production shell or switch an existing development terminal
into production. Environment changes create a distinct connection/context.

Provide `--dry-run` to report the resolved target and intended actions without
creating resources. Support `--no-input`, `--no-attach` and structured `--json`
results for automation; missing required context fails before mutation. Do not
attempt an interactive shell without a TTY. Report child-command failures and
exit codes correctly; Ctrl+C, connection failures and interrupted creation have
bounded, idempotent cleanup without deleting retained work.

## Integration and delivery priority

Expose this as the primary terminal entry point in IDE-001/004. Preserve current
`ctl shell`, `ctl status`, `ctl doctor` and run interfaces during migration;
the new shortcuts must not silently change their role-based semantics. Planned
`ctl env`/`ctl ide` remain explicit controls over the same contracts, not a second
workspace implementation. Console and project hub links reuse the same identities
and APIs, but their completion is not a prerequisite for terminal-first delivery.

Deliver setup/context and a qualified local development start first, then the
first approved remote target, reconnect/stop behavior and supported client opens.
P8 identity/storage and P9 workspace dependencies still apply. XPL owns native
packaging, shell/path behavior and the cross-platform matrix; reuse that work.

Technical verification covers clean setup, one-command first start, warm resume,
local and remote targeting, expired login, wrong/revoked scope, ambiguous context,
concurrent starts, missing tools/images/mounts, offline hosts, interrupted image
pull/provision/attach, ports, Ctrl+C, saved-work persistence and owned cleanup.
Exercise paths with spaces/Unicode and native POSIX/PowerShell shells. Verify
terminal-only operation without a portal, browser, study or review record; also
verify that each supported client opens the same authorized workspace context.
Do not impose a team acceptance scenario.

Measure clean setup, first start, warm start/reconnect and failure cleanup on
declared local/remote baselines. Set numeric performance budgets before claiming
support and publish bottlenecks; do not promise a fixed startup time without
measurement. Developer experience owns setup/defaults; platform/workspace owns
lifecycle/API behavior; identity/security and operations own access and cleanup.

Implementation is not claimed by this plan amendment. Existing IDE/XPL estimates
are historical planning ranges; re-estimate the incremental convenience,
packaging and adapter work before scheduling, counting shared foundations once.
