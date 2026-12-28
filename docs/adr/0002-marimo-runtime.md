# ADR 0002: Pinned Marimo runtime and single-user authentication

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](../pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

- Status: implemented for local qualification; deployment acceptance pending
- Date: 2026-12-24
- Implementation: Codex under the maintainer's JPR-024/025 instruction
- Accountable maintainer: Joshua Myers; deployment/release review remains required

## Decision

Pin Marimo 0.26.1 in the shared Python 3.12 runtime. The resolver retains Airflow
3.3.2 and the provider versions; Marimo requires the msgspec upgrade from 0.21.1
to 0.23.0. Add the `marimo` image role while preserving Jupyter. The installed
CLI, rather than an assumed upstream default, defines the invocation.

`ctl.marimo_runtime` launches a headless editor at container port 2718 with
authentication explicitly enabled, update checks and sandbox installation off,
and external saves/cell changes in lazy mode. It disables automatic notebook
execution and dotenv loading through CLI overrides. No arbitrary launch arguments
are accepted by the image role. These settings preserve the locked interpreter
and avoid automatic execution following an external source edit.

Authentication uses an owner-only regular file outside `/data/notebooks`, default
`/run/secrets/marimo-token`; `RP_MARIMO_TOKEN_FILE` can identify another absolute
secret path. Generate 32–256 URL-safe characters. The launcher rejects absent,
public, symlinked, non-regular, malformed or workspace-persisted tokens. It passes
the value to the pinned CLI through stdin using `--token-password-file -`, with
quiet logging. The value is absent from argv, environment and startup URLs.
Users enter the token on the login form rather than copying a token-bearing URL.
Token rotation takes effect by restarting this single-user service; no shared
identity or multi-user isolation is claimed.

An editor can execute arbitrary code as the notebook identity, including reading
files accessible to that identity. Authentication is an outer access boundary,
not a sandbox against the authenticated researcher. Keep credentials out of
saved source and retain the approved database-only access policy. The role sets
governed analysis mode and validates an existing policy before launch.

## Qualification and later gates

Focused tests exercise the actual pinned CLI: missing/unsafe token rejection,
argument-override rejection, unauthenticated HTTP and WebSocket denial,
form-login/authenticated HTTP and WebSocket access, no token in logs and bounded
SIGTERM exit. Native notebook checks and clean execution agree with Jupyter on
the same approved synthetic SQLite publications: mean 11.5, two instruments.
The provider extras have separate frozen local qualification environments.

The fixture is `examples/notebook-runtime`, not private researcher source. Both
formats call `shared.summarize`; it queries through the existing governed data
client. Tests seed isolated synthetic inputs and assert expected numeric values.
The native notebook is not Jupytext percent source and is not automatically paired
with the Jupyter notebook.

JPR-026/027 must add deployment configuration, verified shared storage, consistent
Compose selection, authenticated readiness and transactional rollback of both
image and service set. Proposed deployment limits remain 2 CPUs/4 GiB, readiness
within 120 seconds, idle RSS below 1 GiB over 30 minutes, compressed image growth
at most 15%, and Jupyter fixture median regression at most 10% across five runs
on a declared host. Image-size comparison is an artifact qualification gate;
host-memory and browser/tunnel measurements remain JPR-028/030 live gates. These
are thresholds, not observed service levels.

The Compose overlay must bind **host loopback only** and mount the token outside
the durable workspace. No service is enabled or cloud resource provisioned by
this runtime change. Authenticated browser save/reopen, host replacement, restore,
rollback and technical staging qualification remain JPR-026–030 acceptance; P8 tenancy and P9 IDE
gates remain separate. A running process alone is not readiness.

Rollback before enablement is the prior accepted image; no database migration is
introduced. Later deployment rollback must also restore the prior configuration
and enabled-service inventory while preserving saved source.

## Sources checked

- [Marimo 0.26.1 release](https://pypi.org/project/marimo/0.26.1/).
- [CLI](https://docs.marimo.io/cli/) and the installed 0.26.1 help/config schema.
- [Authentication](https://docs.marimo.io/guides/deploying/authentication/) and
  [security model](https://docs.marimo.io/security/).
