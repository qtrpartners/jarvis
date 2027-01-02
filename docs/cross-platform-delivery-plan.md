# macOS, Windows and Linux delivery plan

Status: required; planned, not implemented or qualified. Added 2026-12-24.
The [initial controller feasibility spike](controller-feasibility-2026-12-24.md)
demonstrates Airflow-free CLI import/help on macOS arm64 and constrained binary
wheel resolution for the required architectures. Packaging, native execution
and every support-matrix lifecycle gate remain incomplete.
The [production plan](../PRODUCTION_PLAN.md) owns Phase 10 (P10), with stable
work items XPL-001–008. Platform maintains CLI/runtime compatibility; developer
experience owns setup and editor integration; release engineering owns CI and
architecture evidence; operations accepts remote access, recovery and cleanup.

## Support contract

The [terminal-first startup plan](terminal-start-project-plan.md), added
2027-01-01, requires one-time setup and an installed `ctl start` entry point
for local/remote development workspaces, with automatic checks, safe reuse,
shell attachment and optional notebook/IDE opening. XPL-002/003/006 qualify its
packaging and native-shell behavior using the P9 workspace APIs. Terminal use
does not require a console, hub, browser or study record. The interface is planned;
the existing native controller implementation below does not establish it.
The production release must install a `jarvis` executable usable from any
directory, with versioned installation/update/rollback and no source checkout
or hand-written Docker command. Qualify the actual released package in the
XPL-007/008 matrix; the interim repository launcher does not satisfy that gate.
P12's [usability/efficiency plan](usability-efficiency-project-plan.md) reuses
this support matrix for setup, diagnostics, client opening, optional local Airflow
and work continuity. Its new interfaces need their own native checks; missing
Docker/GUI/WSL observations remain unknown, not passing compatibility evidence.

The [optional Tailscale access plan](tailscale-access-project-plan.md) reuses
this matrix for its supported client/daemon variants, private gateway paths,
diagnostics, reconnect/revoke and lifecycle recovery. Qualify each advertised
native macOS/Linux/Windows/WSL cell and application boundary; installation or
DNS success alone does not establish support. Non-Tailscale paths remain usable.

Users must be able to install, configure, build, run, inspect, stop, upgrade and
recover Jarvis through the same documented CLI lifecycle on all three operating
systems, without editing source code or inventing shell translations. Provide
copyable PowerShell and POSIX-shell setup examples. A browser-only demonstration
does not qualify the native CLI or local development experience.

The host CLI and editor are native clients. Airflow, notebook kernels, feeds and
batch jobs keep their controlled Linux container runtime on every host. Production
VM supervision remains on Linux; this phase does not require porting systemd or
Airflow services to native Windows/macOS. The installer and diagnostics must make
this runtime boundary clear and establish the required container connection.

The following is the required qualification scope, not a current support claim:

| Host | Required client and local-runtime paths | Architecture gate |
|---|---|---|
| macOS | Native CLI in the system terminal; Docker Desktop Linux containers; qualified local/remote IDEs and authenticated browser access | Intel x86_64 and Apple Silicon arm64 |
| Windows | Native CLI in PowerShell using Docker Desktop's WSL2 Linux backend; a separately documented CLI/development path inside WSL2 | Windows x86_64; Windows-on-ARM is outside the initial gate and must be labelled unsupported |
| Linux | Native CLI in a POSIX shell; Docker Engine with Compose v2; qualified local/remote IDEs and authenticated browser access | x86_64 and arm64 development hosts |

XPL-001 must pin exact maintained OS releases, WSL distribution/kernel, terminal,
Docker/Compose versions, supported browsers and client versions in the published
matrix. Select a maintained Ubuntu LTS as the initial Linux/WSL baseline and test
its minimum supported release plus the selected current release. Record minimum
CPU/RAM/disk/virtualization requirements and required reboot/administrator steps.
Other distributions or versions remain unqualified until their own tests pass.
OS support, CPU architecture and cloud-provider maturity are separate matrix axes.

## Current gaps to close

- `ctl/commands/run.py` and `ctl/research/backends.py` call `os.getuid()` and
  `os.getgid()` in local container launch paths; these are not native Windows APIs.
- `jobs/common/resources.py` uses POSIX process groups and signals. Keep that
  execution in the Linux runtime, or add an explicitly tested platform adapter
  if any part is exposed as a native-host operation.
- Setup and maintenance assume Bash, `chmod`, Unix paths and shell substitution.
  Native Windows host installation must not require synchronizing the full
  Airflow runtime dependency tree merely to use the controller CLI.
- `ctl build` defaults to `linux/amd64`; native arm64 development and its locked
  dependency/image compatibility are not established by that default.
- The repository's direct CI jobs run on Ubuntu. Cross-host filesystem, Docker,
  terminal, editor and browser qualification is still required.

## Work items and acceptance

| Item | Owner / dependencies | Required change and exit evidence |
|---|---|---|
| P10.1 / XPL-001 — Versioned support contract | Platform and developer experience; coordinate P8.3/P9.3 | Publish exact host/CPU/shell/browser/runtime combinations, prerequisites, command parity and known limits. Distinguish implemented, tested and supported. Approve host CLI versus Linux runtime dependency boundaries before changing packaging. |
| P10.2 / XPL-002 — Installation and diagnostics | Developer experience; XPL-001 | Deliver repeatable setup/update/removal and a planned platform diagnostic command. Check Python/uv/Git, Docker daemon/context, Linux-container mode, Compose, CPU target, virtualization, WSL connectivity, ports and private mount access. Missing prerequisites return actionable OS-specific guidance and a nonzero status before launching work. Separate host CLI dependencies from runtime-only Airflow/provider dependencies; preserve frozen locks and package version compatibility. |
| P10.3 / XPL-003 — Portable CLI and process control | Platform; XPL-001/002 | Centralize platform handling for UID/GID, paths, subprocess arguments, quoting, environment/config locations, permissions, temporary files and cleanup. Avoid host-shell concatenation. Test Ctrl+C, timeout, cancellation, exit codes and child cleanup in PowerShell, WSL and POSIX shells. Linux-only operations execute inside the container or on the declared remote Linux host. Never silently elevate privileges or weaken access controls for portability. |
| P10.4 / XPL-004 — Container and architecture compatibility | Runtime/release engineering; XPL-001/003, P8.3 | Validate locked provider/profile dependencies on Linux amd64 and arm64. Qualify native arm64 development images on Apple Silicon and Linux arm64. Record emulation explicitly and test any advertised fallback. Keep production targets explicit; publish signed per-architecture digests and, where used, their OCI index. Preserve build-once promotion of each accepted digest; do not claim amd64 and arm64 child images have the same digest. |
| P10.5 / XPL-005 — Files, volumes and persistence | Platform and operations; XPL-003/004 | Normalize host/container/WSL paths without rewriting dataset identities. Test drive letters, spaces, Unicode, case sensitivity, LF/CRLF, executable bits, symlinks, long paths, locks and atomic replacement. Set reviewed Git attributes. Verify Docker bind mounts, named volumes, SQLite fixtures, private config permissions/Windows ACLs, notebook saves and backup/restore without root-owned or inaccessible host output. Detect unsupported mount/filesystem combinations before execution. |
| P10.6 / XPL-006 — Editor, browser and remote parity | Developer experience and operations; XPL-002–005, P9.3–P9.7 | Exercise the planned VS Code/JetBrains/third-client and Jupyter/Marimo/browser IDE paths from each supported host. Qualify each OS's declared browser set, including Safari on macOS and Edge on Windows if advertised. Verify authenticated tunnels, remote kernels, edit/test/debug, reconnect, save/reopen and source sync. Keep remote systemd calls remote; disconnect must not stop durable batch work. Reuse P9 implementation rather than building another workspace system. |
| P10.7 / XPL-007 — Automated compatibility gates | Release engineering; XPL-002–005 | Add native Windows, macOS and Linux host-CLI PR jobs. Keep Linux runtime/DAG/image tests separate. Run required architecture dependency and image tests on native runners; emulation is supplementary evidence. Use scheduled or dedicated machines for Docker Desktop/WSL2/local mounts when hosted runners cannot represent them. Missing Docker, WSL or GUI capability is an untested cell, not a passing skip. Publish named checks and failure artifacts, and make the release qualification matrix a gate. |
| P10.8 / XPL-008 — End-to-end release qualification | Operations and release engineering; XPL-001–007, P8/P9 feature availability | Execute the common journey and failure/recovery cases below on every required cell. Publish supported versions, measured timings, results, limitations and troubleshooting. Demonstrate clean install, upgrade from the previous supported release, rollback and removal. A missing required cell blocks the full cross-platform support claim; staged previews retain explicit limitations. |

XPL-001–005 and initial CI can start before P9 is complete. XPL-006/008 integrate
with the existing research/editor milestones; their dependencies do not defer
basic CLI portability until after all providers are implemented. Expanded cloud
acceptance reuses P7/P8/P9 evidence; a client OS pass does not qualify a cloud.

## Common acceptance journey

Run this journey from a fresh, non-administrator user account on each required
host/architecture/shell combination. Required install-time elevation is explicit;
ordinary use must not require an elevated terminal.

1. Install the pinned prerequisites and host CLI from a clean checkout or released
   package; run diagnostics. Repeat setup to prove idempotence. Start from a path
   containing spaces and Unicode; do not depend on a sibling repository.
2. Create private development configuration and a synthetic SQLite input through
   the approved database adapter. Build or pull the declared architecture image
   from the locked profile; record source revision, dependency lock and digest.
3. Run the same governed fixture through CLI and notebook, and through desktop
   and browser IDE paths when their feature gates are implemented. Compare dataset
   and run identities, schema, row counts, publication checks and output values.
   Declare numeric tolerances for architecture-sensitive computations in advance;
   do not require incidental timestamps or floating-point bytes to match.
4. Submit a remote approved run, fetch status/logs/results, disconnect and reconnect,
   and cancel another run. Check environment selection, credential scoping and
   rejection of an unauthorized environment or unapproved image.
5. Save work, stop containers, reboot, restart and reopen. Verify notebooks,
   approved config and durable results survive; missing storage must fail clearly.
   Move committed source between all three OSes and reproduce the fixture without
   editing code or losing line endings, file names or executable semantics.
6. Exercise missing/stopped Docker, unavailable WSL, wrong container architecture,
   denied mount permission, port collision, insufficient disk/memory, expired
   authentication, network loss, Ctrl+C and timeout. Require actionable errors,
   bounded cleanup, no orphan child/container and no leaked credentials.
7. Upgrade the CLI/runtime as a compatible pair, preserve user work and settings,
   roll back to the prior accepted pair, and uninstall without deleting research
   data. Verify the documented recovery path after a failed/interrupted upgrade.

Use synthetic data for qualification. Exercise credential redaction and native
keychain/credential-manager integration where provided; never copy user secrets
into synchronized config or screenshots. Existing database-only market-data,
environment isolation and production authorization contracts remain mandatory.

## Evidence, performance and maintenance

For each matrix cell retain OS/build, CPU, shell, filesystem, WSL/backend version,
tool/client versions, source and lock revisions, image/index and child digests,
test commands/results, failed cases, cleanup/recovery results and qualification
date. Separate automated tests from supervised desktop/browser acceptance.

Measure setup time, warm CLI startup, local fixture execution, notebook startup,
mount I/O, remote reconnect and upgrade/rollback against a declared hardware and
dataset baseline. XPL-001 sets budgets before acceptance; flag regressions against
that baseline rather than promising identical performance on different hardware.
Test sleep/wake and line-ending/path behavior in real client environments.

Repeat native CLI checks on PRs; run the heavier Docker Desktop/WSL/architecture
matrix on a schedule and before a release changes supported dependencies. A
release must have fresh evidence for the supported matrix. Operations owns a
published support/deprecation policy and reruns qualification after OS, Docker,
WSL, Python, editor or browser baseline updates. Document inaccessible runners or
vendor limitations explicitly; they cannot silently remove required coverage.

## Effort and completion gate

Incremental planning estimate: 120–220 person-hours, including focused verification
and documentation, excluding already-budgeted P8/P9 editor, tenancy and provider
implementation. Re-estimate after XPL-001 and the dependency/arm64 feasibility
spike; this is not a delivery-date commitment. Runner provisioning, vendor support
constraints and release qualification can add elapsed time.

Full cross-platform delivery requires every XPL row and required matrix cell to
pass the common journey, published version/limitation and recovery documentation,
repeatable CI gates, and an accepted upgrade/rollback path. A successful container
build, Linux-only CI result or browser login alone does not close P10.

### Native controller implementation — 2026-12-24

Startup update (2027-01-01): the host wheel now installs `jarvis` and
`ctl start/setup/login/stop` using checkout-independent private settings.
See [the implemented interface](terminal-start.md) and
[verification record](packaged-start-verification.md). Host CI now exercises the
actual constrained wheel installer outside the checkout. New implementation and
CI coverage do not establish missing native/platform observations or close P10.

The default Python distribution now installs the host controller without Airflow,
Marimo, JupyterLab or Linux provider operators. `runtime` installs the Linux
workload stack; `gcp`, `aws` and `azure` include that stack for existing images.
`client-gcp`, `client-aws` and `client-azure` add only host-side SDK/storage clients.
All variants resolve from the same committed `uv.lock`.

`ctl run` and local research use an explicit host-to-container bind plan. POSIX
uses the invoking UID/GID; Docker Desktop on Windows uses the image's non-root
50000:50000 identity. Absolute Windows local drive paths map below
`/jarvis/host/<drive>/`; spaces and Unicode remain separate subprocess arguments.
UNC/extended paths, drive-relative paths, commas/newlines in mounts, whole-home
mounts and overlapping writable/read-only database mounts fail closed. Logical
dataset mappings and pinned publication identities are unchanged. A relative
local output root resolves against the invoking directory. Docker must be in
Linux-container mode and have access to each selected host drive.

Runtime payloads travel in temporary environment files, with POSIX mode 0600 or
an explicit current-user Windows ACL applied **before** writing. Files are removed
after submission. Ctrl-C on a foreground local run stops only that invocation's
uniquely named container; it does not cancel a durable detached or remote job.

`.github/workflows/host-cli.yml` runs the installed controller, help, real SQLite
research preview/pinning, path planning and private-file checks on native Windows
2025, macOS 26 arm64/macOS 15 Intel, and both Linux architectures. These checks do not
require Docker Desktop. Native Docker execution, each cloud credential chain,
SSH/rsync deployment from Windows, cancellation during process-tree failure and
long-duration interactive use remain separate platform acceptance gates. The
Linux runtime and Docker image qualification continue in the existing CI jobs.
