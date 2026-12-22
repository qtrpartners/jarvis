# Research Platform — Project Plan

> Current delivery status and later design decisions live in
> [PRODUCTION_PLAN.md](PRODUCTION_PLAN.md). The
> [Marimo addition plan](docs/marimo-project-plan.md) extends the notebook roadmap
> while retaining Jupyter. This document is the original architecture/build plan.
> [Persistent staging and recovery acceptance](docs/persistent-staging-acceptance-2026-12-20.md)
> records the live service and restore results.
> [First production acceptance](docs/production-acceptance-2026-12-20.md) and
> [rollback acceptance](docs/production-rollback-2026-12-20.md) record completed P4.4/P4.5.
> P4.6 release policy is next.

A self-hosted research and production environment: one Docker image, elastic batch
compute, Airflow for scheduling, notebooks for interactive work, object storage as
the single source of truth.

**Portable across Google Cloud, AWS and Azure.** One setting -- `RP_STORAGE_URI` --
selects the provider; the runtime contains no provider branch outside two files.

---

## 1. Goals

| # | Goal | Why it matters |
|---|------|----------------|
| G1 | One image, many roles | A notebook that works in research works identically in production — same interpreter, same pinned deps |
| G2 | Disposable compute | Any instance can be destroyed and rebuilt without data loss or manual reconfiguration |
| G3 | Elastic batch | A 4 GB API pull and a 256 GB backtest use the same image at different sizes, with no idle capacity billed |
| G4 | No downloaded credentials | Attached identities only; nothing to rotate, nothing to leak |
| G5 | Reproducible runs | Every job takes an explicit date/window and is safe to rerun |
| G6 | Provider portability | Moving clouds changes config and one Terraform module, not job or DAG code |
| G7 | Explicit environment context | One visible, repository-wide selector keeps every CLI command on development, testing, or production and prevents accidental cross-environment operations |
| G8 | Pluggable data services | Workloads can use multiple named local or cloud databases without embedding provider credentials, endpoints, or dialect assumptions in business code |
| G9 | Governed external integrations | Outside products connect through typed, testable adapters with environment isolation, least privilege, auditability, and explicit control of side effects |
| G10 | Command-line execution everywhere | Operators can launch, observe, and reproduce code in development, testing, and production without bypassing each environment's image, identity, data, or approval boundaries |
| G11 | Governed web access | The same console is deployed separately in each environment, authenticates through organizational SSO, and grants production capabilities only through explicit access groups |
| G12 | Consistent IDE workflow | Developers can use local desktop or browser-based IDEs against development, testing, and production context while preserving each environment's source, identity, data, and execution restrictions |

### Non-goals (explicitly deferred)

- Running on more than one provider *simultaneously* — portable is not the same
  as federated, and cross-cloud egress makes the latter expensive
- Shared multi-user notebook sessions / JupyterHub — the M12 web console supports
  multiple authenticated users, but notebooks remain single-user or per-user until
  a measured collaboration need justifies a dedicated isolation model
- Kubernetes — revisit only if a specific workload demands it
- A general-purpose provisioning framework — Terraform owns infrastructure, the CLI owns deploys
- Real-time / low-latency execution — this platform is for research and batch

---

## 2. Architecture

### Components

| Component | Sizing | Lifecycle | Responsibility |
|-----------|--------|-----------|----------------|
| Control node | Smallest instance | Always on | Airflow scheduler + API server. Orchestrates only — never computes |
| Metadata DB | Smallest managed Postgres | Always on | Airflow metadata **only**. No research data |
| Batch runner | Per-job sizing | Scales to zero | Where all real work executes (see provider mapping below) |
| Feed node | Small | Always on | Long-running websocket consumer, isolated from Airflow |
| Notebook node | Sized for comfort | Start/stop on demand | Interactive research |
| Web console | Serverless, scales to zero | Per environment | SSO-protected status, approved runs, logs, and narrowly scoped operations |
| Object storage | — | Durable | Parquet, artifacts, Airflow remote logs |

### Provider mapping

| Concern | GCP | AWS | Azure |
|---|---|---|---|
| Object storage | GCS (`gs://`) | S3 (`s3://`) | ADLS Gen2 (`abfs://`) |
| Metadata DB | Cloud SQL | RDS | Postgres Flexible Server |
| Batch runner | Cloud Run Jobs | Batch on Fargate | Container Instances |
| Registry | Artifact Registry | ECR | ACR |
| Secrets | Secret Manager | Secrets Manager | Key Vault |
| Workload identity | Attached service account | IAM role + instance profile | User-assigned managed identity |
| Shell without public IP | IAP tunnel | SSM Session Manager | Bastion |
| Airflow log sink | `gs://` | `s3://` | `wasb://` |

### What abstracts, and what does not

**Abstracts cleanly.** Storage (fsspec handles all three schemes identically),
config, secrets backend, remote logging, and the compose files — all
provider-neutral with no branching.

**Abstracts adequately.** Batch dispatch: one function per cloud in
`dags/_providers.py`, sharing a signature that a test enforces. No DAG contains
a provider branch.

**Does not abstract.** Terraform. IAM, networking and identity are different
models, not the same model with different names — a GCP per-resource IAM
binding, an AWS policy document attached to an assumable role, and an Azure role
assignment at a scope do not reduce to a common shape. Three parallel modules
emitting identical output names is the honest answer; a single parameterized
module would be unreadable and would plan badly.

**Leaks into operations.** The batch unit differs in kind: a Cloud Run Job is
mutable, an AWS Batch job definition is immutable (new revisions), and an Azure
Container Instance has no persistent definition at all. `ctl deploy` handles all
three, but the Azure path carries the image tag in the control node's env file
rather than in a definition.

### Execution model

```
                      ┌──────────────────┐
                      │  Managed Postgres│
                      │  (Airflow meta)  │
                      └────────▲─────────┘
                               │
   ┌───────────────┐    ┌──────┴──────┐    ┌──────────────────┐
   │ Notebook node │    │Control node │───▶│  Batch runner    │
   │  (on demand)  │    │ scheduler + │    │ (scales to zero) │
   └───────┬───────┘    │ api-server  │    └────────┬─────────┘
           │            └─────────────┘             │
           │                                        │
           │            ┌─────────────┐             │
           │            │  Feed node  │             │
           │            │ (always on) │             │
           │            └──────┬──────┘             │
           │                   │                    │
           └───────────────────┴────────────────────┘
                               │
                    ┌──────────▼──────────┐
                    │   Object storage    │
                    │  parquet · logs ·   │
                    │      artifacts      │
                    └─────────────────────┘
```

Airflow tasks **dispatch and poll**; they do not compute. Data moves between tasks
through storage paths, never XCom.

### Key decisions and their rationale

| Decision | Chosen | Rejected | Rationale |
|----------|--------|----------|-----------|
| Executor | LocalExecutor on control node | Celery, KubernetesExecutor | Control node only dispatches; distribution happens at the batch layer |
| Provider selection | Derived from `RP_STORAGE_URI` | Separate `RP_CLOUD` flag | One setting cannot disagree with itself; an explicit flag can |
| Provider SDKs | One stack per image, via build arg | All three in one image | Three SDK trees triple the image and conflict on shared deps |
| Compute | Serverless batch jobs | Fixed worker fleet | No idle spend, no capacity planning, per-job sizing |
| DAG distribution | Baked into image | git-sync, bucket sync | Immutable — makes scheduler/worker DAG disagreement structurally impossible |
| Shared state | Object storage | NFS / EFS / Filestore | Shared mutable filesystems become the bottleneck and the outage |
| Credentials | Attached service accounts | Downloaded JSON keys | Same code path locally and in cloud; nothing to rotate |
| Secrets | Secret Manager backend | Per-instance `.env` | N env files drift; one backend does not |
| Dependency mgmt | `uv` + committed lockfile | bare pip | Airflow's dep tree is brittle; a lockfile makes rebuilds deterministic |
| Environment selection | One global `ctl env` context | Per-command flags and hand-edited config pointers | Every environment-aware command resolves the same target, shows it clearly, and fails closed when selection or configuration is invalid |
| Database connectivity | Named, capability-aware database adapters | One global connection URL or a pretend universal SQL dialect | Multiple databases can coexist while transactions, migrations, consistency, and provider-specific behavior remain explicit |
| External-product connectivity | Typed product connector contracts and an explicit registry | Vendor SDK calls spread through jobs and DAGs | Authentication, transport, resilience, policy, schemas, and side effects remain reviewable and testable at one boundary |
| Command-line code execution | Environment-aware ephemeral batch runs | Copying code to long-lived hosts or executing through scheduler containers | Ad hoc work uses the same immutable image, identity, configuration, logging, and audit path as scheduled work |
| Human authentication | Organization SSO and MFA through IAP | Passwords stored by Jarvis | The identity provider owns passwords, recovery, MFA, and account lifecycle; Jarvis consumes a verified identity |
| Web environment boundary | One fixed deployment per environment | One privileged backend with a mutable environment dropdown | Navigation may link between environments, but each destination authenticates and authorizes independently inside its own project |
| IDE integration | Standard dev-container, SSH/IAP, Jupyter, and language-server protocols plus an SSO-protected browser IDE gateway | A Jarvis-specific cloud editor or unrestricted production shell | Desktop and browser IDEs share one reproducible workspace contract while production remains immutable and governed |

### Identity model

Four baseline identities, each minimally scoped — service accounts on GCP, IAM
roles on AWS, user-assigned managed identities on Azure:

- `sa-control` — submit batch jobs, read/write Airflow logs bucket, connect to Postgres
- `sa-job` — read/write data bucket, read secrets it needs
- `sa-feed` — write to data bucket, read feed credentials
- `sa-notebook` — read data bucket, write scratch prefix

No single account holds all permissions. M10 adds connector- and capability-specific
identities where external APIs require them; live execution authority is never added
to one of these baseline identities. M12 similarly gives the console's read, run,
and operational backends different identities instead of one web superuser.

---

## 3. Repository structure

```
infra/
├── README.md
├── pyproject.toml                 # packages ctl/ and jobs/; console_scripts entry point
├── uv.lock                        # committed — the reproducibility guarantee
├── .env.example                   # committed template; .env is gitignored
├── .gitignore
│
├── docker/
│   ├── Dockerfile                 # the one base image
│   ├── entrypoint.sh              # role dispatch
│   ├── airflow/
│   │   └── airflow.cfg            # env-var interpolated, no literals
│   └── jupyter/
│       └── jupyter_server_config.py
│
├── jobs/                          # task bodies — NO airflow imports
│   ├── __init__.py
│   ├── common/
│   │   ├── cloud.py               # the only file that names providers
│   │   ├── storage.py             # fsspec: one code path for all three
│   │   ├── config.py              # env parsing, one place
│   │   ├── harness.py             # date, idempotency, size check, marker
│   │   └── logging.py
│   ├── feed.py                    # long-running websocket consumer
│   ├── pull_ohlcv.py
│   ├── build_pnl.py
│   └── run_var.py
│
├── connections/                   # named database/data-service connections
│   ├── contracts.py            # adapter capabilities, transactions, and health
│   ├── catalog.py              # environment-bound aliases and non-secret metadata
│   ├── registry.py             # explicit, versioned adapter registration
│   └── adapters/               # PostgreSQL, DuckDB, warehouse, and provider adapters
│
├── integrations/                  # versioned boundary to external software
│   ├── contracts.py            # connector capabilities and typed request/result models
│   ├── registry.py             # explicit connector registration; no dynamic imports
│   ├── policy.py               # environment, account, and action authorization
│   ├── audit.py                # redacted request/result and reconciliation events
│   └── connectors/             # vendor-specific REST, websocket, FIX, or SDK adapters
│
├── console/                       # server-rendered web UI and narrow backend APIs
│   ├── identity.py             # verified IAP identity; never a password store
│   ├── authorization.py        # group/capability policy and deny-by-default checks
│   ├── audit.py                # actor, decision, request, run, and outcome events
│   └── views/                  # status, jobs, logs, artifacts, and approvals
│
├── workspace/                     # IDE/dev-container and remote-workspace contract
│   ├── devcontainer.json       # reproducible local/remote development image
│   ├── manifest.schema.json    # source, image, identity, data, and capability policy
│   └── extensions.lock         # reviewed, version-pinned IDE extensions
│
├── dags/                          # orchestration only — when and in what order
│   ├── _common.py                 # dispatch + verify, provider-neutral
│   ├── _providers.py              # one dispatch fn per cloud
│   ├── daily_pnl.py
│   ├── hourly_ohlcv.py
│   └── nightly_risk.py
│
├── compose/
│   ├── control.yml                # scheduler + api-server
│   ├── feed.yml                   # restart: always
│   └── notebook.yml
│
├── terraform/                     # three parallel modules, same outputs
│   ├── README.md                  # why they are not one module
│   ├── gcp/
│   ├── aws/
│   └── azure/                     # read azure/README.md before choosing it
│
├── ctl/                           # deploy and environment-management CLI
│   ├── __init__.py
│   ├── main.py                    # Typer app
│   └── commands/
│       ├── build.py
│       ├── deploy.py
│       ├── logs.py
│       └── shell.py
│
├── tests/
│   ├── test_jobs/                 # jobs are plain functions — easy to test
│   └── test_dags/                 # DAG import + structure validation
│
└── .github/workflows/
    ├── build.yml                  # build, tag with SHA, push
    └── test.yml
```

### The `jobs/` ÷ `dags/` split

The most important structural rule in the repo.

A module in `jobs/` is plain Python with a `main()` that reads config from the
environment and writes to object storage. It imports no Airflow. It can be run from
a terminal, from a notebook, or inside a batch container — which means a failing
task is debugged by running it directly, not by fighting the scheduler.

A module in `dags/` declares schedule, ordering, and retries. Nothing else.

### Entrypoint contract

```bash
#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  scheduler)   exec airflow scheduler ;;
  api-server)  exec airflow api-server ;;
  console)     exec python -m console ;;
  jupyter)     exec jupyter lab --ip=127.0.0.1 --no-browser ;;
  feed)        exec python -m jobs.feed ;;
  job)         shift; exec python -m "jobs.$1" "${@:2}" ;;
  *)           exec "$@" ;;
esac
```

One image, six roles. The batch runner invokes it as
`job run_var --date 2026-08-11`.

### Dockerfile layer order

Cache-optimal, cheapest-changing first:

1. `python:3.12-slim` base
2. System libs — `build-essential`, `libpq-dev`, `git`
3. `uv`
4. `pyproject.toml` + `uv.lock` → `uv sync --frozen`
5. Config files — `airflow.cfg`, jupyter config
6. `jobs/`, `dags/`, `ctl/` — changes most often, lands last

### Storage path convention

Decide this once, before writing any job:

```
gs://<bucket>/
├── raw/<source>/<dataset>/dt=YYYY-MM-DD/part-*.parquet
├── derived/<dataset>/dt=YYYY-MM-DD/part-*.parquet
├── artifacts/<job>/<run_id>/
└── airflow-logs/
```

Hive-style partitioning means DuckDB can read the whole history with a glob and
push partition filters down.

---

## 4. Build sequence

Ordered so that real work is possible early and each milestone is independently
useful.

### M1 — Image
Dockerfile, `pyproject.toml`, lockfile, entrypoint. **Done when:** all six roles
start locally under `docker run` and `uv sync --frozen` reproduces byte-identically
on a clean machine.

### M2 — Notebook + storage
Terraform for bucket, notebook instance, `sa-notebook`. Jupyter bound to
`127.0.0.1`, reached over `ssh -N -L 8888:localhost:8888`. **Done when:** a notebook
reads and writes parquet in the bucket with zero credential files on disk.

> Stop here and use it for real work for a week. Everything downstream is shaped by
> what actually annoys you at this stage.

### M3 — Orchestration
Managed Postgres, control node, `compose/control.yml`, one batch job definition, one
DAG with a single dispatch task. **Done when:** a scheduled DAG dispatches a batch
job, the job writes to storage, and the task fails loudly if the object is missing.

### M4 — Port the jobs
Move existing scheduled work into `jobs/` one module at a time, each with an explicit
date argument and idempotent output path. **Done when:** reruns are safe and produce
identical output.

### M5 — Feed node
Websocket consumer as its own always-on service, deliberately isolated from the
control node. **Done when:** an Airflow restart cannot interrupt the feed, and a feed
OOM cannot interrupt the scheduler.

### M6 — CI
Build on push, tag with git SHA plus moving `latest`, push to registry, layer caching.
Deploys pin to a SHA. **Done when:** rollback is a one-variable change.

### M7 — CLI
`build`, `deploy`, `logs`, `shell`, `run`. Written last, once the commands you
actually retype are known. Keep this operational surface small; environment
selection is added separately in M8 because every target-aware command depends on
it.

### M8 — Global environment toggle

Add one repository-wide environment selector for all environment-aware `ctl`
commands:

```bash
uv run ctl env use development
uv run ctl env use testing
uv run ctl env use production
uv run ctl env current
uv run ctl env list
```

The user-facing names map to the existing isolated infrastructure roots rather
than creating or renaming cloud environments:

| Selector | Infrastructure root | Runtime configuration |
|---|---|---|
| `development` | `dev` | `.runtime/dev-GROUP.env` |
| `testing` | `stage` | `.runtime/stage-GROUP.env` |
| `production` | `prod` | `.runtime/prod-GROUP.env` |

`dev`, `stage`, and `prod` remain accepted CLI aliases, but status and prompts
display the full user-facing name and the underlying root together. The selected
group is part of the same context so a switch cannot retain a configuration file
from another environment.

The selector is the single local source of truth for `plan`, `deploy`, `status`,
`doctor`, `logs`, `shell`, remote `run`, rollback, and migration commands. It is
stored in an ignored, mode-`0600` local state file and updates atomically. Jarvis
derives `RP_CONFIG_FILE` from that state; operators no longer hand-edit the root
`.env` to switch targets. Cloud credentials and Terraform inputs remain isolated
in each live root's `.env.live` and are never copied into selector state.

Switching context does not provision infrastructure, promote an image, migrate a
database, or deploy anything. Before saving a selection, Jarvis verifies that the
matching generated runtime configuration exists, is current, has the selected
group, and resolves to the expected Terraform root and cloud project. It prints
the environment, project, state prefix, region, storage location, database, and
image digest that subsequent commands will target.

Production selection requires an interactive confirmation naming `production`;
non-interactive automation must provide an explicit production-confirmation flag.
Every mutating command prints the selected environment before execution and keeps
its existing production approval gates. Ambiguous aliases, missing selection,
stale configuration, mismatched project suffixes, and conflicting legacy
`RP_CONFIG_FILE` values fail closed with remediation instructions.

**Done when:** unit tests cover names, aliases, atomic persistence, precedence,
group changes, stale and conflicting configuration, and non-interactive behavior;
integration tests prove that each selector resolves only its own Terraform state,
project, storage, database, and runtime configuration; production cannot be
selected or mutated without its required confirmations; the current environment
is visible in every environment-aware command; and the getting-started and
operations documentation use the selector instead of manual `.env` edits.

### M9 — Pluggable multi-database connectivity

Add a provider-neutral connection catalog that lets one workload use multiple named
databases or data services simultaneously. A logical alias such as `research`,
`reference`, `analytics`, `trading`, or `local-cache` resolves through the M8 global
environment to exactly one environment-owned connection profile. Business code asks
for an alias and required capabilities; it never parses a provider endpoint, embeds a
credential, or assumes that the Airflow metadata database is available for general
use.

Keep database and product/API plugins separate. Database adapters expose typed data
semantics such as query, transaction, bulk load, migration, snapshot, or change-feed;
M10 product connectors expose remote actions and events. Both reuse a common manifest
envelope for version, ownership, secret references, endpoint policy, health,
observability, and environment compatibility.

The initial supported path is deliberately narrow:

- local PostgreSQL and DuckDB for development and deterministic tests;
- PostgreSQL-compatible services including AWS RDS/Aurora PostgreSQL and GCP Cloud
  SQL, using attached/federated identity where supported and TLS everywhere;
- additional adapters for MySQL, SQL Server, Redshift, Snowflake, BigQuery, Azure
  Database services, key/value stores, or other engines only when a workload names
  the required semantics and contract tests.

Do not force unrelated engines behind a lowest-common-denominator SQL facade. Every
adapter publishes capabilities, transaction/isolation behavior, parameter style,
bulk-transfer support, schema and migration support, consistency guarantees, retry
safety, and driver/version requirements. A workload fails closed before execution if
its requested capability is unavailable. Provider-specific query or tuning features
remain explicit behind an adapter extension rather than leaking through generic
configuration.

Store non-secret profiles in reviewed environment configuration:

```toml
[connections.analytics]
adapter = "postgresql"
role = "read"
endpoint_ref = "analytics-primary"
database = "research"
secret_ref = "analytics-reader"
tls_mode = "verify-full"
```

The catalog stores aliases, adapter type, database/schema names, endpoint references,
classification, owner, allowed workload identities, read/write/admin capability,
network policy, and secret identifiers—never passwords, tokens, private keys, or a
rendered credential-bearing URL. Runtime credentials come from the selected
environment's secret manager or workload identity. Development, testing, and
production use different profiles and credentials; local profiles cannot be selected
by a remote production workload, and production profiles cannot be reached from a
development identity.

Support private IP, provider private endpoints, VPC peering, approved VPN paths, or a
reviewed egress proxy as appropriate. Endpoint/DNS allowlists, TLS certificate and
hostname verification, connection timeouts, bounded pools, statement timeouts,
read-only transactions, query-size/result limits, and cancellation are mandatory
production defaults. Direct public database exposure and TLS-disable switches are
rejected in testing and production.

Treat schemas and migrations as owned contracts. Each connection names one migration
owner, compatibility policy, backup/restore expectation, and data classification.
Application startup may verify compatibility but cannot silently migrate an external
database. Cross-database writes do not pretend to be atomic: use durable outbox/inbox,
checkpoint, or reconciliation patterns and document the source of truth. The existing
Airflow metadata database remains reserved for Airflow, while future trading state,
research metadata, vendor databases, and analytics warehouses receive separate
aliases, identities, retention, and recovery policy.

Expose redaction-safe commands:

```bash
uv run ctl db list
uv run ctl db describe analytics
uv run ctl db check analytics
uv run ctl db capabilities analytics
```

These commands always show the M8 environment, adapter and profile version, owner,
classification, effective non-secret endpoint identity, access mode, and health. They
never print credentials or accept a password on the command line. General production
SQL execution is not implied; any query UI or CLI must be separately authorized,
bounded, audited, and read-only by default.

Instrument pool saturation, connection and query latency, timeouts, retries,
failovers, replica lag, transaction failures, throttling, migration compatibility,
credential expiry, and cost. Emit lineage for governed reads/writes where practical,
including alias, schema/object, actor/workload, run ID, environment, and query/template
fingerprint without logging sensitive literals or result rows.

**Done when:** one job reads from two named databases in a single run without raw
credentials; the same contract passes against local PostgreSQL, an AWS RDS/Aurora
PostgreSQL test instance or equivalent, and GCP Cloud SQL; DuckDB supports the agreed
local subset; capability mismatch, public endpoint, invalid TLS, stale secret,
cross-environment alias, excessive pool/query limits, and unauthorized write tests
fail closed; credential rotation and database failover do not require a code change;
backup/restore and migration ownership are documented per durable connection; and no
adapter can access the Airflow metadata database as a general application store.

### M10 — General external-product connectivity

Create a provider-neutral `integrations/` boundary for connecting market-data
vendors, brokers, execution-management systems, portfolio/accounting tools, alerting
services, messaging and ticketing systems, file-transfer endpoints, SaaS tools, and
other outside software. Support REST, GraphQL, gRPC, websocket, FIX, SFTP, queue/topic,
and authenticated webhook transports without presenting them as identical. Jobs and
DAGs depend on typed Jarvis contracts, not vendor SDKs; product-specific
authentication, transport, request formats, schema mapping, error mapping, pagination,
rate limits, reconnect behavior, checkpoints, and reconciliation remain inside a
registered connector.

Each connector publishes a manifest containing its version, supported capabilities
(`read`, `stream`, `write`, `webhook`, and separately `execute`), required secret
references, allowed endpoint hosts, timeout and retry policy, idempotency support,
health check, and data-contract versions. Configuration selects a connector and an
account alias; it never contains a credential value. Connector dependencies are
locked into the image or an independently signed plugin artifact and may not be
downloaded dynamically by a production workload.

Provide a connector SDK that separates four reusable concerns without confusing
their authority: a product/domain contract, a transport client, an authentication
provider, and a schema mapper/codec. A Slack, Jira, GitHub, Salesforce, SFTP, market
data, broker, or internal HTTP connector may reuse HTTP/OAuth plumbing while keeping
its actions, payloads, limits, and audit semantics product-specific. Connector
registration is explicit and allowlisted; discovering an installed Python package
does not authorize it in production.

Support API keys, bearer tokens, OAuth 2 authorization-code and client-credential
flows, short-lived cloud identity, signed requests, SSH host keys, and mTLS as typed
credential strategies. OAuth callbacks and token stores are environment-specific;
refresh/access tokens are encrypted in the provider secret store, never returned to
the browser, and revoked during connector offboarding. A connector declares exactly
which strategy it accepts and cannot downgrade TLS, signature, audience, or host-key
verification through runtime arguments.

Support both shared service accounts and per-user external-product accounts without
installing a separate copy of connector code for each user. Model the latter as an
explicit `UserConnectionBinding` keyed by environment, immutable Jarvis subject,
connector, external tenant/organization, and user-chosen account alias. The binding
stores consented scopes, token metadata, ownership, status, and secret references,
but never token values. `account="mine"` resolves only a binding owned by the current
authenticated subject; callers may not supply another user's subject, and an
administrator may inspect metadata or revoke a binding without impersonating it.
The same signed connector and manifest run for every user, while credentials and the
intersection of Jarvis policy, connector capabilities, SaaS scopes, and the external
account's own permissions determine what each invocation can do.

Use OAuth 2 authorization code with PKCE and single-use, short-lived, session-bound
`state` for interactive SaaS authorization. Verify redirect URI, issuer, audience,
tenant, subject, and granted scopes before committing a binding. Encrypt refresh
tokens in the environment's provider secret store, expose them only to a narrow token
broker, rotate or refresh them under concurrency control, and never return access or
refresh tokens to the browser, notebook, CLI, IDE, logs, or connector-facing user
code. API-key products use the same binding model and write-only credential capture.
Reconnect, scope changes, product-side revocation, Jarvis logout, and organizational
offboarding have explicit semantics; disabling a Jarvis identity immediately blocks
new token issuance even if the upstream SaaS grant has not yet been revoked.

User bindings are server-side and therefore follow the user across machines after
Jarvis SSO; they are never synchronized through editor settings or copied credential
files. Bindings do not cross development, testing, or production. A production
binding requires production Jarvis access and connector approval, but possession of
a valid SaaS grant does not confer a Jarvis production capability. Conversely,
Jarvis never broadens the permissions granted by the external product.

The global environment selector from M8 resolves exactly one integration profile:

| Environment | External target | Allowed behavior |
|---|---|---|
| `development` (`dev`) | deterministic fake or recorded fixture server | no external writes; offline contract development |
| `testing` (`stage`) | vendor sandbox, certification system, or paper-trading account | end-to-end reads and explicitly enabled simulated writes |
| `production` (`prod`) | reviewed live account and production endpoint | least-privilege capabilities explicitly allowlisted per connector and identity |

Profiles, account identifiers, and endpoint metadata are versioned non-secret
configuration. Shared credentials live in the environment's secret manager under a
connector-specific workload identity; per-user credentials use subject-bound secret
references reachable only through the token broker. Development, testing, and
production use different credentials and accounts; startup fails if an endpoint,
account, binding, secret reference, certificate, project suffix, or selected global
environment crosses that boundary. Production egress is restricted to declared DNS
names or private endpoints where the provider supports it, with TLS verification
mandatory.

Do not silently attach an interactive user's authority to unattended work. A
scheduled or durable background job declares whether it uses a reviewed service
account or a delegated user binding. Delegated runs record the initiating subject,
binding, scopes, expiry behavior, and revocation checks; they fail closed when the
user is disabled, the grant expires, consent changes, or reauthentication is
required. Long-lived operational and trading workflows use dedicated service
identities unless a product and security review explicitly requires user delegation.

Support both outbound clients and authenticated inbound callbacks. Inbound webhooks
terminate at a small managed gateway rather than on the control, feed, or notebook
hosts; validate OIDC, mTLS, or signed payloads, enforce timestamp and replay windows,
assign an idempotency key, durably enqueue the normalized event, and return before
doing business work. Raw payload retention, redaction, quarantine, and replay rules
belong to the connector's data contract.

Cover pull, push, request/response, stream, file-drop, publish/subscribe, and webhook
delivery patterns. Long-running synchronization stores a cursor/checkpoint and source
version, emits normalized immutable events before side effects, and maintains a
dead-letter/replay workflow. Every data movement declares source, destination,
classification, field-level redaction rules, retention, and whether the product is an
authoritative source, replica, or notification-only sink. Bulk export, destructive
actions, cross-environment movement, and transmission of restricted fields require
separate capabilities rather than inheriting ordinary `write` access.

Trading or broker connectivity is read-only by default. Live execution is a distinct
`execute` capability that requires a dedicated service identity, production-only
account allowlist, instrument and venue allowlists, maximum order/notional/position
limits, market-hours and stale-price checks, idempotent client order IDs, a global
kill switch, and durable order-state reconciliation against the external source of
truth. Notebook, feed, webhook, and generic batch identities cannot submit live
orders. Enabling or changing execution policy is a reviewed configuration and IAM
change, not a runtime toggle, and every request, acknowledgement, fill, cancel,
reject, actor, code revision, and policy decision is written to an immutable audit
trail. This scaffolding does not turn Jarvis into a low-latency trading engine.

Expose `ctl integration list`, `describe`, `check`, and `test` commands. They always
display the globally selected environment and account alias, redact credentials and
sensitive payloads, and refuse a live write during health checks. Production
write/execute tests require a connector-defined non-economic certification action or
an independently reviewed procedure; there is no generic "send a small live order"
test.

Add `ctl integration init NAME` to scaffold a manifest, typed contract, fake server,
recorded-response fixtures, redaction policy, and contract-test suite. A connector
cannot advance from development to testing until offline tests pass, or from testing
to production until its sandbox/certification evidence, permissions, data-flow
review, credential rotation/revocation procedure, service owner, and incident runbook
are recorded.

Use a standard resilience envelope: bounded timeouts, retry only when the operation
is safe or idempotent, exponential backoff with jitter, rate-limit budgets, circuit
breaking, durable checkpoints, dead-letter quarantine, and structured metrics for
availability, latency, throttling, reconnects, schema failures, reconciliation
differences, and credential expiry. Logs and traces must never contain secrets,
authorization headers, full account identifiers, or unapproved payload fields.

**Done when:** reference REST/OAuth, webhook, file-transfer, and queue/topic
connectors plus a fake/sandbox trading connector exercise the SDK's distinct delivery
patterns; recorded contract tests and malformed-response tests run without network
access; testing proves secret, identity, endpoint, account, data-classification, and
environment isolation; webhook replay and duplicate delivery are safe; failure
injection covers timeouts, throttling, disconnects, partial responses, ambiguous write
outcomes, credential rotation, concurrent token refresh, expired consent, and
product-side revocation; two users can bind the same connector while neither can
discover, resolve, use, refresh, or revoke the other's credential; bindings work from
a second machine after SSO without copying a secret; scheduled jobs prove the declared
service/delegated identity and fail closed after user disablement; production health
checks are non-mutating; live
execution is proven impossible without every capability and policy gate; dashboards,
alerts, audit retention, onboarding, rotation, revocation, reconciliation, and
incident runbooks are documented before the first production connector is enabled.

### M11 — Environment-aware command-line code execution

Extend `ctl run` into the standard way to launch code in the environment selected by
M8. Support registered Jarvis jobs, importable Python modules, and approved image
entrypoints while passing arguments as an array after `--`, never through shell
string interpolation:

```bash
uv run ctl env use development
uv run ctl run job pull_ohlcv --date 2026-08-11
uv run ctl run module research.validate_data -- --date 2026-08-11

uv run ctl env use testing
uv run ctl run module research.validate_data --remote -- --date 2026-08-11

uv run ctl env use production
uv run ctl run job pull_ohlcv --remote --date 2026-08-11
uv run ctl run status RUN_ID
uv run ctl run logs RUN_ID
uv run ctl run cancel RUN_ID
```

The global selector is authoritative: every invocation prints the friendly
environment name, infrastructure root, cloud project/account, image digest,
configuration fingerprint, execution identity, resource class, and whether the run
is local or remote before starting. A command cannot override the environment with a
second flag, inherit a conflicting `RP_CONFIG_FILE`, or mix configuration and
credentials from different roots.

| Environment | Code source | Execution policy |
|---|---|---|
| `development` (`dev`) | current working tree or a selected image | local container by default; optional ephemeral development batch run; dirty code is allowed but clearly labelled and content-hashed |
| `testing` (`stage`) | clean commit packaged into a candidate image | ephemeral testing batch run using testing data, secrets, quotas, and sandbox integrations |
| `production` (`prod`) | approved, signed image digest already promoted through testing | ephemeral production batch run; no source upload, bind mount, inline `python -c`, stdin program, dynamic package install, or mutable tag |

Production accepts registered jobs and allowlisted module/entrypoint patterns only.
A genuinely novel production command must first be committed, reviewed, built,
scanned, signed, exercised in testing, and promoted as an immutable digest. The
runner never SSHes code to a control, feed, or notebook machine and never executes
inside a scheduler/API container. Interactive `ctl shell` remains a diagnostic tool,
not an alternate production code-delivery path.

Every remote run requires a named resource class, bounded timeout, concurrency and
cost quota, attached workload identity, and declared capability profile. Profiles
default to read-only data access and no external writes. Every M9 database alias and
its read/write capability, storage mutation, secret access, or an M10 connector's
`write`/`execute` capability must be explicitly granted to the registered job and
runner identity; a CLI argument cannot elevate those permissions. Production retains
its confirmation and protected-environment gates, and live trading execution retains
all additional M10 policy gates.

Assign every invocation a stable run ID and record the initiator, selected
environment, command/arguments with declared sensitive fields redacted, source
commit, dirty-content hash where permitted, image digest, configuration fingerprint,
input references, identity, capabilities, resource limits, timestamps, exit status,
and output manifest. Stream structured logs to the terminal while retaining them in
the environment's log store. Outputs go to a run-ID-scoped durable artifact prefix;
large inputs and outputs use object references rather than CLI payloads. Cancellation
is idempotent, propagates to the cloud batch service, and leaves enough metadata to
distinguish cancellation from failure.

Remote execution fails closed on a stale configuration, unsigned or unapproved
image, unavailable audit sink, missing resource limits, forbidden command, unknown
arguments, cross-environment URI, or unrecognized capability. Exit codes propagate
to the caller, and an interrupted client can reconnect with `status` and `logs`
without starting a duplicate run. Submission uses an idempotency key so retrying an
ambiguous CLI request cannot launch the code twice.

**Done when:** the same registered sample job runs from the command line in all three
environments; a general Python module runs from the development working tree and from
a testing candidate image; production proves that dirty/local/inline code, mutable
tags, cross-environment configuration, undeclared secrets, and unapproved external
writes are rejected; status, log streaming, cancellation, timeout, duplicate
submission, resource quotas, exit-code propagation, and durable output manifests are
covered by integration tests; and a retained run record can reproduce the exact code,
configuration, inputs, identity, and image used by a completed production run.

### M12 — SSO-protected, environment-isolated web console

Add a small `console` role to the same immutable Jarvis image and deploy it as a
scale-to-zero service in each existing GCP environment. Reuse the current projects,
Terraform roots, Cloud Run Jobs, storage, logs, secrets, workload identities, release
pipeline, and Airflow control plane. Do not introduce Kubernetes, a shared
cross-environment control plane, or a Jarvis user/password database.

Use separate origins with an environment fixed at deployment time:

```text
dev.jarvis.example.com   -> development project and configuration only
test.jarvis.example.com  -> testing/stage project and configuration only
prod.jarvis.example.com  -> production project and configuration only
```

The environment menu navigates to another origin; it does not mutate server-side
authority. The destination repeats authentication and authorization, and startup
fails if its hostname, project, state prefix, configuration fingerprint, service
accounts, storage, database, or external endpoints do not match its compiled
environment. Production receives a persistent visual banner and typed confirmation
for mutations.

Put every console deployment behind HTTPS and Identity-Aware Proxy. Google
Workspace/Cloud Identity, or an approved federated organizational identity provider,
owns usernames, passwords, MFA, recovery, disablement, and session policy. Jarvis
accepts only a verified signed identity assertion and never receives a password.
Restrict ingress so the application cannot be reached around IAP, validate assertion
issuer/audience/signature/expiry, and reject spoofed identity headers.

Model authorization with workload-specific access groups rather than one production
boolean:

| Access group | Capabilities |
|---|---|
| `jarvis-development-users` | Development status, logs, sandbox data, and development runs |
| `jarvis-testing-users` | Testing status and candidate/sandbox runs |
| `jarvis-production-viewers` | Production health, run history, redacted logs, and approved output metadata |
| `jarvis-production-runners` | Submit and cancel registered production workloads within M11 policy |
| `jarvis-production-operators` | Narrowly defined operational actions and reviewed rollback initiation |
| `jarvis-production-execution` | Separately approved M10 live-execution workflows; never implied by another group |

Membership is named, audited, reviewed regularly, and time-limited for production
where the identity platform supports it. Disabled users lose access through the
identity provider. Keep release, infrastructure, IAM, secret administration, and
production policy changes in their existing protected GitHub/Terraform workflows;
the console cannot grant roles or make itself more privileged.

Do not run all web operations through one powerful service account. Route read,
run, and operational APIs to separately protected backends with distinct IAP policies
and workload identities:

```text
/ and /api/read/*  -> console-view identity; status and redacted metadata only
/api/run/*         -> console-run identity; registered M11 batch submissions only
/api/operate/*     -> console-operator identity; narrow approved operations only
```

Cloud IAM remains the enforcement boundary beneath application checks. A compromised
read backend must not be able to submit work, and a runner must not deploy images,
change IAM, retrieve arbitrary secrets, or gain M10 `execute` authority. Browser
arguments cannot select a different identity or capability profile.

The console is a web client of the same contracts as `ctl`, not a second control
plane. It shows the M8 environment identity; uses M11 for job selection, validation,
idempotent submission, status, logs, cancellation, and output manifests; shows M9
database and M10 product-connector health/capability metadata without exposing
credentials. The first
release is read-only plus approved job submission. Deployment, infrastructure
mutation, raw shell access, arbitrary production code, and live trading remain
outside the general-purpose UI.

Add a **My Connections** surface backed by M10, with connect, reconnect, status,
external tenant/account, granted-scope display, last-use metadata, and revoke actions.
OAuth initiation and callback endpoints run behind the same environment-fixed origin,
bind the grant to the verified Jarvis subject and browser session, and cannot accept
an environment or subject override from form data. Credential entry is write-only;
the UI may show redacted metadata but can never retrieve a stored API key or token.
Shared service accounts appear separately and only to users allowed to invoke them.
Changing scopes, selecting production, or enabling a write/execute capability follows
M10 review and reauthentication rules rather than being a self-service toggle.

Keep the Airflow API server and metadata database private. If the native Airflow UI
is later exposed, protect it independently with IAP and an Airflow 3 auth manager;
Airflow roles govern Airflow resources only and never substitute for Jarvis/cloud
authorization. Do not turn the existing notebook VM into a shared multi-user host.
Launch separate per-user notebook sessions or retain the current single-user workflow
until JupyterHub and user-level workload isolation are explicitly approved.

Use short sessions, secure/HTTP-only/same-site cookies, CSRF protection, strict CSP,
origin checks, request-size limits, rate limits, reauthentication for sensitive
production actions, dependency scanning, and accessible server-rendered pages. Do
not place cloud access tokens or durable credentials in browser storage. Redact
secrets, authorization headers, sensitive arguments, and full account identifiers
from HTML, logs, traces, errors, and analytics.

Write immutable audit events for login, logout, authorization decisions, denied
requests, group-derived role, environment navigation, job submission/cancellation,
operational actions, approvals, run IDs, image/configuration fingerprints, and
outcomes. Correlate application events with IAP, Cloud Audit Logs, M11 run records,
and release evidence. Authentication or audit subsystem failure blocks mutations but
may retain a deliberately defined read-only status page.

**Done when:** one promoted console image runs independently in development, testing,
and production; all approved users can enter development while only explicit groups
can reach or act in production; authorization-matrix tests cover every route/group/
environment combination; direct-ingress, forged-header, CSRF, session fixation,
OAuth login-CSRF, callback replay, redirect manipulation, cross-user binding,
disabled-user, stale-membership, privilege-escalation, confused-deputy, and
cross-environment tests fail closed; read, run, and operator identities cannot use
one another's permissions; a web-submitted sample job produces the same M11 record as
the CLI; a user can connect and revoke a sandbox SaaS account and use that binding on
a second machine without copying credentials; no password or durable cloud credential
reaches browser storage or user code; and access review,
incident response, group ownership, break-glass, session revocation, and rollback
runbooks are exercised before production enablement.

### M13 — Environment-aware IDEs and isolated workspaces

Let users work with Jarvis through VS Code, JetBrains IDEs, Zed, or another editor
that supports standard dev-container, remote SSH, Jupyter-kernel, or language-server
protocols, and through a browser-based IDE opened from an authenticated HTTPS URL.
Jarvis owns a reproducible workspace contract and connection commands, not
a proprietary editor. Desktop and browser clients use the same workspace policy,
runtime image, source, identity, storage, and execution contracts. The M8 global
environment selector determines the target and every IDE surface displays the
friendly environment name, cloud project/account,
source revision, image digest, configuration fingerprint, user identity, and effective
capabilities.

Expose a provider-neutral workflow:

```bash
uv run ctl env use development
uv run ctl ide open --ide vscode

uv run ctl env use testing
uv run ctl ide start --ide jetbrains --ttl 4h
uv run ctl ide status

uv run ctl env use production
uv run ctl ide open --ide zed --mode inspect
uv run ctl ide stop
```

Add `ctl ide open --ide browser` to create or reconnect to an authorized workspace
and open its HTTPS URL. The M12 console provides equivalent start, open, status,
and stop actions. Each environment has its own fixed IDE origin, for example
`ide.dev.jarvis.example.com`, `ide.stage.jarvis.example.com`, and
`ide.prod.jarvis.example.com`; each workspace route is bound server-side to its
owner and environment. URLs contain no credentials, bearer tokens, or signed
access grants. Opening a copied link requires fresh authorization and never grants
another user access to the owner's workspace.

Qualify at least one maintained browser IDE implementation in an ADR before
implementation; candidates include code-server or OpenVSCode Server. Check the
selected release's license, supported browsers, extension compatibility, update
policy, authentication integration, and HTTP/WebSocket behavior. A browser IDE
does not imply that every desktop extension or JetBrains product works in a
browser. Document the supported client/version matrix and limitations; preserve
the desktop VS Code and JetBrains connection paths.

The three environments deliberately provide different IDE authority:

| Environment | Workspace and source | Permitted behavior |
|---|---|---|
| `development` (`dev`) | Local dev container or per-user remote workspace from the current working tree or chosen image | Full edit, test, debug, local terminal, approved development databases/products, and optional M11 development runs; dirty state is visible and content-hashed |
| `testing` (`stage`) | Ephemeral per-user workspace from a clean candidate commit and image | Edit on a user branch, test and debug against testing data/sandboxes, and submit M11 testing runs; no production credential or endpoint access |
| `production` (`prod`) | Read-only inspection workspace pinned to the deployed signed digest and exact source revision | Browse code/config metadata, inspect redacted logs/status, query explicitly approved read-only M9 aliases, and submit only registered M11 production jobs; no arbitrary terminal, source upload, package install, direct file mutation, or connector write/execute authority |

An environment switch creates or connects to a different workspace; it never retargets
an existing IDE process while keeping its terminals, kernels, forwarded ports, or
credentials. Production mode uses a separate IDE window and profile with a persistent
visual warning. Saving a production file creates a local patch or branch for normal
review and promotion; it never changes a deployed filesystem or running container.
Edits made in a testing workspace may run workspace-local tests, but shared testing
execution still requires a new clean candidate image through the M11 path.

Use the same immutable Jarvis image, dependency lock, Python interpreter, formatters,
linters, test commands, type checker, and Jupyter kernel in notebooks, CLI jobs, CI,
and IDE workspaces. A versioned workspace manifest binds image digest, source policy,
extensions, resource profile, environment, allowed M9 database aliases, M10 product
capabilities, M11 commands, forwarded ports, storage mounts, and maximum lifetime.
Unknown keys or unavailable capabilities fail before workspace creation.

Remote development and testing workspaces are per-user and disposable. Give each a
short-lived user-bound identity, isolated scratch prefix/disk, CPU/memory/storage
quota, idle shutdown, absolute TTL, and cost labels. Durable source belongs in Git;
durable research output belongs in governed storage. Do not share a Unix account,
home directory, SSH key, notebook filesystem, cloud credential, or language-server
process between users. Workspace deletion revokes its identity and removes ephemeral
disks after the declared recovery window.

Connect through IAP/SSO or the provider equivalent without a public workspace IP.
Bind the tunnel to the selected workspace and user; allow only declared IDE/Jupyter
ports; require explicit approval for additional forwarding; and block arbitrary
reverse tunnels. Git authentication is the individual's short-lived credential in
development/testing. Production inspection workspaces contain no Git write credential
and cannot push, merge, deploy, or modify IAM.

Browser access uses an HTTPS gateway protected by organizational SSO, MFA, and
IAP, with verified identity assertions and no direct public workspace endpoint.
Authorize every HTTP request and WebSocket connection for the selected workspace,
user, environment, and capability; enforce origin checks, CSRF protection on
mutations, secure HTTP-only cookies, bounded sessions, and request/connection limits.
The gateway must not become an arbitrary reverse proxy or port-forwarding service.
Expose approved application previews only through separately authorized routes.
Do not give the browser cloud credentials or store access tokens in browser storage.
Sign-out, user disablement, access revocation, and workspace expiry must terminate
or revalidate active connections within a documented maximum revocation interval.

The browser IDE backend runs inside the per-user workspace boundary, separately
from the M12 console and its credentials. A browser IDE terminal is permitted only
under the development/testing workspace policy. Production inspection requires
server-side denial of command execution, write APIs, terminals, tasks, debug
adapters, and extension-based escape paths; hiding controls in the UI is insufficient.
If the selected browser IDE cannot enforce that profile, provide a dedicated
read-only source/log viewer for production and keep the general IDE disabled there
until a conforming implementation is qualified.

Pin and review IDE extensions in `workspace/extensions.lock`. Testing and production
cannot install extensions or language servers dynamically from a marketplace. Scan
extensions and dev-container features as supply-chain inputs, record checksums and
licenses, and prevent them from reading secrets or contacting undeclared endpoints.
Local developer-only extensions remain outside the trusted workspace and receive no
automatic production authority.

Credentials are resolved only when an approved operation needs them and are never
written into editor settings, project files, terminal history, extension storage,
kernel connection files, or synchronized preferences. IDE database explorers must use
M9 aliases and capability policy rather than raw connection strings. Integrated tools
for outside products use M10 and inherit its redaction, sandbox, export, and side-effect
controls. IDE terminals invoke M11 and cannot bypass its image, command, resource,
audit, database, or connector gates.

Audit workspace create/connect/stop/expiry, actor, environment, source and image,
effective capabilities, port forwarding, M11 submissions, and production inspection
access without recording source keystrokes or ordinary file contents. Provide
`ctl ide doctor` to verify identity, selected environment, local prerequisites,
workspace/image/config drift, extension lock, tunnels, quotas, and cleanup state.
The M12 web console may show workspace status and offer safe start/stop/deep links,
but it cannot broaden the workspace's authority. For browser workspaces, doctor
also checks origin/certificate configuration, gateway identity and routing, backend
reachability restrictions, browser IDE version, and HTTP/WebSocket readiness.
Closing a browser tab or losing a connection does not stop a submitted M11 job;
interactive workspaces remain subject to idle timeout and absolute TTL. Reconnect
to the same live authorized workspace, save source in Git, and recover files under
the declared storage policy; do not promise survival of unsaved editor buffers.

**Done when:** the documented VS Code and JetBrains paths complete an edit-test-debug
loop in development and testing, and a third standards-compatible IDE passes the core
connection contract; at least one qualified browser IDE completes the same loop
through an SSO-protected URL in each supported browser, with console/CLI launch,
HTTP/WebSocket reconnect, save/reopen, approved preview routing, and workspace
stop/expiry verified; unauthenticated access, copied cross-user links, forged identity,
direct-backend access, cross-origin requests, and cross-environment routing are denied;
revocation affects existing connections within the declared interval; browser IDE
image/extension upgrades and rollback preserve saved source and workspace policy;
separate users cannot see each other's source, scratch, kernels, processes, ports,
or credentials; closing a client does not orphan an unbounded
workspace; idle/TTL cleanup and identity revocation are proven; an environment switch
cannot reuse terminals or tokens; production is pinned to the deployed source/image
and rejects file writes, arbitrary terminals, package/extension installation, raw
database URLs, undeclared tunnels, and M10 write/execute calls through both desktop
and browser surfaces, using the dedicated viewer fallback where needed; and an
approved M11 job submitted from an IDE produces the same audit/run record as CLI
and web submission.

---

## 5. Operational invariants

Design against these from the start; each has a cheap prevention and an expensive cure.

**Silent partial failure.** With remote dispatch, a task can report success because
the job was *submitted*. Always check the job's exit code, and assert the expected
output object exists with a plausible size before downstream tasks run.

**Image drift across roles.** All roles must run the same tag. Write one SHA to one
place that every compose file and job definition reads. Mismatched tags produce
failures that masquerade as data bugs.

**XCom misuse.** XCom passes through the metadata DB. Small scalars only — a path
string, a row count. Never a dataframe.

**Not everything is a DAG.** Airflow schedules work with a discrete start and end. A
process meant to hold a connection open indefinitely is a service. Forcing it into
Airflow yields tasks that look successful while the connection is dead.

**Idempotency.** Every job takes an explicit date/window and overwrites its output
path deterministically. Reruns will be constant.

**Wrong-environment execution.** A command that silently inherits a stale config
pointer can deploy, query, or migrate the wrong environment. Resolve every
environment-aware command through the global selector, display the complete target
before execution, reject conflicting overrides, and require an additional explicit
confirmation for production.

**External side effects.** A retry, stale environment selection, leaked credential,
or ambiguous timeout can turn an integration failure into duplicate or unauthorized
external actions. Treat connector reads, writes, and live execution as different
capabilities; bind each to an environment, identity, account, and policy; reconcile
ambiguous results before retrying; and keep live execution disabled unless explicitly
reviewed and enabled.

**Ad hoc code bypass.** Copying a script to a production host or evaluating inline
code bypasses image provenance, testing, resource limits, and audit evidence. Route
command-line execution through the environment-aware runner, permit working-tree code
only in development, and require the tested signed digest for production.

**Web confused deputy.** A single backend that can act in every environment or under
one broad service identity can turn an authorization bug into production compromise.
Deploy the console separately per environment, authenticate each destination again,
split read/run/operate backends and identities, and keep privileged release, IAM,
secret, and live-execution authority outside the general console.

**IDE authority leakage.** Retargeting one editor process across environments can
carry terminals, kernels, forwarded ports, extension state, or credentials into the
wrong boundary. Use a separate per-environment workspace and IDE profile, recreate
identity on every connection, and make production an immutable inspection and
approved-run client rather than a remote administrative shell.

---

## 6. Open questions

- [ ] Which provider is primary. All three are scaffolded, but Azure's batch
      path is materially weaker (Container Instances, slow cold start) — see
      `terraform/azure/README.md`
- [ ] Retention policy for `raw/` — lifecycle rules to cold storage after N days?
- [ ] Alerting destination on DAG failure — email, or something with an actual pager?
- [ ] Whether `dags/` + `jobs/` eventually split into their own repo, separate from
      infrastructure. Defer until the infra stops changing
- [ ] Backup posture for the metadata DB — automated snapshots are likely sufficient
      given all real data lives in object storage

---

## 7. Escape hatches

Signals that a decision above should be revisited, and what to do:

| Signal | Change |
|--------|--------|
| Azure becomes primary and ACI cold starts hurt | Container Apps Jobs via a `BashOperator` wrapper, or AKS + `KubernetesPodOperator` |
| Batch cold-start latency dominates run time | Move to a warm fixed worker pool (Celery + managed Redis) |
| A workload needs GPUs or exotic hardware | Kubernetes with per-task resource requests (managed/Autopilot) |
| More than one person needs notebooks | JupyterHub, or per-user notebook instances behind IAP |
| Control node saturates on scheduling | Split scheduler and API server; scale Postgres before anything else |
