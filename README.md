# Jarvis

Jarvis is a self-hosted research and batch-computing platform built around one
container image. The same Python environment runs Jupyter sessions, scheduled
Airflow workflows, incremental database feeds, and elastic batch jobs on Google Cloud,
AWS, or Azure.

> [!IMPORTANT]
> Jarvis is an early-stage reference implementation, not a turnkey production
> service. Several data adapters are placeholders and the Terraform modules
> expect existing private networking. Review [Production readiness](#production-readiness)
> before deploying it with sensitive data or critical workloads.

## Why Jarvis

- **One image, five workload roles:** scheduler, API server, notebook, feed, and
  job, plus a one-off release migrator from that exact image.
- **Portable jobs:** `jobs/` modules run from a terminal, notebook, scheduler,
  or batch service without importing Airflow.
- **Elastic compute:** Airflow dispatches work; it does not perform the work.
- **Provider-neutral storage:** fsspec provides one path for GCS, S3, and ADLS.
- **Reproducible releases:** dependencies are locked and production images use
  immutable Git SHA tags.
- **Keyless cloud access:** deployed roles use attached workload identities.

The pinned [Marimo runtime skeleton](docs/adr/0002-marimo-runtime.md) is also
available alongside Jupyter. Service deployment, shared-storage supervision,
browser gates and both-format research templates are implemented. The
[JPR-030 technical and owner acceptance](docs/notebook-pilot.md) remains open;
both mandatory five-day pilots were
[withdrawn on December 28](docs/pilot-requirement-removal-2026-12-28.md). See the
[notebook fixture](examples/notebook-runtime/README.md).

## Architecture

```text
 Notebook ───────┐                         ┌─ GCP Cloud Run Jobs
 Feed ───────────┼── Object storage       ├─ AWS Batch
 Batch jobs ─────┘                         └─ Azure Container Instances
                         ▲
                         │
                 Airflow control node ─── Managed PostgreSQL
                  (dispatch and polling)     (metadata only)
```

`RP_STORAGE_URI` selects the provider:

```dotenv
RP_STORAGE_URI=gs://my-bucket
RP_STORAGE_URI=s3://my-bucket
RP_STORAGE_URI=abfs://research@account.dfs.core.windows.net
```

See [Architecture](docs/architecture.md) for component boundaries, execution
flow, storage conventions, and the provider comparison.

## Quick start

The installed terminal interface is now available as `jarvis` and `ctl start`.
Use the [installed startup guide](docs/terminal-start.md) for the reviewed
wheel/constraints installation, target setup, private login, reconnect/stop and
production inspection. Platform/release qualification limits remain explicit.
For a configured managed Hub target, `jarvis --remote --open jupyter` or
`jarvis --remote --open marimo` opens the selected workspace after readiness
checks. Add `--no-browser` or `--json` for a credential-free headless URL.
Production editors are disabled; optional local Airflow is a separate slice.

For a local research terminal, with Docker running in Linux-container mode:

```bash
./jarvis
```

The launcher builds the image on first use and reuses it afterward. Files under
`/data/notebooks` persist in the `jarvis-work` Docker volume. Type `exit` to end
the session; use `./jarvis --rebuild` after changing runtime code or dependencies.
This local convenience works in macOS/Linux shells and WSL with Docker integration.
Full release qualification and additional startup/client capabilities remain
required in the [terminal startup plan](docs/terminal-start-project-plan.md).

Follow [Getting started](docs/getting-started.md) to run the synthetic
first-result example, inspect its expected metrics and retain the result.
The local launcher needs Git and Docker; host Python and uv belong to the
contributor setup.

Choose the path for your task:

- **Use Jarvis:** [Getting started](docs/getting-started.md), then
  [notebook workflows](docs/notebook-workflows.md).
- **Contribute to Jarvis:** [Contributing](CONTRIBUTING.md), the
  [generated toolchain baseline](docs/build-environment.md), and the optional
  [local database example](docs/local-database-example.md).
- **Operate Jarvis:** [Operations](docs/operations.md),
  [declarative configuration](docs/declarative-configuration.md), and the
  [release policy](docs/release-policy.md).

Market-data jobs require approved logical dataset mappings, versioned contracts
and publication manifests. See [data access](docs/data-access.md) before using
real sources. The synthetic example needs no vendor or cloud credentials.

## Repository map

```text
jobs/             provider-neutral jobs and shared runtime code
dags/             Airflow scheduling, dispatch, and output verification
compose/          control, feed, and notebook service definitions
docker/           shared image and role-dispatch entrypoint
terraform/        parallel GCP, AWS, and Azure modules
ctl/              build, plan, migrate, deploy, inspect, rollback, and run commands
tests/            architecture, job, provider, and DAG checks
config/           provider-neutral ownership and runtime configuration contracts
docs/             setup, design, notebook, and operations guides
```

## Documentation

[Research governance and observability](docs/research-governance.md) adds an
individual database authority, classified/approved exports and a scoped research
status CLI; staging/provider/production evidence boundaries remain explicit.

- [Getting started](docs/getting-started.md)
- [Architecture](docs/architecture.md)
- [Notebook storage and cross-machine workflows](docs/notebooks.md)
- [Deployment and operations](docs/operations.md)
- [CI and release trust boundary](docs/release-automation.md)
- [Release policy and maintenance windows](docs/release-policy.md)
- [Release evidence record](docs/release-record.md)
- [Staging image publication and live batch validation](docs/staging-publication.md)
- [Runtime secrets](docs/runtime-secrets.md)
- [Declarative runtime configuration](docs/declarative-configuration.md)
- [Data ownership contract](docs/data-ownership.md)
- [Cloud/local data-access plugins](docs/data-access.md)
- [Data contracts, snapshots and publication gates](docs/data-contracts.md)
- [Backfill exercises and recovery](docs/backfills.md)
- [Reproducible research workflow](docs/research-workflow.md)
- [Immutable reports, deterministic result cache and retention](docs/research-publication.md)
- [Service objectives and error-budget policy](docs/service-objectives.md)
- [Platform metric export and delivery verification](docs/platform-metrics.md)
- [Dashboards, alert policies and deferred paging gates](docs/dashboards-alerts.md)
- [Recurring synthetic canaries and activation](docs/synthetic-canaries.md)
- [Operational incident runbooks](docs/operational-runbooks.md) and [private incident record template](docs/incident-record.md)
- [Isolated failure drills and live qualification matrix](docs/failure-drills.md)
- [Operating cadence and UTC calendar](docs/operating-cadence.md), [private review record](docs/operating-review-record.md)
- [Governed notebook and research data access](docs/analysis-access.md)
- [Named resource classes, quotas and benchmarks](docs/resource-classes.md)
- [Locked research profiles and managed compute](docs/research-profiles.md)
- [Individual notebooks, isolation and recovery](docs/research-tenancy.md)
- [Derived-job models, validation and replay](docs/derived-jobs.md)
- [Incremental database consumption and recovery](docs/incremental-consumption.md)
- [Recovery drills](docs/recovery-drills.md)
- [Supported build environment](docs/build-environment.md)
- [Staging identity and storage bootstrap](docs/gcp-staging-foundation.md)
- [End-to-end staging GitHub OIDC sign-in](docs/staging-oidc.md)
- [GCP host-image build and replacement](docs/host-images.md)
- [GCP service supervision and recovery drills](docs/service-supervision.md)
- [Airflow database migration workflow](docs/database-migrations.md)
- [Transactional deployments and rollback](docs/transactional-deployments.md)
- [Production boundary decision](docs/adr/0001-production-boundaries.md)
- [Production functionality plan](PRODUCTION_PLAN.md)
- [Both-editor research and migration](docs/notebook-workflows.md)
- [Marimo alongside Jupyter: survey and delivery plan](docs/marimo-project-plan.md)
- [Live Marimo dashboard publishing plan](docs/marimo-dashboard-project-plan.md) (required; fixed-host qualification retained; technical/client/provider and owner acceptance open)
- [Dashboard owner publication and release management](docs/dashboard-release-management.md) (native publication, load and registry/controller recovery qualified)
- [Mandatory research delivery matrix](docs/required-research-delivery-plan.md)
- [Integrated team research delivery plan](docs/team-research-project-plan.md) (P11 / TEAM-001/002 source merged; TEAM-003 synthetic reference capabilities implemented; deployed qualification pending; TEAM-004–008 planned)
- [Approved revision-checked agent source editing and recovery](docs/agent-editing.md) (TEAM-003 second slice; review and deployed qualification pending)
- [Approved bounded synthetic kernel execution](docs/agent-kernel.md) (TEAM-003 third slice; review and deployed qualification pending)
- [Approved synthetic durable-run submission and recovery](docs/agent-runs.md) (TEAM-003 fourth slice; synthetic provider qualification)
- [Scoped synthetic repository and draft-PR broker](docs/agent-repository.md) (TEAM-003 fifth slice; exact approval and non-replaying recovery)
- [Approved synthetic agent inspection and Codex adapter](docs/agent-connection.md) (TEAM-003 first slice; later actions and deployed qualification pending)
- [Versioned research records, templates and exact evidence](docs/research-records.md) (TEAM-002; review and deployed qualification pending)
- [Opt-in project hub, owned workspaces and exact reviewed reports](docs/project-hub.md) (TEAM-001 in progress)
- [Desktop/browser IDE version survey and required delivery plan](docs/ide-integration-project-plan.md)
- [Terminal-first environment startup plan](docs/terminal-start-project-plan.md) (planned; one-command start/resume and client opening)
- [Optional Tailscale access backend plan](docs/tailscale-access-project-plan.md) (TS-001–006; planned, qualification pending)
- [Usability and efficiency survey/delivery plan](docs/usability-efficiency-project-plan.md) (P12 / UX-001–012; required, planned)
- [Further efficiency, speed and security survey](docs/efficiency-security-survey-2027-01-01.md) (prioritized findings, offline probes and existing-plan crosswalk)
- [Further efficiency and security delivery plan](docs/efficiency-security-project-plan.md) (P12 / ES-01–07 and P14 / SS-01–07; required, planned)
- [Measured research performance plan](docs/performance-efficiency-project-plan.md) (PERF-001–009; planned, benchmarking required)
- [Airflow research and console/hub integration plan](docs/airflow-research-integration-project-plan.md) (AF-001–006; required, planned)
- [Reusable SaaS connectors, direct market-data APIs and warehouse ingestion plan](docs/connectors-ingestion-project-plan.md) (P13 / CONN-001–012; required, planned; Snowflake, BigQuery, Redshift and Databricks SQL)
- [Local/shared-file and Excel data ingestion plan](docs/file-ingestion-project-plan.md) (CONN-009–012; required, planned; CSV/TSV, Parquet, JSON/JSONL and Excel; workbook/VBA boundaries)
- [Required macOS, Windows and Linux delivery plan](docs/cross-platform-delivery-plan.md) (planned; qualification pending)
- [Terraform provider guide](terraform/README.md)
- [Contributing](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## Design invariants

1. `jobs/` never imports Airflow.
2. Provider branching is confined to `jobs/common/cloud.py` and
   `dags/_providers.py`.
3. Jobs write data before their success marker.
4. Raw and derived market-data inputs use database plugins; object storage holds
   durable artifacts and backups. Compute is disposable.
5. Deployed services use the same immutable image tag.

Tests enforce the first three invariants.

## Production readiness

Phase 7 has started with AWS worker and image-revision contract tests. The
[provider capability matrix](docs/provider-capabilities.md) records current
qualification: GCP has staging evidence with open acceptance gates; AWS and Azure
remain experimental. See the [AWS runtime guide](terraform/aws/README.md) for the
required image and shared-ledger configuration.

Before production use, address [the readiness findings](ADVERSARIAL_REVIEW.md):

- implement and validate the market-data and feed adapters;
- provide private networking and remote Terraform state;
- configure least-privilege identities and provider secret stores;
- add backups, restore tests, monitoring, alerts, and runbooks;
- execute the live notebook replacement-host restore drill and retain its evidence;
- validate resource sizing, retention, recovery objectives, and cost controls.

Azure currently uses Container Instances rather than Container Apps Jobs; read
[the Azure notes](terraform/azure/README.md) before selecting it.

## License

Copyright (c) 2026 Joshua Myers. All rights reserved.
Jarvis is proprietary software. See [LICENSE](LICENSE) for terms.

Host controllers can install `uv sync --frozen --extra dev` without Airflow.
Use `--extra client-gcp`, `--extra client-aws` or `--extra client-azure` for host
SDKs; use the existing provider extra (`gcp`, `aws`, `azure`) for the full Linux
runtime. See [native controller support](docs/cross-platform-delivery-plan.md)
for Windows path, file-permission and Docker Desktop requirements.

Marimo deployment, authenticated readiness, shared storage, shell/log access and
image/configuration rollback are described in [Marimo operations](docs/marimo-operations.md).
