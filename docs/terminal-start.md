# Installed terminal startup

The installed `jarvis` command and `ctl start` share the same startup implementation.
They work outside a source checkout. This first slice supports a private local
development sandbox and the existing individually authenticated Hub workspaces.
Production provides an authorized metadata inspection summary and no terminal.
Managed JupyterLab and Marimo opening is available through the same context.

## Install, upgrade, roll back and remove

Obtain the reviewed host wheel and its companion frozen `host-requirements.txt`
from your operator/release owner. Use the Python/uv versions in the
[build environment](build-environment.md). In macOS/Linux/WSL or PowerShell:

```text
uv tool install --python 3.12 --constraints host-requirements.txt ./research_platform-0.1.0-py3-none-any.whl
uv tool update-shell
jarvis --version
```

Open a new terminal after updating PATH. This installs the host controller in
uv's isolated tool environment; it does not install Airflow, JupyterLab or Marimo
on the host. Ordinary startup does not use a checkout, `.env`, a shell alias or
a manually activated virtual environment.

Install an explicitly reviewed replacement wheel with its matching constraints
and `uv tool install --force ...` to upgrade. Run the same command with the prior
approved wheel/constraints pair to roll back. Do not use an unconstrained tool
upgrade. Remove the installed executables/environment with
`uv tool uninstall research-platform`; this retains user settings, private token
files, local saved work and Hub storage. Stop owned workspaces before removal.
Destructive settings/workspace deletion is a separate manual operation.

Release owners can export host constraints from the reviewed lock with
`uv export --frozen --no-dev --no-emit-project --format requirements-txt --output-file host-requirements.txt`
and build the wheel with `uv build --wheel`. The native CI installation check
builds both inputs, invokes the documented tool installer in isolated directories,
and runs both entry points outside the checkout. This feature does not publish
or approve a production release artifact by itself.

## Set up your project and target

Ask the workspace/release operator for a version-1 non-secret target bundle.
Import it once; repeated setup preserves your private identity and other targets:

```text
ctl setup --bundle approved-targets.json --project alpha
```

Without `--bundle`, an interactive setup prompts for its path. Headless setup
requires an explicit bundle. The bundle supplies the exact project/environment,
runtime image digest/profile/provider, and local identity or remote Hub origin.
It contains no token, password, executable hook or host mount path. Importing a
bundle changes local preferences, not the Hub's authorization or quotas. Release
owners must distribute reviewed image/profile pairs through existing release policy.

Settings use a private atomic JSON file under `%LOCALAPPDATA%\Jarvis` on Windows,
or `$XDG_CONFIG_HOME/jarvis` (default `~/.config/jarvis`) on POSIX. `JARVIS_HOME`
can explicitly choose another dedicated absolute private directory. Symlinked
settings/credential paths are rejected. No settings are written to repositories.

An optional `.jarvis.json` contains only:

```json
{"schema_version": 1, "project": "alpha"}
```

`--project` overrides that repository hint, which overrides the configured default
project. Repository hints grant no permissions and cannot change targets or run
hooks. Ambiguous projects prompt in an interactive terminal; `--no-input` and
`--json` require an explicit unambiguous context.

## Start and reconnect

```text
jarvis
jarvis development
jarvis stage --remote --project alpha
ctl start --no-attach
ctl start --dry-run --json
```

A bare command always selects `dev`, even after an explicit production invocation
or when `RP_ENV=prod` exists in the parent terminal. Environment aliases are
`development`, `staging`/`testing`, and `production`. Explicit selection never
changes another session. Missing/unconfigured targets fail without fallback.
If both local and remote development targets exist, local is the explicit default;
`--remote` chooses the configured managed target. `--profile` requires the profile
already approved for that target; it does not expand available runtime options.

Local startup requires a local Docker daemon using Linux containers and an image
matching the reviewed digest, architecture and baked profile. It pulls a missing
registry digest when necessary, never builds or resolves a mutable tag, and never
accepts a remote Docker context. Local state is private per user/project/environment.
The container has no network access, exposed ports, host credentials or Docker
socket. It uses the existing small resource class, an absolute lifetime of at
most 30 minutes, and at most four retained containers per user. Local admission
is serialized across projects; it does not claim shared/cloud quota enforcement.
Files under `/data/notebooks` are retained in the user's private workspace
directory. The local example uses synthetic inputs; this slice does not project
managed data credentials into local development.

Remote startup needs no Docker or cloud SDK on the client. It checks current Hub
identity, project/environment, profile and immutable image before using the
existing per-user server start, admission and storage APIs. Compatible running
workspaces are reused. The client records an intent before a start request; a
lost response is reconciled against the same account. An unresolved response is
not blindly resubmitted. `ctl stop` can explicitly reconcile it before another
start. Hub policy owns retention, idle/absolute lifetime, quotas and revocation.

When attaching, the terminal displays the context first. Local shell failures
retain the actual Docker/child status. Remote terminal access uses the existing
authorized Jupyter terminal WebSocket protocol with token headers, no redirects,
and an exact owned-user route. Ctrl+] disconnects the client and preserves the
running remote terminal; `exit` ends that shell. Jupyter's disconnect frame does
not expose the shell's exit status: remote success means a clean client/protocol
disconnect, while transport failures are nonzero. Do not use interactive remote
terminal status as a batch result; use the durable run interfaces for that.

Neither connection survives arbitrary runtime replacement as live process memory.
Normal file retention remains distinct from remote checkpoint/recovery. Expired
local containers are replaced under the same workspace directory; an incompatible
local target requires `ctl stop` before a fresh start, retaining all saved files.

## Open a managed notebook

```text
jarvis --remote --open jupyter
jarvis stage --remote --project alpha --open marimo
ctl start --remote --open marimo --no-browser
jarvis --remote --open jupyter --json
```

Both clients use the selected authorized Hub workspace. Startup reuses a compatible
running server or starts it through the existing admission controls, then checks
the actual client route and current identity/policy before opening the browser.
Jupyter means JupyterLab; Marimo uses the workspace's protected server-proxy route.
There are no manual SSH tunnels, port selection or notebook tokens to copy.

The browser receives a credential-free Hub URL and uses the Hub's ordinary
sign-in flow. If it has no session, sign in with your approved browser identity;
the CLI token is never transferred to the browser. `--no-browser` prints the URL,
and `--json` also suppresses browser launch. Open that URL in a browser able to
reach the configured Hub. Browser-launch failure returns a nonzero diagnostic
and retains the prepared URL and workspace.

If both local and remote targets exist, specify `--remote`. This slice supports
managed Hub targets; local Docker notebook opening and IDE adapters remain
separate work. An unsupported target fails before creation and never switches
to another target automatically. Production notebook editors are disabled;
`jarvis prod` continues to provide authorized metadata inspection.

Client readiness has a bounded wait. A failure reports a stable code and repair
hint; retrying the same command reconciles the owned workspace. Disconnecting or
closing the browser leaves workspace lifetime/storage under the existing Hub
policy. `ctl stop --remote` explicitly stops your resolved workspace while
retaining saved files. Files must be saved before expiry or replacement; live
browser/kernel memory is not recovery evidence.

`--open ... --doctor` and `--open ... --dry-run` inspect authorization and report
the planned URL, with `client_readiness_checked: false`. They do not open a
browser or probe the app, because a Marimo probe can start its lazy service.
Notebook opening does not start Airflow; AF-001 remains a separate slice.

## Log in and stop

```text
ctl login dev --project alpha
ctl login stage --project alpha --token-file private-hub-token.txt --no-input
ctl stop dev --project alpha --local
ctl stop stage --project alpha --remote --json
```

Interactive login reads an existing approved scoped Hub API token without echo.
Headless login accepts only an existing private file, never a token argument.
It validates current authority before replacing a saved credential; failed login
preserves the prior token. Tokens are stored privately and bound to the exact
project/environment/Hub origin, with no bearer material in URLs or output.
Full OIDC/device-flow discovery and OS keychain integration remain separate
UX-002 work; this slice uses the existing supported Hub-token authentication.

Stop affects only the resolved owned workspace, retains saved files and does not
cancel durable runs or unpublish dashboards. Production stop and terminal
attachment are denied through this startup facade.

## Inspect production and diagnose failures

```text
jarvis prod --project alpha --json
ctl start --doctor --json
ctl start stage --remote --doctor
```

Production startup performs only the authenticated read request and emits scoped
identity/runtime/workspace metadata. It never creates a workspace, calls a
terminal API, opens a shell, or provides arbitrary code/data execution. Existing
approved production run and operator interfaces remain separately authorized.

`--doctor` is read-only: local checks inspect runtime/image/owned-container state;
remote checks inspect current authentication/context. Missing Docker, stopped
Docker, image/profile mismatch, absent or expired login, denied grants, capacity,
wrong context and unavailable endpoints have stable error codes and repair hints.
No credentials, raw provider responses or tracebacks are returned. Existing
administrative `ctl doctor` and `ctl workspace doctor` retain their interfaces.

`--json` emits one versioned result/error document and implies no input/attachment.
`--no-attach` starts/reconciles without a TTY. Interactive attachment without a TTY
fails before mutation. Dry-run creates no resources: remote plans validate current
authority with reads; local plans can run offline and explicitly report that the
runtime has not been checked. Interruption retains saved files and reports retry/
reconciliation guidance; it does not delete ambiguous resources.

See the [startup verification record](packaged-start-verification.md) and
[notebook-opening verification](notebook-opening-verification.md) for evidence
and remaining release qualification. Additional local notebook/IDE adapters,
automated identity discovery and the full platform/provider matrix remain tracked
in the [terminal startup plan](terminal-start-project-plan.md).
