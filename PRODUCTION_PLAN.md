# Jarvis production functionality plan

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](docs/pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

Status: active — see phase-level implementation and live acceptance records.
Scope updated: 2027-01-01 — required scope now includes further efficiency/speed
improvements (P12 / ES-01–07), security strengthening (P14 / SS-01–07), reusable
SaaS connectors, direct vendor market-data ingestion, local/shared-file ingestion
and Snowflake/BigQuery/Redshift/Databricks ingestion (P13 / CONN-001–012). File
inputs include CSV/TSV, Parquet, JSON/JSONL and Excel worksheet/table data.
Existing terminal, usability/scheduling (P12 / UX-001–012, AF-001–006), research,
dashboard, team-platform, IDE
and cross-platform requirements remain. All ES/SS work is required and planned.
P13 replaces the database-only target boundary; current runtime support remains
database-only until new paths qualify. See phase status for implementation and
acceptance.
Prepared: 2026-09-16
Reference reviewed: [`sixtycapital/infrastructure`](https://github.com/sixtycapital/infrastructure/tree/b6da17b68b9a2be41dbfa616506b70e30ce62c6e), tag `3.4.1`

## 1. Objective

Take Jarvis from a sound multi-cloud scaffold to a production research and batch
platform with the useful operating capabilities demonstrated by Sixty Capital's
infrastructure:

- repeatable cloud-environment creation;
- a shared, reproducible research and production image;
- durable object storage with explicit lifecycle policies;
- managed Airflow metadata storage and remote task logs;
- isolated, elastic compute classes for small and large workloads;
- secure notebook, scheduler, feed, and batch execution;
- reusable SaaS connections, direct market-data vendor acquisition, and governed
  database/warehouse ingestion with resumable sync and reproducible publications;
- an integrated team workflow connecting projects, questions, evidence, people,
  agent harnesses, notebooks, IDEs, Git/GitHub and published research;
- automated image delivery and repeatable deployment; and
- documented monitoring, recovery, and day-two operations.

The reference repository is a capability baseline, not an implementation template.
Its reviewed revision dates from 2019 and uses Python 3.7, Airflow 1.10, mutable
deployment tags, broad default-service-account permissions, in-cluster Redis, and
an unauthenticated Airflow webserver. Jarvis must deliver equivalent or better
functionality using its current security and architecture constraints.

## 2. Scope and decisions

### Decisions to adopt

1. **GCP is the first production provider.** It is the shortest path to validated
   parity with the reference. AWS and Azure retain their current interfaces, but
   production parity follows the GCP release rather than blocking it.
2. **Do not introduce Kubernetes or Celery for parity alone.** Cloud Run Jobs provides
   the elastic worker tiers that the reference implemented with GKE node pools and
   32 Celery workers, while retaining scale-to-zero and simpler failure isolation.
3. **Use separate GCP projects for `dev`, `stage`, and `prod`.** This replaces the
   reference's hard-coded scratch/strategy/production project lists with auditable
   environment boundaries.
4. **All market data uses approved connectors and governed dataset contracts.**
   Scope amendment 2027-01-01: P13 adds direct vendor API/SDK, bulk-download and
   streaming acquisition alongside local/cloud databases and Snowflake, BigQuery,
   Redshift and Databricks SQL ingestion, plus approved local/shared files under
   CONN-009–012. Jarvis may acquire and publish data
   without an upstream system populating a database first. Approved raw landing,
   quarantine and immutable dataset publications may use object storage or an
   explicit database/warehouse write contract. Jobs, DAGs, feeds, notebooks and
   backfills retain source entitlements, schema/quality, point-in-time, lineage,
   retention and access controls. Source changes are explicit; database failure
   never triggers a silent vendor fallback. Current P5 code and acceptance remain
   database-only until each new path passes P13 gates. Market-data stores remain
   separate from the Airflow metadata database. See the
   [connector and ingestion plan](docs/connectors-ingestion-project-plan.md).
5. **Promote one image digest.** Build once, test in `dev` and `stage`, then promote
   the same digest to `prod`. Human-friendly tags are pointers, not deployment
   identities.
6. **Terraform owns durable infrastructure.** `ctl` owns build, release, deployment,
   status, and rollback workflows. Neither tool silently performs the other's job.
7. **No secret-bearing `.env` files in production.** Workloads obtain secrets at
   runtime through attached identity and Secret Manager.

### Explicit non-goals

- simultaneous active operation across multiple clouds;
- Kubernetes unless a measured workload cannot run on the selected batch service;
- multi-user notebook tenancy in the initial single-user release (mandatory for
  full project completion under P8.6);
- low-latency trading execution;
- copying the reference repository's package list wholesale; and
- high availability for an individual notebook session.

### Mandatory completion scope (updated 2027-01-01)

All 27 research capabilities in section 12, Marimo alongside Jupyter, and local
desktop plus browser IDE integration are required deliverables. The former Tier 2
and conditional Tier 3 descriptions now express delivery order, not optional scope.
P8–P14 below define owners, dependencies and technical verification. Earlier single-user
release receipts retain their original scope; they do not close these new gates.
The [version survey and IDE delivery plan](docs/ide-integration-project-plan.md)
reconciles the unmerged desktop/browser drafts with current production decisions.

P8.9 / REX-009 adds [live Marimo dashboard publishing](docs/marimo-dashboard-project-plan.md):
reviewed run-mode apps at stable authenticated URLs, explicit individual/group
audiences, governed data access, isolated viewer sessions and managed release,
revocation and recovery. Implementation and fixed-host load qualification are in progress with an
[approved GCP deployment and measured recovery record](docs/dashboard-gcp-qualification-2026-12-28.md).
Human-approved #154/#156 integration and fixed-host recovery are complete; remaining
technical/client/provider gates and explicit acceptance remain open without a pilot duration.
Private editors, immutable HTML/PDF reports and shared notebook editing retain
their separate scope. Anonymous/public-internet
dashboard sharing remains outside the initial delivery contract.

The [team research plan](docs/team-research-project-plan.md) adds P11 / TEAM-001–008:
a unified project hub/search, versioned research lifecycle, supported agent-harness
and scoped GitHub connection, artifact discussions/reviews, controlled self-service
membership/access, a document/citation library, research subscriptions/notifications
and optional methodology/review tools. These are required, planned platform
capabilities; their use is configurable. P11 imposes no prescribed team workflow
or team acceptance gate. Existing runtime or portal primitives do not implement them.

The [usability/efficiency plan](docs/usability-efficiency-project-plan.md) promotes
all 12 survey findings into P12 / UX-001–012. Its
[Airflow research integration plan](docs/airflow-research-integration-project-plan.md)
adds AF-001–006: optional development startup, project scheduling, preflight tests,
data-readiness dependencies, an Airflow console/hub section and reviewed schedule
promotion. These cross-cutting requirements reuse P8–P11; they do not renumber
the 27 research capabilities or prescribe a team research process. Implementation
and performance acceptance are not claimed by adding these plans.

The [connector and ingestion plan](docs/connectors-ingestion-project-plan.md)
adds required P13 / CONN-001–012: a shared versioned SaaS connector runtime,
scoped authentication/renewal, resumable full/incremental/backfill ingestion,
GitHub and Slack reference adapters, direct vendor market-data historical/bulk/
streaming acquisition, and Snowflake, BigQuery, Redshift and Databricks SQL query
and materialized ingestion. It supersedes the older database-only target scope
and the exclusion of a general SaaS framework. Existing P5 readers, runtime
restrictions and accepted evidence retain their stated implementation scope;
adding this plan does not enable vendor or warehouse access.

The [local/shared-file ingestion plan](docs/file-ingestion-project-plan.md)
adds P13.9–P13.12 / CONN-009–012: client uploads and registered local/SMB/NFS
roots, stable versioned capture, explicit CSV/TSV/Parquet/JSON/JSONL/Excel mappings,
bounded preview/import/sharing and recurring folder reconciliation. Retain original
workbooks and distinguish formula text/cached values from fresh calculation.
Selected workbook data can feed governed native dashboards after qualification;
full Excel dashboard rendering/editing and VBA execution remain separate proposals.

The [efficiency and security delivery plan](docs/efficiency-security-project-plan.md)
adopts all 14 findings from the
[2027-01-01 source survey](docs/efficiency-security-survey-2027-01-01.md) as required,
planned work. P12 / ES-01–07 covers database ordering, bounded validation/streaming,
end-to-end deadlines, Hub blocking/queue reduction, scoped SDK reuse, governed
input/preparation reuse and CI efficiency. P14 / SS-01–07 covers complete scan
inventory/freshness, Hub metadata TLS, deterministic production credentials,
consistent role hardening, request budgets, atomic firewall reconciliation and
P13 outbound transport/credential controls. Existing UX/PERF proposals and P13
foundations are credited once. The survey remains baseline evidence, not proof
of implemented fixes, production performance or live exploitability.

The [optional Tailscale access plan](docs/tailscale-access-project-plan.md) adds
TS-001–006 within the IDE/P10/P11/P12 access and usability contracts. Support
private tailnet/Serve connections for terminals, console and workspaces, with
integrated `jarvis` diagnostics and native reconnect/revocation qualification.
Tailscale is optional to enable; network reachability never replaces environment,
application or data permissions. Funnel/public exposure is outside this private
research contract. The backend is planned, not implemented or qualified.

The [performance delivery plan](docs/performance-efficiency-project-plan.md)
adds PERF-001–009 within P12: non-blocking Airflow waits, end-to-end streaming,
query/index tuning, reusable versioned intermediates, bounded parameter sweeps,
duplicate-work suppression, measured placement/sizing, opt-in warm execution and
stage-level regression budgets. Reuse existing batching, incremental processing,
scoped connections, profiles and caching. Baselines and numerical/access/recovery
equivalence precede claimed gains; no optimization is implemented by this edit.

Seamless macOS, Windows and Linux client/development operation is also mandatory.
P10 and the [cross-platform delivery plan](docs/cross-platform-delivery-plan.md)
define native CLI, Linux-container runtime, CPU architecture, setup, filesystem,
CI and end-to-end qualification requirements. Current Linux operation and browser
access do not establish three-OS support.

GCP remains the first implementation/qualification target. AWS and Azure must
independently qualify the expanded research/workspace contract before full project
completion; base batch parity alone is insufficient. A service may be disabled in
a particular deployment during staged rollout, but a feature flag does not waive
its delivery gate. Paid rollout and production changes use existing approvals.

## 3. GitHub repository linking and access model

Production source control should be organization-owned, artifact-driven, and free of
shared user credentials. GitHub recommends a GitHub App for long-lived organization
automation because it is independent of an individual user, supports fine-grained
permissions and selected-repository installation, and issues short-lived tokens. The
built-in `GITHUB_TOKEN` remains preferred when a workflow needs only its own repository;
it cannot access other repositories. See GitHub's guidance on
[choosing a GitHub App](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app)
and [cross-repository authentication from Actions](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/making-authenticated-api-requests-with-a-github-app-in-a-github-actions-workflow).

### Repository topology

Move production repositories under one GitHub organization rather than linking
personal accounts. Use this target topology once the platform/workload interface is
stable enough to justify the split:

```text
GitHub organization
├── jarvis                  public or private platform/runtime source
├── jarvis-workloads        private jobs, DAGs, schemas, and final-image build
├── jarvis-live             private environment composition and promoted digests
├── jarvis-automation       public credential-free reusable validation workflows
├── research-notebooks      private human research source; never a prod dependency
└── ggstyle                 public versioned Python package

jarvis release/package + base-image digest
              │
              ▼
jarvis-workloads final image + test evidence
              │
              ▼ promotion PR
jarvis-live reviewed digest -> GitHub environment -> cloud OIDC -> deployment
```

Responsibilities and access boundaries:

| Repository | Contents | Production relationship | Default human access |
|---|---|---|---|
| `jarvis` | Platform runtime, provider adapters, CLI, reusable Terraform modules | Produces versioned Python artifacts and a signed base-image digest | Platform maintainers write; broader engineering read |
| `jarvis-workloads` | Proprietary jobs, DAGs, database adapters, schemas, golden fixtures | Pins a Jarvis release/base digest and produces the final deployable image | Data engineering write; platform and release teams read/review |
| `jarvis-live` | `dev/stage/prod` Terraform roots, non-secret configuration, approved image digests | Sole Git source of desired deployed versions; never stores Terraform state or secrets | Release managers write; platform read; tightly limited admin |
| `jarvis-automation` | Credential-free reusable validation workflows and organization-owned actions | Supplies full-SHA-pinned CI building blocks to allowlisted repositories; never owns release authority | Platform/security write; public read required for public callers |
| `research-notebooks` | Private notebooks and research utilities | May consume released artifacts; production must never clone or import it | Researchers write; no production bot access by default |
| `ggstyle` | Standalone visualization package | Jarvis consumes an immutable released version, never `../ggstyle` | Package maintainers write; public read if it remains public |

Do not split `jobs/` and `dags/` merely to match this diagram. First define their
package and image interface, then perform the split as an atomic migration with a
working composite-image build. Until then, Jarvis remains the deployable source repo.

### How repositories may link

| Link mechanism | Production decision | Rules |
|---|---|---|
| Released Python wheel | **Preferred for Python libraries** | Publish a version, lock hashes, and promote the immutable artifact. GitHub Packages does not currently provide a PyPI registry, so use PyPI trusted publishing for public packages or a cloud/private Python repository for private packages. |
| OCI image | **Preferred for runtime composition** | Reference the base and final images by digest; tags are discovery aliases only. Runtime hosts pull from the cloud registry using workload identity. |
| Terraform module Git source | **Allowed** | Pin a full commit SHA or immutable release tag. Private module fetches use a read-only GitHub App token in CI, never a developer PAT on a production host. |
| Reusable workflow/action | **Allowed and encouraged** | Call from `jarvis-automation`, pin actions to a full commit SHA, enforce a code-level caller allowlist, and review workflow changes as production code. GitHub requires workflows called by public repositories to be public, so reusable automation must remain credential-free and release authority stays in the caller. |
| Cross-repository checkout in CI | **Exception, not composition default** | Use a selected-repository GitHub App installation token with `contents:read`; record the exact source SHA in build provenance. |
| Promotion pull request | **Preferred cross-repository write** | A release App opens a branch/PR changing an image digest in `jarvis-live`; it cannot merge, approve, or bypass rules. |
| Git submodule/subtree | **Avoid for runtime dependencies** | Recursive authentication, detached revisions, and multi-repository atomicity make operations fragile. Use only for consciously vendored source with a named owner and update procedure. |
| Branch-based Git dependency | **Prohibited in releases** | `main`, moving tags, and unpinned Git URLs are not reproducible inputs. |
| Deploy key | **Single-repository fallback** | Read-only only. GitHub deploy keys apply to one repository and cannot be reused across repositories, making them unsuitable for the normal multi-repo path. |
| Fine-grained PAT | **Temporary human fallback** | Must be repository-scoped, minimally permissioned, expiring, approved by the organization, stored in a credential manager, and tracked for removal. Never use a classic PAT for routine production automation. |

GitHub's documented package registry list covers containers, npm, RubyGems, Maven,
Gradle, and NuGet—not Python packages—so `ggstyle` should use a real Python package
index or a commit-pinned Git dependency during transition, rather than pretending
GitHub Packages is a private PyPI service. See the
[supported GitHub Packages registries](https://docs.github.com/en/packages/working-with-a-github-packages-registry).

### Authentication by principal

| Principal/use case | Authentication | Minimum access and controls |
|---|---|---|
| Human developer | Individual GitHub account, organization membership, 2FA/SSO, GitHub CLI or credential manager | Team-derived repository role; no shared account or shared SSH key |
| Same-repository Actions job | Ephemeral `GITHUB_TOKEN` | Declare job-level `permissions`; default to `contents:read`; elevate only the job that needs it |
| Cross-repository CI reader | `jarvis-ci-reader` GitHub App installation token | Installed only on source repositories; `contents:read`, metadata read; no administration or workflow write |
| Promotion automation | Separate `jarvis-release-bot` GitHub App | `contents:write` and `pull_requests:write` only on `jarvis-live`; creates PRs but cannot approve, merge, or bypass rulesets |
| GitHub Actions to GCP | GitHub OIDC federation to an environment-specific GCP deployer service account | Trust condition binds organization, repository, branch or protected environment, and audience; no JSON service-account key |
| Production VM/container | Cloud workload identity | Pulls images/config from cloud services; holds no GitHub token and does not clone production source |
| Human notebook user | Individual GitHub SSH/HTTPS credential when private notebook sync is needed | Access to `research-notebooks` only; credentials stay in the user's session/keychain, not the notebook image |
| Emergency script | Expiring fine-grained PAT only when App/CLI is unsuitable | Named owner, selected repositories, minimum permissions, expiry, audit issue, and immediate revocation after use |

GitHub documents that deploy keys remain valid for anyone holding the private key even
after that person leaves the organization, reinforcing why production machines should
use Apps or artifact registries instead. See
[deploy-key limitations](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)
and [repository roles](https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization).

### Human authorization and repository governance

- Set private-repository organization base permission to `none`; grant access through
  visible teams such as `platform-maintainers`, `data-engineering`, `research`,
  `release-managers`, and `security-auditors`.
- Keep at least two organization owners for continuity, but keep owners out of routine
  development and deployment. Use `maintain` or `write` for normal work and reserve
  `admin` for repository security and destructive settings.
- Use outside collaborators only for people who cannot join the organization; grant
  one repository at a time, require 2FA, assign an expiry/review date, and remove
  access at contract end.
- Add `CODEOWNERS` for runtime, Terraform, workflows, data contracts, and production
  environment files. Require code-owner approval for the relevant paths.
- Apply organization rulesets to default branches and release tags: pull requests,
  required checks, fresh approval after changes, conversation resolution, blocked
  force-push/deletion, and no routine bypass. Rulesets can consistently target
  multiple organization repositories.
- Restrict Actions to GitHub-owned and explicitly approved actions; pin third-party
  actions and reusable workflows to full commit SHAs.
- Audit team membership, App installations, outside collaborators, deploy keys, PATs,
  environment reviewers, and ruleset bypasses quarterly.

GitHub teams and granular repository roles are the supported way to grant least
privilege across users and repositories; organization rulesets provide consistent
branch and tag controls across repositories. See
[organization teams](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams),
[repository roles](https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization),
and [organization rulesets](https://docs.github.com/en/organizations/managing-organization-settings/creating-rulesets-for-repositories-in-your-organization).

### Cross-repository build and promotion flow

1. `jarvis` CI uses its own `GITHUB_TOKEN`, tests a clean checkout, publishes a
   versioned artifact/base image, signs the digest, and emits provenance.
2. `jarvis-workloads` receives an explicit dependency-update PR. Its build consumes
   the released artifact or base digest—not a sibling checkout or moving branch—and
   produces the final signed image.
3. Staging integration tests run from `jarvis-workloads`. Cloud access uses OIDC bound
   to the `staging` GitHub environment and staging deployer identity.
4. On success, `jarvis-release-bot` opens a PR in `jarvis-live` that changes only the
   final image digest and associated provenance reference.
5. `CODEOWNERS`, required checks, and release-manager review approve the desired-state
   change. The bot cannot approve or merge its own PR.
6. The production workflow reads the merged digest from `jarvis-live`, enters the
   protected `production` environment, obtains a short-lived GCP credential through
   OIDC, deploys, verifies health, and records the GitHub deployment.
7. Rollback is another reviewed `jarvis-live` digest change or a pre-authorized
   emergency workflow that still records actor, reason, old digest, and new digest.

GitHub environments can restrict deployment branches, require reviewers, prevent
self-review, and withhold environment secrets until protection rules pass. OIDC lets
Actions obtain GCP credentials without storing long-lived cloud keys. See
[deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
and [OIDC for GCP](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-google-cloud-platform).

### Shared workflow controls

`jarvis-automation` exposes public, credential-free reusable workflows because the
public Jarvis caller cannot import a private workflow. Each workflow hard-fails for
callers outside its reviewed repository allowlist. Consumers pin the full commit SHA;
moving tags and branches are prohibited. A called workflow cannot be used as a hidden
privilege escalator: its inputs and secrets are absent or explicitly declared, token
permissions are read-only, and production OIDC remains in the deployment repository's
protected environment. See
[reusable workflow access](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations).

## 4. Reference capability mapping

| Reference capability | Evidence in the reviewed repository | Jarvis target |
|---|---|---|
| Project and API bootstrap | [`sixtyctl/gcp.py`](https://github.com/sixtycapital/infrastructure/blob/b6da17b68b9a2be41dbfa616506b70e30ce62c6e/sixtyctl/gcp.py) creates projects, attaches billing, and enables services | Terraform bootstrap and live-environment roots create or configure `dev`, `stage`, and `prod`, remote state, APIs, budgets, and quotas |
| Shared research/production environment | [`docker/Dockerfile`](https://github.com/sixtycapital/infrastructure/blob/b6da17b68b9a2be41dbfa616506b70e30ce62c6e/docker/Dockerfile) combines scientific Python, Jupyter, Airflow, and cloud tools | Keep Jarvis's one image and role entrypoint, with locked profiles, clean-build verification, SBOM, scanning, and digest pinning |
| Durable and temporary storage | `create_project_buckets` defines durable and 14-day temporary buckets and storage-class transitions | Separate data, logs, temporary, and Terraform-state concerns; version data; transition raw data; expire logs/temp; test recovery |
| Managed metadata database | `create_db_instance` configures Cloud SQL backups, maintenance, and disk autoresize | Private Cloud SQL PostgreSQL with production HA, PITR, deletion protection, monitoring, and scheduled restore tests |
| Elastic compute tiers | GKE has small and large-preemptible autoscaling node pools | Named Cloud Run Job resource classes with quota limits, timeouts, retries owned by Airflow, and optional spot-capable alternatives only when measured |
| Airflow control plane and workers | [`sixtyctl/airflow.yaml`](https://github.com/sixtycapital/infrastructure/blob/b6da17b68b9a2be41dbfa616506b70e30ce62c6e/sixtyctl/airflow.yaml) deploys webserver, scheduler, workers, Redis, and Cloud SQL proxies | Harden the existing control node; dispatch computation to Cloud Run Jobs; add migration, health, restart, and rollback automation |
| Remote logs | Airflow configuration sends task logs to cloud storage | Retain remote logs, add retention, delivery canaries, dashboards, and alerts |
| Image build and registry delivery | [`cloudbuild.yaml`](https://github.com/sixtycapital/infrastructure/blob/b6da17b68b9a2be41dbfa616506b70e30ce62c6e/cloudbuild.yaml) builds and pushes a base image | GitHub OIDC to Artifact Registry, build provenance, signed digests, vulnerability policy, staged promotion, and rollback |
| Repeatable application rollout | [`dailydeploy/build_deploy.sh`](https://github.com/sixtycapital/infrastructure/blob/b6da17b68b9a2be41dbfa616506b70e30ce62c6e/dailydeploy/build_deploy.sh) updates repositories and restarts Airflow pods | Replace mutable daily tags and forced restarts with tested digest promotion, health gates, and explicit rollback |
| Notebook environment | The base image includes Jupyter/JupyterLab and persistent notebook configuration | Retain IAP-tunneled Jupyter, add encrypted persistent disk snapshots, private notebook source sync, and restore validation |
| Data access boundaries | Project lists and IAM grants share storage, BigQuery, and KMS access | Per-role service accounts, per-prefix or per-bucket access, environment separation, optional governed cross-project datasets, and IAM tests |

## 5. Definition of production quality

Jarvis is production-ready on GCP only when all of the following are true:

- **Reproducible:** a clean checkout can run `uv sync --frozen`, build the image,
  and reproduce the deployed dependency set without sibling directories.
- **Secure:** no public administrative endpoint, no downloaded cloud key, no secret
  in Git, Terraform output, deployment arguments, or a production `.env`; IAM is
  tested against intended allow and deny cases.
- **Deployable:** one reviewed digest can be promoted through environments and
  rolled back without rebuilding or editing cloud resources by hand.
- **Recoverable:** object versions, Cloud SQL PITR, Terraform state, and notebook
  backups each have a documented and successfully exercised restore procedure.
- **Observable:** scheduler health, job failures and duration, data freshness, feed
  lag and gaps, storage growth, database saturation, quota use, and cost have
  dashboards and actionable alerts.
- **Correct:** database, SaaS, vendor and warehouse adapters have source-specific
  contract tests, schema checks, deterministic publications, lineage and safe
  reruns. Market-data acquisition and reads use approved source/dataset contracts
  with no silent fallback. A successful task proves that its expected data exists
  and is plausible. P5 evidence qualifies existing database paths; new paths
  independently pass P13 before enablement.
- **Operable:** routine deploy, rollback, backfill, secret rotation, restore, and
  incident procedures are executable runbooks rather than tribal knowledge.
- **Capacity-tested:** representative small and large jobs complete inside their
  resource and time budgets, and overload behavior is known.
- **Research-complete:** section-12 items 1–19 and Marimo pass P8 functional,
  access, recovery and operating gates; items 20–27 are delivered with P11's
  technical authority, integrity and recovery verification. P11 does not require
  teams to follow a research sequence or obtain methodology acceptance.
- **Workspace-complete:** the installed production-release `jarvis` command and
  required local desktop/browser IDE paths pass P9/P10, including source-independent
  setup, individual isolation and enforced production inspection boundaries.
- **Usable and measured:** P12 delivers the declared usability/scheduling features
  and technical verification, with current permissions/recovery and measured
  startup/data-path/CI baselines. Efficiency changes preserve correctness; no
  prescribed team process or unmeasured speedup is required.
  Required ES-01–07 additionally qualify ordering/validation/deadline/Hub/SDK/cache/
  CI improvements with exact semantics, explicit resource budgets and rollback.
- **Connected and ingestible:** P13's shared connector runtime, reference SaaS,
  market-data and local/shared-file/format adapters, and each named warehouse pass
  independent real-source auth, sync, publication, current-grant, cost and recovery checks. Query access
  alone does not establish materialized ingestion or another adapter's support.
- **Consistently hardened:** P14 / SS-01–07 passes scan completeness/freshness,
  metadata transport, production identity, container/request/resource and atomic
  network lifecycle checks. New external sources independently pass outbound
  transport/credential/entitlement gates before enablement; unknown security or
  provider evidence cannot become an accepted clean/supported result.

Research/workspace completion extends the baseline scope from 2026-12-22, with
the P11 flexible capabilities required as of 2026-12-29. Earlier single-user and
component evidence remains limited to its accepted scope.

## 6. Delivery plan

Phases are ordered by dependency. Each phase has an exit gate; starting exploratory
work early is acceptable, but no production promotion bypasses a gate.

### Phase 0 — Reproducible baseline

Goal: make the current repository a trustworthy build input.

Implementation status (2026-09-16):

| Item | Status | Evidence / remaining action |
|---|---|---|
| P0.1 | Complete | `ggstyle` resolves from an exact public Git commit, the lockfile is regenerated, and a clean temporary checkout completes frozen sync without the sibling repository. |
| P0.2 | Implemented; CI confirmation pending | CI builds `gcp`, `aws`, and `azure` images and runs the five-role smoke suite. All three variants also build and pass locally. |
| P0.3 | Complete | Python and `uv` base inputs are digest-pinned, image revisions are labeled, and supported build-tool versions are documented. |
| P0.4 | Implemented; CI confirmation pending | Source and image vulnerability/secret scans, Terraform misconfiguration scanning, SPDX SBOM artifacts, provenance, and the exception policy are configured. |
| P0.5 | Partial | The MIT license, `CODEOWNERS`, immutable action pins, Dependabot, and documented review policy are present. An owner must still enable repository rules, secret scanning, and push protection in GitHub. |
| P0.6 | Deferred by owner | Keep Jarvis in its current personal repository for now. Organization transfer, team/ruleset setup, and the credential/collaborator audit remain required before a production launch. |
| P0.7 | Complete | ADR 0001 records the GCP-first architecture, artifact boundaries, and conditions for a later repository split. |

- **P0.1 Resolve local dependencies.** Replace the editable `../ggstyle` source with
  a released version or immutable Git revision, regenerate `uv.lock`, and prove the
  package is available inside the Docker build context.
- **P0.2 Establish clean-build tests.** In CI, build all provider image variants from
  a clean checkout; start the `job`, `jupyter`, `feed`, `scheduler`, and `api-server`
  entrypoints with role-appropriate smoke configuration.
- **P0.3 Pin build inputs.** Pin the `uv` image by digest, define the supported Docker
  and Terraform versions, and record the base-image digest in release metadata.
- **P0.4 Add supply-chain checks.** Produce an SBOM, scan OS and Python dependencies,
  scan Terraform and secrets, and define severity/exception policy.
- **P0.5 Finish repository governance.** Select a license, add ownership/review rules,
  enable protected branches, secret scanning, push protection, and dependency update
  policy.
- **P0.6 Establish GitHub organization access.** Move production ownership away from
  personal accounts, create the team/role model from section 3, set private-repository
  base permission to `none`, configure organization rulesets, and inventory/revoke
  shared keys, deploy keys, classic PATs, and stale collaborators.
- **P0.7 Record repository boundaries.** Approve the target repo graph, but keep
  `jobs/` and `dags/` in Jarvis until their versioned package/image contract and the
  composite-image build pass end-to-end tests.

Exit gate:

- clean checkout passes lint, types, tests, Terraform validation, frozen sync, and
  all image builds;
- no dependency resolves from outside the repository or an immutable registry/VCS
  reference; and
- the five image roles pass smoke tests; and
- every human and automation principal reaches Jarvis through a named team, GitHub
  App, or documented short-lived exception—never a shared account.

### Phase 1 — GCP landing zone and environment isolation

Goal: make environment creation repeatable and safe.

Implementation status (2026-09-16): P1.1 through P1.6 are implemented and
locally validated. The protected state bucket and live roots still require
authorized, reviewed applies in their selected GCP projects.

- **P1.1 Add a bootstrap stack.** Create the remote-state bucket with versioning,
  retention, public-access prevention, and narrowly scoped administration. Bootstrap
  is deliberately separate from the state it creates.
- **P1.2 Add live environment roots.** Introduce `terraform/live/gcp/{dev,stage,prod}`
  or an equivalent composition layer with isolated state and explicit provider
  configuration. Reusable resources remain in the current GCP module.
- **P1.3 Provision private networking — complete locally.** Manage or formally import the VPC, regional
  subnets, Private Google Access, Cloud NAT where required, private service access,
  DNS, and IAP-only administration. Default-deny ingress is the baseline. Each live
  root now owns a custom-mode VPC with a fixed non-overlapping CIDR, private-only
  compute NICs, flow/NAT/firewall logging, private service peering, environment-local
  DNS, OS Login metadata, and a tested IAP SSH exception.
- **P1.4 Complete workload identity — complete locally.** Separate deployer, control, job, feed, notebook,
  and CI identities. Add GitHub OIDC federation bound to the exact repository and
  protected environment, plus IAM policy tests. Remove reliance on default service
  accounts. Every environment now has seven explicit user-managed identities; GitHub
  trust requires matching repository name, immutable repository/owner IDs, protected
  environment, and main ref. Runtime and CI permissions are resource-scoped where
  supported; named human operators receive only conditional IAP SSH, OS Admin Login,
  instance power, and the three required VM actAs grants. Native positive/negative
  IAM tests run in CI.
- **P1.5 Add project guardrails — complete locally.** Enable required APIs,
  labels, audit logs, budgets, quota alerts, and environment-specific deletion
  protection. Record which organization policies are required versus optional.
  All live roots now expose
  a tested guardrail contract covering 19 APIs, mandatory ownership/cost labels,
  all-service Data Access audit logs, project-scoped budget thresholds, allocation
  quota warning/exceeded alerts, and explicit dev versus stage/prod deletion
  policies. The billing-account IAM grant, email-channel verification, and parent
  organization policies remain reviewed apply prerequisites.
- **P1.6 Decide cross-project data access — complete locally.** Define approved
  shared-data buckets or BigQuery datasets and grant only explicit reader/writer
  roles; do not embed project allowlists in Python. All environments now deny
  cross-project data by default. Reviewed declarations create only resource-level
  Storage or BigQuery member grants for eligible job, feed, and notebook identities,
  preserve approval metadata, enforce source environment/location/public-access
  checks, and keep BigQuery query execution in the consumer project. The current
  approved resource set is intentionally empty; source-owner approval and narrow
  external IAM authority are apply prerequisites.

Exit gate:

- a new `dev` environment can be created from documented inputs with remote state;
- it has no public VM address or administrative service; and
- CI, runtime roles, and operators can perform intended actions while negative IAM
  tests prove they cannot cross role or environment boundaries.

### Phase 2 — Durable data, secrets, and metadata

Goal: close the data-loss and credential gaps before deploying real workloads.

- **P2.1 Formalize storage classes — complete locally.** Provision distinct data,
  Airflow-log, temporary, and backup locations where separation improves IAM or
  lifecycle enforcement. GCP and AWS now use four distinct buckets; Azure uses
  four private containers in its ADLS Gen2 account. The existing data location is
  retained, control access moves to logs, jobs and notebooks receive a dedicated
  scratch boundary, no runtime identity can access backups, and every provider
  emits the same storage-location and access-contract outputs. Runtime scratch
  configuration and a staged log-migration procedure are documented; provider
  policy tests cover the resulting boundaries.
- **P2.2 Approve lifecycle policy — complete locally.** Policy version 1 transitions
  current raw data after 90 days without deleting it, expires temporary objects after
  14 days and Airflow logs after 90 days, preserves the newest three noncurrent data
  versions behind a 30-day minimum recovery window on GCP/AWS, and leaves backups
  without automatic deletion. Azure HNS cannot enable blob versioning, so it uses
  30-day blob/container soft delete and explicitly reports overwrite recovery as a
  provider-parity gap rather than claiming the three-version control.
  Terraform outputs and policy tests cover every provider, and exceptions require a
  documented legal, vendor, or reproducibility approval.
- **P2.3 Harden Cloud SQL — live GCP configuration verified.** Production now requires regional
  HA, private encrypted connectivity, SSD automatic storage growth, eight daily
  backups, seven days of PITR logs, and both Terraform and API deletion protection.
  Explicit maintenance tracks promote updates through development, staging, and
  production; Query Insights is bounded and avoids client-address capture.
  Terraform exposes the effective database
  contract and enforces backup/PITR and production-HA invariants. P2.5 exercised
  a requested five-minute SQL recovery point and restored/validated the staging
  fixture in 536 seconds, inside the two-hour objective. These measurements do
  not establish production-scale recovery service levels.
- **P2.4 Remove secrets from deployment files — complete locally.** GCP now
  generates the database credential and Fernet key through ephemeral Terraform
  values, writes them through provider write-only fields, and grants the control
  identity access only to Airflow's database, Fernet, API JWT, and managed API-login config secrets. Vendor and feed secret
  containers are seeded out of band and readable only by their owning job or feed
  identity. Airflow and the runtime credential loader resolve values through
  attached identity; production starts fail closed when a required reference is
  absent. `ctl deploy` rejects known secret-bearing keys and transfers only a
  mode-`0600`, explicit non-secret allowlist as `runtime.env`, never the local
  `.env`. Tests enforce the deployment boundary, credential contract, DAG
  override guard, and per-secret IAM mapping; the seeding and rotation runbook is
  documented.
- **P2.5 Test restoration — live staging accepted.** A
  quarterly staging workflow now runs isolated Cloud SQL PITR, versioned-object,
  noncurrent Terraform-state, and notebook-volume restore exercises. The runner
  refuses production projects, requires an explicit project confirmation, uses
  generation preconditions, validates SQL and Airflow from the private control
  node, records measured RPO/RTO and checksums, and cleans up every temporary
  resource. Terraform adds a dedicated non-production recovery identity with
  prefix-scoped data access, create-only evidence access, no production grants,
  and a daily 14-day notebook snapshot schedule that survives source-disk
  deletion. Evidence is stored immutably in the backup bucket and as a 90-day
  workflow artifact. [Run 50624746262](https://github.com/qtrpartners/jarvis/actions/runs/50624746262)
  passed every exercise and cleanup. The requested SQL recovery point was 300
  seconds with 536 seconds through validation; the restored schema and canary
  table counts matched. Independent readback verified durable evidence and
  removal of every temporary resource. See the
  [persistent staging and recovery record](docs/persistent-staging-acceptance-2026-12-20.md)
  for measured results and staging-fixture limits.
- **P2.6 Define data ownership — complete locally.** A provider-neutral TOML
  manifest now defines raw, derived, artifact, scratch, quarantine, log, and
  backup boundaries with accountable owner and steward groups, workload readers
  and writers, retention, classification, and recovery expectations. Stable
  logical group IDs can be remapped to different teams or contact systems
  without changing workload identities. A standard-library validator rejects
  missing classes, unknown references, unsafe or overlapping prefixes, invalid
  retention values, and stale generated documentation; tests and CI enforce the
  contract. Access changes still require a separately reviewed Terraform IAM
  change, so ownership edits cannot silently grant data-plane access.

Exit gate:

- no production secret is present on disk in deployment configuration;
- backup and PITR policies are visible in Terraform; and
- a restore exercise meets the provisional recovery objectives and produces evidence.

### Phase 3 — Host and platform deployment

Goal: turn the current SSH/Compose scaffold into a repeatable service deployment.

Implementation status (2026-09-17): P3.1 through P3.6 are implemented and
locally validated. Live image replacement, service recovery, database migration,
transactional rollback, configuration-drift, and notebook restore drills remain
environment evidence.

Staging prerequisite update (2026-12-19): the private VPC, Cloud NAT, private
service peering, immutable host image
`jarvis-host-5a85bb5b5af7-202612191641`, and private PostgreSQL 16 metadata
instance are provisioned. The host build used deployer impersonation and IAP,
with no public builder IP or instance service account; its temporary VM and disk
were removed. Cloud SQL uses Enterprise `db-g1-small`, deletion protection,
eight retained backups and seven days of PITR. These prerequisites do not
substitute for deployed-role, database migration or restore-drill acceptance.

- **P3.1 Replace mutable VM bootstrap — complete locally.** A pinned Packer build
  now creates a private, Shielded Debian 12 image with exact Docker/Compose and
  Ops Agent packages, reviewed installer checksums, OS/SSH hardening, bounded
  container logs, disabled unattended package mutation, and an on-host provenance
  manifest. The temporary builder has neither an external IP nor a cloud service
  account. GCP live roots require exact project-qualified image names, have no
  package-installing startup script, grant telemetry only to long-lived VM roles,
  and expose a one-role maintenance switch for guarded replacement and rollback.
  CI validates the Packer template and policy tests enforce the Terraform image
  contract. The first environment build and replacement still require live GCP
  evidence under the host-image runbook; Phase 4 will automate promotion and
  provenance.
- **P3.2 Add service supervision — complete locally.** The host image now installs
  a hardened systemd template and role-aware supervisor for control, feed, and
  notebook Compose projects. GCP deploys enable/restart the unit and block on JSON
  health; boot activation, consecutive health-failure detection, and systemd's
  three-start/five-minute rate limit replace unbounded Compose restart policies.
  The helper validates private env-file modes, notebook mounts, container state,
  and health checks, while Artifact Registry authentication uses only an attached
  identity and a per-role ephemeral `/run` credential. GCP-only Compose overrides
  preserve the existing AWS/Azure recovery policy. Tests enforce the lifecycle-owner,
  IAM, activation, and health contract. Live reboot and crash-drill evidence is
  still required under the service-supervision runbook.
- **P3.3 Add database migration workflow — complete locally.** Scheduler and API
  boot no longer mutate schema. A profiled candidate-image service performs a
  JSON Alembic-ancestry preflight, stops control only after compatibility passes,
  applies migration files under Airflow 3.3's PostgreSQL advisory migration lock,
  verifies every migration head, and leaves control stopped until the exact tag
  is deployed. Control deployment uses a separate candidate tag and refuses to
  promote or activate it unless the schema is already current. Production
  requires a backup/PITR evidence reference; the runbook defines failure handling,
  database-restore rollback, downgrade restrictions, and a concurrent-owner
  staging drill. CI tests compatibility states and initializes a blank PostgreSQL
  database through the migration role before smoke-testing services. Live lock,
  migration, and rollback evidence is still required.
- **P3.4 Make deploys transactional — complete locally.** `ctl plan` resolves a
  tag to its immutable registry digest; `status` compares desired and running
  references; `doctor` checks provider configuration, schema, health, logs, and
  accepted-release evidence; and `rollback` restores only a preflighted,
  schema-compatible previous release. Deploys stage a candidate, verify its
  baked provider, preserve the active digest, health-gate each host, prove logs
  are retrievable, update batch to the same digest, and accept the transaction
  only after a scratch-storage synthetic job writes and reads its output marker.
  Failures emit remote logs and roll activated roles and batch back in reverse
  order; a first deployment without a prior digest fails stopped. CI covers the
  release model, provider and schema gates, rollback ordering, synthetic probe,
  and supervisor contract. A staged failed-health and sub-15-minute rollback
  drill remains required under the transactional deployment runbook.
- **P3.5 Make configuration declarative — complete locally.** A typed renderer
  now combines Terraform-owned resource identities with versioned base, group,
  environment, and optional extension overlays. Groups can copy a stable profile
  and override portable per-environment policy without forking deployment code;
  infrastructure values cannot be shadowed, unknown keys fail closed, and secret
  values are prohibited. Generated env files and manifests are ignored and
  mode-`0600`, contain deterministic source and effective-configuration
  fingerprints, and retain no raw Terraform output. Production deploys and
  migrations require a current generated file; plan, status, and doctor expose
  source, Terraform, host-runtime, image-digest, and release-evidence drift.
  Release evidence records both image digest and configuration fingerprint, and
  rollback restores the prior runtime file with the prior image. Tests cover
  precedence, group extensions, secret/resource boundaries, reproducibility,
  and drift. A live Terraform-change and host-drift exercise remains required.
- **P3.6 Protect notebooks — GCP live restore accepted.** GCP now stores notebooks on an
  independent, encrypted persistent disk that survives VM replacement. The baked
  host service safely initializes only the exact attached device, mounts ext4 with
  restrictive options, and verifies a filesystem-UUID marker before Jupyter can
  start. Daily retained snapshots now target the data disk rather than the boot
  disk. The quarterly recovery drill restores a snapshot onto an isolated private
  replacement VM and requires a successful real mount before recording evidence.
  Declarative configuration carries the storage mode and identity; Compose fails
  closed on a missing mount. AWS EFS remains encrypted, access-point and IAM scoped,
  automatically backed up when stack-owned, and deployment now verifies the live
  NFSv4 mount plus its TLS/IAM/access-point fstab contract. Reusing EFS requires a
  recorded cross-environment approval. The notebook runbook covers one-time volume
  migration, private Git synchronization with individual credentials, host
  replacement, snapshot recovery, and AWS Backup validation. Policy and unit tests
  cover these contracts. The live GCP replacement restore passed, including an
  actual mount, preserved filesystem UUID, original canary checksum, and cleanup.
  AWS image baking, multi-host visibility, deny/allow, and backup-restore evidence
  remain the later provider-parity work in JPR-017 rather than blocking GCP release.

Exit gate:

- replacing any one VM from its image and configuration restores its service without
  manual package installation;
- host reboot and container crash tests recover automatically; and
- a failed health gate leaves the prior release running or performs an automatic,
  observable rollback.

### Phase 4 — Build, promotion, and release automation

Goal: replace the reference's mutable daily rollout with auditable releases.

Implementation status (2026-09-18): P4.1, P4.1b, P4.2, and P4.3 are implemented and
locally validated; P4.1a also has passing live acceptance evidence. The
automation repository's no-bypass ruleset and policy workflow are live. The
first protected staging GCP publication and live integration passed on
2026-12-19. The reusable workflow's live unauthorized-caller exercise remains
acceptance evidence. See the [staging acceptance record](docs/staging-acceptance-2026-12-19.md).

- **P4.1 Separate validation from release — complete locally.** Pull requests and
  main-branch CI run unit, architecture, DAG, Terraform, Packer, image smoke,
  policy, and security checks with a read-only token and no environment, secret,
  OIDC, registry-login, or push capability. A dedicated release workflow starts
  only after successful CI for a push from this repository's `main`, rechecks the
  event/repository/branch/conclusion boundary, enters the protected `production`
  environment, checks out the exact validated SHA without persisting credentials,
  and publishes only that immutable tag using provider OIDC. Validation and
  release cache namespaces are isolated. Repository policy tests enforce this
  split and full-SHA action pins; the runbook defines ruleset, environment,
  variable, cloud-claim, and live acceptance requirements.
- **P4.1a Add cross-repository Apps — complete.** A versioned contract separates
  an organization-owned, contents-read
  CI reader installed only on `jarvis` from a contents-write/pull-request-write
  release bot installed only on `jarvis-live`. A protected manual and quarterly
  workflow mints short-lived tokens, rejects personal ownership, all-repository or
  extra installations, and permission drift, then retains secret-free evidence.
  The runbook covers registration, selected-repository installation, protected
  App IDs and private keys, one-key-at-a-time rotation, and quarterly review.
  Both Apps are owned by `qtrpartners`: the CI reader is installed only on
  `jarvis`, and the release bot is installed only on `jarvis-live`. The first
  passing live audit retained both secret-free evidence artifacts in
  [run 35291343716](https://github.com/qtrpartners/jarvis/actions/runs/35291343716)
  on 2026-09-18.
- **P4.1b Centralize reusable automation — complete locally.** Stable validation
  jobs now live in the public, credential-free `qtrpartners/jarvis-automation`
  repository. Its reusable workflow accepts only the hardcoded Jarvis caller,
  declares no inputs or secrets, repeats read-only token permissions on every job,
  and has no environment, OIDC, registry-login, publishing, or deployment authority.
  Jarvis calls the successfully policy-tested upstream workflow at an immutable
  full commit SHA recorded in both CI and `config/automation.toml`; local policy
  tests reject pin drift and privilege expansion. Release authority remains in
  Jarvis. The upstream repository enforces read-only default workflow permissions
  and a no-bypass `main` ruleset requiring pull requests, its passing policy check,
  and resolved review threads; a live denied-caller run remains evidence.
- **P4.2 Build once — live staging GCP acceptance complete.** After
  successful read-only main CI, one protected job performs exactly one GCP
  build-and-push and uses the resulting immutable digest for every later step.
  It runs all runtime smoke roles by digest, creates an SPDX SBOM, enforces the
  HIGH/CRITICAL vulnerability and secret policy, signs and verifies the digest
  with the workflow's keyless Sigstore identity, and publishes signed build
  provenance. A fail-closed manifest binds the commit, lockfile, Dockerfile,
  pinned base image, digest, SBOM, provenance bundle, signature verification,
  smoke log, and scan report; complete evidence is retained for 90 days and
  partial failure evidence for 30. AWS and Azure remain validation-only. The
  protected staging publisher uses the staging CI identity, a unique candidate
  tag and an immutable digest without configuring production credentials.
  [Run 50516208008, attempt 2](https://github.com/qtrpartners/jarvis/actions/runs/50516208008)
  passed every gate for source `dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b` and
  digest `sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3`.
  Its [signed provenance](https://github.com/qtrpartners/jarvis/attestations/83958874)
  was independently verified against the registry digest, workflow identity and
  source commit.
- **P4.3 Add staging integration tests — live GCP acceptance complete.** A
  protected workflow consumes the one retained P4.2 digest and
  signature, checks out its exact source commit, and runs the real Airflow DAG
  against a uniquely named ephemeral staging Cloud Run Job. The successful path
  writes and verifies a synthetic partition, completion marker, minimum size,
  and new remote Airflow logs. The controlled path raises an explicit probe
  failure, requires `airflow dags test` to fail loudly, verifies no partition was
  published, and confirms separate remote logs. A dedicated repository,
  environment, and ref-bound OIDC identity has staging-only Cloud Run,
  batch actAs, probe-read, and integration-log permissions; cleanup and
  secret-free evidence retention are fail-closed.
  [Run 50527512519, attempt 2](https://github.com/qtrpartners/jarvis/actions/runs/50527512519/attempts/2)
  passed against the exact P4.2 digest above. Independent GCP readback verified
  the result and completion marker, absence of failure output, three remote
  Airflow logs, the explicit controlled-failure marker in Cloud Logging, two
  Cloud Run executions, and deletion of the ephemeral job. The trusted harness
  is recorded separately from the released DAG and dependency lockfile.
- **P4.4 Promote with approval — live accepted on GCP, 2026-12-20.** Production promotion requires the staging result,
  uses the same digest, records the operator and change, and verifies all deployed
  roles converge on that digest. The release App proposes only the private
  desired-state manifest; the resolver requires approval of its exact final
  commit, passing upstream publication/integration/recovery evidence, current
  main CI, and a separate protected production OIDC gate. The production
  foundation and reviewed workload plan are applied under its own $250 budget.
  The owner delegated approval of the exact private manifest commit and protected
  first-release runs. [Deployment 50651097547](https://github.com/qtrpartners/jarvis/actions/runs/50651097547)
  passed migration, all-role health/configuration convergence, permanent batch
  execution, doctor checks, and cleanup at the original staging digest.
  Independent GCP readback, successful pre/post-migration backups, and a final
  zero-drift Terraform plan are retained in the
  [production acceptance record](docs/production-acceptance-2026-12-20.md).
  The approved fixture emits no market data. Private branch protection is
  unavailable on the current GitHub plan; the public resolver enforces exact
  review before cloud authentication. See [the runbook](docs/production-promotion.md).
- **P4.5 Prove rollback — live GCP accepted, 2026-12-20.** The owner-approved
  drill promoted a second signed, staging-accepted digest, then restored the
  baseline across control, feed, notebook, and the permanent batch job through
  the reviewed protected workflow. [Rollback run 50666397720](https://github.com/qtrpartners/jarvis/actions/runs/50666397720)
  passed application rollback/verification in 557.546 seconds against the
  900-second objective; its successful workflow took 819 seconds including setup
  and cleanup. Independent readback confirmed the restored digest, healthy
  services, successful batch output, stopped notebook, and removed verification
  key. Final Terraform review reported no drift. The compatible heartbeat-fixture
  scope and the earlier stalled-request queue delay are explicit in the
  [rollback acceptance record](docs/production-rollback-2026-12-20.md).
  Retain known-good digests/configuration and repeat the drill at least quarterly.
- **P4.6 Add release policy — complete locally, 2026-12-20.** The
  [release policy](docs/release-policy.md) defines UTC maintenance/migration
  windows, notice and recovery reserves, monthly dependency review, emergency
  patch procedures retaining existing approval/gates, and vulnerability deadlines
  (critical containment within 24 hours and remediation within 72 hours of
  discovery). The [release record](docs/release-record.md) captures owners,
  approvals, evidence and closeout; security and operational runbooks link to it.
  Timing and deadlines are operator obligations, not new automated enforcement.
  Publication/review and the first completed policy-based release record remain
  operational follow-through; this documentation does not claim a new live drill.

Exit gate:

- a commit reaches staging without a long-lived credential;
- production deploy and rollback are one reviewed workflow each; and
- release evidence maps the commit, lockfile, base image, SBOM, signature, digest,
  Terraform plan, and deployed environment; and
- cross-repository reads and promotion PRs use short-lived App tokens, while cloud
  deployment uses OIDC and production hosts possess no GitHub credential.

### Phase 5 — Production data and research functionality

Goal: replace examples with validated business workloads.

- **P5.1 Implement a generic cloud/local data-access plugin interface — complete
  locally, 2026-12-20.** Provide
  one versioned interface for market data and other datasets, with interchangeable
  adapters for approved cloud and local database sources. Jobs, notebooks,
  backfills, and research code use logical dataset names and portable requests;
  provider selection, connection details, and physical table/view mappings live
  in configuration. Switching an equivalent source requires configuration changes
  rather than changes to consuming code. Source selection is independent of the
  compute provider: local compute may query a cloud database and cloud compute may
  query any approved, reachable database. This completed P5.1 implementation is
  database-only and has no vendor fallback. Required P13 expands the target
  architecture with separately qualified SaaS/vendor/warehouse connectors and
  ingestion; it does not retroactively extend P5.1's implementation or evidence.

  Implementation: `jobs/common/data_access/` provides the version-one protocol,
  explicit registry, portable requests, Arrow batches, mapped schemas, safe
  provenance, read-only SQLite/PostgreSQL adapters, source-specific secret
  resolution, bounded connections/reads, cancellation and typed failures. Example
  OHLCV, P&L and VaR inputs use the interface; notebooks and DAG dispatch carry
  `RP_DATA_ACCESS_CONFIG`. The shared real-database conformance suite and the
  credential-free CI service job cover both engines. See
  [the usage and capability guide](docs/data-access.md). PostgreSQL protocol
  qualification uses an isolated local server; a managed-cloud endpoint, TLS and
  attached-identity secret retrieval still require environment acceptance. This
  does not claim provider production parity or a new cloud deployment.

  Required deliverables and acceptance:

  - Define a typed, versioned plugin protocol and explicit registration/loading
    mechanism. Keep provider SDKs, SQL dialects, authentication, and physical
    schema mapping inside adapters; do not branch on providers in consumers.
  - Define common dataset discovery/schema inspection, projection, typed filters,
    symbol and date/time-range selection, ordering, bounded batch iteration, and
    result schema/metadata contracts. Normalize types, units, nulls, time zones,
    calendars, identifiers, and correction/as-of semantics so equivalent queries
    have equivalent meaning across sources. Version dataset mappings explicitly.
  - Declare adapter capabilities for snapshots, point-in-time reads, incremental
    polling/CDC, and any separately approved writes. Validate required capabilities
    before execution; fail clearly when a source cannot satisfy the request.
    Never silently weaken consistency, drop filters, substitute current data for
    historical data, or switch sources. Keep writes outside the baseline read
    contract until ownership and transaction/idempotency semantics are approved.
  - Resolve connection/authentication profiles through existing configuration and
    runtime-secret boundaries. Support least-privilege cloud workload identity
    where available and approved local authentication without exposing credentials
    in query metadata, logs, configuration artifacts, or run manifests.
  - Standardize connection lifecycle, pooling limits, parameterized queries,
    pagination/chunking, timeouts, cancellation, bounded retries, and typed errors.
    Emit safe source/dataset, query/mapping revision, snapshot/as-of/watermark,
    schema and timing metadata sufficient for lineage and reproducibility.
  - Deliver at least one local and one cloud database adapter. Run the same
    conformance suite against both with equivalent seeded datasets: unchanged
    consumer code must produce equivalent schemas, rows, ordering and provenance
    semantics. Test malformed results, corrections/as-of boundaries, missing
    capabilities, permission/connection failures, retry/cancellation cleanup, and
    absence of vendor fallback. Document supported capabilities and limitations;
    only passing adapters are labelled supported. Engine choices remain open.
- **P5.2 Harden incremental database consumption — complete locally, 2026-12-20.**
  The feed now polls a sealed database change log through the P5.1 interface.
  SQLite/PostgreSQL state stores atomically commit materialized entity versions,
  deduplication receipts and checkpoints; immutable-range reconciliation, source
  epochs, gap/retention detection, correction/tombstone handling and quarantine
  prevent silent acknowledgement of invalid or missing data. The daemon emits
  lag/backlog/freshness/retry metrics, uses bounded reconnects and a freshness
  health check, and replaces vendor websocket acquisition. The shared real-DB
  tests cover restart, precommit failure, lost commit acknowledgement and killed
  processes. Validation profiles now exercise an empty database publisher.
  See [the source contract and recovery runbook](docs/incremental-consumption.md).
  Native CDC is not claimed; upstream CDC may populate the sealed-log contract.
  Managed-cloud identity/network, durable state restore, actual source sealing,
  representative load and live replacement acceptance remain environment work;
  earlier websocket heartbeat evidence does not qualify the changed feed.
- **P5.3 Define data contracts — complete locally, 2026-12-20.** Versioned raw/
  derived contracts enforce types, nulls, unique keys, numeric ranges, column
  relationships and source/ingestion timestamps. Full partition reads verify a
  database publication manifest, exact count, canonical checksum, timestamp bounds,
  contract hash and retained snapshot identity in one read transaction. Historical
  snapshot reads and bounded windows require explicit publications, including
  declared empty days. Rejections create private database quarantine receipts;
  filtered/unfinished/failed reads cannot authorize `_SUCCESS`. The harness retains
  verified input lineage and output-object checksums, and checks cached artifacts
  before skipping them. See [data contracts and publication](docs/data-contracts.md)
  and the example raw/derived schemas in `config/data-contracts/`. SQLite and real
  PostgreSQL conformance cover corruption, snapshot isolation, retained revisions,
  quarantine failures and publication bypasses. Real source-owner approval,
  immutable-history controls, permissions/retention and cloud acceptance remain
  deployment work; example schemas do not establish P&L/VaR domain correctness.
- **P5.4 Validate derived jobs — complete locally, 2026-12-20.** P&L now has an
  explicit frozen-position, single-currency linear price model with positive
  instrument multipliers and fresh marks. Risk measures observed historical
  book P&L with an inverted-CDF VaR and fractional-tail ES; it does not claim
  current-book revaluation. Database publication/ingestion cutoffs, pinned input
  plans, immutable artifact archives and explicit restatement/replay procedures
  prevent silent use of later corrections. Golden fixtures, independent numerical
  oracles and SQLite/real PostgreSQL tests cover tolerance, units, point-in-time
  boundaries and byte-identical replay. See [derived-job validation](docs/derived-jobs.md)
  for policy, v2 contract migration, single-writer requirements and model limits.
  Actual book/source/risk-owner approval, representative volume and cloud
  retention/restore acceptance remain deployment work.
- **P5.5 Introduce named resource classes — complete locally, 2026-12-20.**
  A versioned catalog defines `small`, `medium` and `large-memory`, with no
  approved accelerator class. DAGs/manual runs use named allocations; GCP has
  separate native definitions, AWS/ACI receive native sizing, and local Docker
  enforces CPU/memory limits. A shared SQLite/local or PostgreSQL/cloud ledger
  enforces class concurrency, aggregate capacity and daily maximum-envelope
  reservations across retries. The process supervisor enforces deadlines and
  kills descendants; native provider timeouts and cost attribution supplement it.
  Constrained container benchmarks retain matching numerical checksums and
  source/runtime identities. Real database contention tests and GCP mock-provider
  tests cover the controls. See [resource classes](docs/resource-classes.md) for
  policy, ledger migration, benchmark limits and rollout. Infrastructure apply,
  shared production ledger/credentials, representative cloud load/cost and
  recovery qualification remain deployment work.
- **P5.6 Add governed analysis access — complete locally, 2026-12-20.**
  Jupyter and research scripts use the P5.1 query interface with environment-bound
  approved database profiles, dataset grants, bounded parameterized reads and
  append-only query receipts. Profile/plugin substitutions and audit outages fail
  closed; raw and derived publication lineage is retained. Native PostgreSQL
  tests prove SELECT-only market access and INSERT-only audit permissions. A
  clean-kernel notebook and research script reproduce the same synthetic database
  result. Notebook market-file IAM grants are removed/denied; approved-endpoint
  egress defaults to deny on GCP, AWS and Azure. CI checks maintained examples for
  alternate input routes. See [governed analysis](docs/analysis-access.md) for
  setup, trusted-kernel limits and rollout. Source roles/credentials, effective
  live IAM/network restrictions, native database auditing and audit restore
  acceptance remain deployment work; this does not introduce multi-user tenancy.
- **P5.7 Exercise backfills — complete locally, 2026-12-20.** A repeatable
  synthetic drill runs five dates, 200 instruments and 60-observation risk windows
  through real SQLite/PostgreSQL job processes. SIGKILL at output-write and archive
  boundaries, retry from durable input plans, completed-day skips, byte-identical
  forced reruns, corrected database publication/downstream risk rebuild, original
  snapshot replay and duplicate-object rejection are exercised. The harness now
  checks exact output inventories; unpublished retries recover only recognized
  temporary objects and matching partial archives, preserving published archives
  and complete objects. See [backfill recovery and evidence](docs/backfills.md).
  Single-writer serialization remains required. Live source/volume, native cloud
  interruption, restored-state acceptance and the 30-day proving period remain
  environment work; this local drill does not bypass or qualify cloud quotas.
- **P5.8 Establish the research workflow — complete locally, 2026-12-21.**
  `ctl research init/check/build/run/status/logs/cancel/result/catalog/reproduce`
  and the Python API provide paired, stripped notebooks, clean-kernel tests,
  committed project images and harness-published schema-v1 manifests. Approved
  database publications, historical universes, UTC cutoffs, adjustment metadata,
  source/mapping identities, finite metrics and runtime inventories are checked.
  A detached Docker result was recovered and reproduced after deleting the
  submitting workspace and receipt, with identical metrics, code, runtime and
  database pins. Separate research identities/artifact storage and native cloud
  lifecycle adapters have SDK/mock infrastructure checks. AWS also has a pinned
  EFS-helper AMI recipe, team/environment roots, monitoring and a qualification
  tool for multi-host sharing, native denial and restore proof. See
  [workflow, evidence and rollout gates](docs/research-workflow.md).
  Live cloud execution/IAM/network qualification, building/booting the AWS AMI,
  multi-host EFS/alarm/backup-restore acceptance and the 30-day Phase 5 gate remain
  deployment work. V1 requires harmonized UTC calendars; exchange-calendar
  transformations and corporate-action calculations remain approved source
  contracts. Marimo, MLflow and OpenLineage are mandatory later work under P8;
  local P5.8 completion does not satisfy those deliverables.

Exit gate:

- at least one real database-to-derived-data workflow runs on schedule for 30 days;
- local and cloud database adapters pass the shared plugin conformance suite
  and equivalent-source switching requires no consumer-code changes;
- raw and derived market-data reads use the plugin and approved connections,
  including notebook and backfill paths; unavailable databases fail explicitly
  without contacting a vendor;
- freshness and correctness objectives are met and measured; and
- replaying any day is deterministic or produces a documented upstream-database
  correction delta; and
- a clean research project can reproduce a designated result from its code revision,
  environment digest, parameters, and immutable database input snapshot without
  relying on notebook-local state.

### Phase 6 — Observability, reliability, and operations

Goal: make failures detectable and recovery routine.

- **P6.1 Set service objectives — complete locally, 2026-12-21.** A versioned
  policy defines per-stream 30-day UTC targets: 99% scheduled freshness and
  completion, 99% database-consumer freshness/gap recovery, 99.5% control
  availability, 2-minute detection, 5-minute metadata RPO, 2-hour recovery,
  15-minute rollback and 10-minute critical-page acknowledgement. Zero-budget
  publication, provenance and attribution guards remain independent. Documented
  deadlines follow DAG timetable releases, including weekday risk intervals.
  The offline budget reviewer validates complete schedule/minute denominators,
  fractional budgets, unknown/missing evidence and release restrictions; it cannot
  authorize deployments. See [service objectives](docs/service-objectives.md) and
  [policy v1](config/operations/service-objectives.v1.json). Live measurement,
  dashboards, tested routing and the 30-day operating review remain P6.2–P6.7 gates.
- **P6.2 Export platform metrics — complete locally, 2026-12-21.** A bounded,
  versioned stdout catalog instruments job/admission outcomes, duration, verified
  publication and database-consumer connection/checkpoint/backlog/gap signals.
  Optional source-owned availability timestamps measure publication-to-commit and
  pending age without inferring missing lag or advancing checkpoints before the
  pending read is validated. A read-only control observer exports scheduler/queue
  state and private API/metadata health. The GCP host recipe bakes a host/container
  timer, private rotated log and Ops Agent pipeline. GCP descriptors export
  counters/sampled distributions, with scoped native Cloud SQL/VM/Cloud Run quota
  inventory and a bounded delivery verifier. See [metric export](docs/platform-metrics.md).
  Local tests, real Airflow/consumer Docker smoke, GCP mock contracts and Packer
  validation pass. Host/image rollout, cloud ingestion/quota availability and
  delivery qualification remain environment work. Dashboards, routing and the
  30-day review remain later Phase 6 gates; AWS/Azure sinks remain parity work.
- **P6.3 Build dashboards and alerts — complete locally, 2026-12-21.** Three
  scoped GCP boards and versioned warning/critical policies cover runtime faults,
  missing sources, all 14 per-stream service objectives, cost/quota, storage growth,
  backup, credential expiry, dependency review and deployment drift. A strict
  read-only evidence observer preserves unknown coverage; source collection and
  cloud rollout remain environment work. Routing preflight checks metadata only.
  New policies default disabled; critical activation requires explicit channels.
  **Paging destination selection and live routing tests are deferred at the user's
  request.** No live delivery or production compliance is claimed. See
  [dashboards and alerts](docs/dashboards-alerts.md).
- **P6.4 Add synthetic canaries — complete locally, 2026-12-21.** A paused-by-default
  15-minute GCP DAG exercises a dedicated bounded batch worker, isolated synthetic
  scratch object read/write/readback/cleanup, dedicated test-secret access,
  current-run remote log retrieval and an operator-provisioned notebook forward.
  Separate bounded result metrics, failure warnings and never-created/missing
  series policies preserve unknown coverage without business SLI contamination.
  See [synthetic canaries](docs/synthetic-canaries.md). Cloud rollout, tunnel
  provisioning, scheduling activation and live qualification remain environment
  gates; critical paging/routing tests stay deferred per user instruction.
- **P6.5 Write runbooks — complete locally, 2026-12-21.** A shared
  [incident-response entry point](docs/operational-runbooks.md) routes every
  catalog alert and all 14 service objectives to owned diagnosis, containment,
  recovery, stop conditions and closure evidence. Procedures cover scheduler,
  metadata/source databases, batch/partition failures, consumer gaps, permissions,
  credentials, quota/cost, rollback and metadata/artifact/state/notebook/host
  recovery. A private [incident record](docs/incident-record.md) preserves clocks,
  approvals, loss/unknowns, cleanup and handoff. Objective/alert runbook references
  and the packaged policy are synchronized. No live drill, production restore,
  notification or provider-parity qualification is claimed; fault qualification
  is tracked by P6.6.
- **P6.6 Run failure drills — local exercise implementation complete, 2026-12-21.**
  An isolated runner owns disposable PostgreSQL/Airflow fixtures and records ten
  fault/recovery scenarios: pre/post-commit kill, acknowledgement loss, malformed
  results, native database grant revocation/connectivity loss, batch timeout and
  cancellation, scheduler process loss and metadata logical restore. It requires
  native PostgreSQL coverage, bounded waits, exact fixture cleanup and aggregate
  evidence with source/image identities. See [failure drills](docs/failure-drills.md).
  Whole cloud VM loss, managed HA/PITR cutover, cloud IAM and private dependency
  faults remain explicit staging qualification gates; process/SQL drills do not
  substitute for them. Critical paging/live routing remain deferred per user
  instruction. P6.7 defines the operating cadence; Phase 6 live acceptance remains open.
- **P6.7 Establish operating cadence — policy and calendar complete locally,
  2026-12-21.** The [operating cadence](docs/operating-cadence.md), versioned
  [contract](config/operations/operating-cadence.v1.json) and importable UTC
  [calendar](config/operations/operating-cadence.ics) define daily health/security,
  weekly health/cost, monthly dependency/access, quarterly restore/rollback and
  annual threat/capacity reviews. Accepted owner/backup mapping, evidence,
  escalation, action tracking and retention use a private
  [review record](docs/operating-review-record.md). Existing Dependabot and staging
  recovery automation remain separate from manual sign-off. No external calendar
  events/notifications or completed reviews are invented. The 30-day live review
  is not started; critical paging stays deferred and Phase 6 live gates remain
  open. On 2026-12-22 the owner authorized Phase 7 engineering in parallel with
  those gates. This sequencing decision does not close Phase 6 acceptance or
  qualify another provider for production.

Exit gate:

- every production objective has a dashboard, alert owner, and runbook;
- synthetic failures page the intended destination and recovery is timed; and
- the platform completes a 30-day operating review with no unknown critical blind
  spot.

### Phase 7 — Provider parity

Goal: preserve portability with evidence rather than interface-only scaffolding.

**Started 2026-12-22 by owner instruction.** Engineering proceeds while Phase 6's
approved market-data source, critical paging, backup coverage and 30-day operating
acceptance remain open. Initial P7.1 validation used no AWS profile; account setup
and native qualification are P7.2 work. The [capability matrix](docs/provider-capabilities.md)
separates local implementation from native qualification; AWS and Azure remain
`experimental`.

- **P7.1 AWS worker and image-revision contracts — complete locally, 2026-12-22.**
  Normal Batch jobs require a digest-pinned ECR image and a non-secret shared
  PostgreSQL admission profile with `verify-full` TLS. The same profile is exposed
  to configuration rendering and all three resource classes; the worker receives
  access to the exact ledger secret and optional scoped KMS key. Image updates
  preserve supported registration settings and reject unsupported definitions.
  Actual locked Airflow operator/hook tests exercise AWS SDK submit and terminal
  success/failure responses for every class; Terraform mocks cover image/profile
  boundaries and policy scope. These are offline tests, not an AWS execution,
  quota, image-architecture, CA-delivery or IAM acceptance receipt. See the
  [AWS runtime guide](terraform/aws/README.md).
- **P7.2 AWS staging foundation and native contracts — complete natively,
  2026-12-23, in the approved synthetic staging environment.** Explicit
  [bootstrap](terraform/bootstrap/aws/README.md) and
  [live dev/stage/prod roots](terraform/live/aws/README.md) define protected state,
  account/region guards, private endpoints, budget visibility, restricted dispatch
  IAM, exact host/image pins and CA delivery. A dedicated protected PostgreSQL
  admission module and owner initializer separate runtime DML from administrative
  credentials; a pinned offline host recipe and six manual controller-driven
  contract DAGs are available. Separately approved bootstrap, private networking,
  qualified host/signed-image publication, SQL initialization and application
  deployment passed native checks. All six controller-driven cases passed:
  small/medium/large-memory success, controlled failure, retry after first failure,
  and timeout after worker startup. The 13 additional gates cover role/storage/
  secret/dispatch allow-deny, PostgreSQL TLS negatives, database-backed synthetic
  input, shared quota/concurrency, bounded admission outage/recovery, retained
  charges, actual output bytes/markers, native logs, host/image architecture,
  control health, cost/cleanup and a zero-change infrastructure plan. A temporary
  private control replacement verified persisted history; original hosts are
  stopped/protected and temporary compute is removed. The private operating
  ledger retains exact approvals, source/image/configuration, native identifiers,
  timings, earlier failed attempts and the disclosed operator receipt-serialization
  exception; no quota charge was refunded. Runtime cost estimates are provisional
  pending complete provider billing reconciliation. See the
  [native contract specification](docs/aws-staging-contracts.md).
  AWS retains `experimental` maturity pending an independent provider/production
  acceptance decision. MFA and real market-data source/model approval remain deferred; all
  raw and derived market inputs still require approved cloud/local database access.
- **P7.3 AWS operations and release qualification — complete for the approved
  synthetic staging scope; all eighteen native gates accepted on 2026-12-24.**
  See the [AWS operating guide](docs/aws-operations.md). The private ledger records
  thirty current metric series, dashboard/35-alarm readback, scheduled canaries
  and actual failed/missing alarm recovery; signed baseline/candidate promotion,
  exact accepted revisions, serialized leases and timed rollback; isolated SQL/PITR,
  eighteen-row admission/day-charge reconciliation, object/both-state restores,
  scheduled notebook backup and notebook EBS checksum recovery. SQL restores
  verified full TLS and matching contents in about 24/27 minutes. Both final plans
  have zero changes; owned temporary resources and clone-managed secrets are gone,
  and original hosts are stopped/protected. Delegated bounded engineering
  acceptance preserves earlier failures, observation times and the protected-stop
  gap. The conservative combined upper is USD 9.35 within USD 10; provider billing
  attribution remains pending. AWS stays `experimental`; independent maturity,
  production/paging, real-market source/model, MFA and expanded research/EFS
  qualification remain separate open gates.
- **P7.4 Azure job-service and runtime parity — started, 2026-12-24.** The
  [initial accepted-definition ARM client](docs/azure-container-apps-jobs.md)
  validates pinned manual-job templates and exact execution lifecycle through
  offline fixtures. Private environment/admission infrastructure, isolated live
  roots, and Airflow/CLI/research dispatch integration are now implemented and
  tested locally. The private staging foundation and empty environment now exist;
  the approved Pay-As-You-Go/Basic upgrade supplies sufficient dedicated-core
  quota, with qualification still bounded to one D16 node and $250/month.
  Native acceptance remains blocked on East US PostgreSQL access. Initial Support
  API requests failed with `InvalidSupportPlan`; the PostgreSQL portal request
  remains pending. Temporary private runner
  infrastructure is tested but unapplied. ACI remains the default until reviewed
  configuration enables Jobs; native Azure acceptance remains open. Replace ACI dispatch with Container
  Apps Jobs before calling Azure production ready, unless native load/reliability
  evidence justifies retaining ACI. Add explicit live roots, private networking,
  shared admission, identity, storage and the same runtime contract tests.
- **P7.5 Azure operations and independent provider acceptance.** Add budgets,
  monitoring, backup tests and release/rollback workflows; complete the same native
  qualification and operating acceptance as AWS/GCP. Keep the capability matrix
  current with environment, commit/image, evidence references and unresolved gates.

Exit gate:

- each production-labelled provider independently passes the definition in section 5;
- native evidence covers storage, identity, dispatch, output verification, secrets,
  logging, promotion, rollback and recovery; and
- an explicit provider maturity decision records accepted ownership, operating
  coverage and unresolved limitations. Local tests alone cannot change maturity.

### Phase 8 — Required research platform additions

Status: required; JPR-024/025 Marimo runtime and deterministic fixture are
implemented and locally qualified as of 2026-12-24. JPR-026/027 deployment,
authenticated readiness, shared storage selection and image/configuration rollback
are implemented; see [Marimo operations](docs/marimo-operations.md). JPR-028/029 passed
all-provider browser/release gates and shared-code research validation in merged
#141. The published GCP candidate runs both editors and passed live tunneled
save/reopen, authenticated WebSocket, shared-file and deterministic fixture checks.
[JPR-030](docs/notebook-pilot.md) has passed live two-editor restart, workspace-preserving
host replacement, isolated identity-free snapshot restore and forced-unhealthy rollback.
The full preparation memory window passed. The owner withdrew both five-day pilot requirements on December 28; explicit
operating/research acceptance remains open; see [ADR 0002](docs/adr/0002-marimo-runtime.md).
The [December 26 recovery record](docs/notebook-deployment-recovery-2026-12-26.md)
documents verified accepted-state recovery and a native unhealthy-candidate rollback
after deliberate controller termination. Notebook transactions now execute on the
host. The [recovery and pilot handoff](docs/notebook-pilot-acceptance-2026-12-26.md)
records the completed recovery gates and historical scheduling evidence. The
editor/dashboard observation jobs and pilot-dependent reviews are cancelled.
Joshua Myers remains assigned both review roles; no acceptance is prefilled.
See the [owner withdrawal](docs/pilot-requirement-removal-2026-12-28.md).
Platform maintainer coordinates delivery; research, data, security
and operations owners accept their respective gates. Named assignees are recorded
before execution. Reuse P5.8 implementations and qualify their outstanding live
gates instead of rebuilding them. The [research delivery matrix](docs/required-research-delivery-plan.md)
maps every section-12 capability to one accountable work item and acceptance test.

- **P8.1 / REX-001 — Marimo alongside Jupyter.** Deliver JPR-024–030 from the
  [Marimo plan](docs/marimo-project-plan.md): locked runtime, authenticated editor,
  deterministic shared-code examples, health/supervision, release/rollback,
  verified saved-source recovery and a staged pilot. Retain both notebook formats.
- **P8.2 / REX-002 — Tracking, catalog and lineage.** Deliver authenticated MLflow
  with a separate database, recoverable artifacts and retention; extend existing
  dataset discovery with ownership, licensing, quality and snapshot metadata;
  emit and reconcile OpenLineage from Airflow and the harness. Tracking/lineage
  outages must not corrupt an otherwise valid publication or lose queued events.
  Native GCP staging service/component engineering for
  JPR-021/022 is qualified on 2026-12-26; see the
  [acceptance record](docs/tracking-lineage-acceptance-2026-12-26.md). The frozen
  pilot/shared-runtime rollout, provider parity and integrated P8 production
  acceptance remain separate gates.
- **P8.3 / REX-003 — Locked profiles and managed compute.** Complete for GCP
  staging component engineering on 2026-12-27; see the
  [qualification record](docs/research-profiles-qualification-2026-12-27.md) and
  [profile and compute contract](docs/research-profiles.md). Frozen `core`, `quant`,
  `ml` and `gpu` digests reproduce maintained Jupyter/Marimo/batch results on
  native CPU, high-memory and one L4. Shared admission, immutable charge grants,
  owner attribution, idle/TTL/cancellation, daily GPU denial, SBOMs and signed
  provenance are evidenced. Temporary qualification resources are removed.
  AWS/Azure CPU recipes retain CI coverage; GPU v1 rejects those providers.
  Expanded native provider qualification, integrated P8 and independent production
  acceptance remain P8.8 gates. The qualified JPR-030 editor image/configuration stays unchanged.
- **P8.4 / REX-004 — Research observability and data governance.** Complete for
  GCP staging component engineering on 2026-12-27: native access/recovery checks
  pass and corrected native container-lifetime cost estimation differs by
  **0.6071% against the unchanged 10% limit**; see the
  [governance/observability contract](docs/research-governance.md) and
  [bounded staging plan](docs/research-governance-staging-plan.md). The implementation
  connects native individual authority, classified query/export grants, exact owner
  approvals, scoped freshness/quality/usage/cost/storage views and audit recovery.
  Temporary qualification resources are removed; original grants, passwords,
  charges and the frozen pilot are preserved. The [qualification record](docs/research-governance-qualification-2026-12-27.md)
  retains the original failed counter measurements and the
  [measurement correction](docs/evidence/research/rex004-cost-reconciliation-2026-12-27/README.md).
  Sampled counters remain unqualified; complete native lifecycle evidence supplies
  the corrected pricing window without another workload or inferred missing units.
  Provider invoice reconciliation, native AWS/Azure expansion and integrated
  P8/production acceptance remain separate gates.
- **P8.5 / REX-005 — Reports, cache and retention.** Complete for native
  PostgreSQL component engineering on 2026-12-27 in PR #152; see the
  [publication contract](docs/research-publication.md) and
  [qualification record](docs/research-publication-qualification-2026-12-27.md).
  Configurable immutable HTML/PDF with independent exact review and mandatory
  provenance, deterministic database result caching, correction invalidation,
  explicit bypass and scratch/active/published/regulated expiry/holds/recovery
  pass 38 publication cases and the 1,036-pass local regression. PostgreSQL 16/17
  CI repeats the native boundary. Workspace loss reproduces original approved
  snapshots, metrics and byte-identical reports. Temporary local resources are
  removed; no cloud deployment or frozen-pilot change is claimed. Owner-approved
  rollout, source/backup retention and integrated provider acceptance remain
  separate operating/REX-008 gates. All market-data reads use approved databases.
- **P8.6 / REX-006 — Per-user notebooks.** Complete at the managed Linux component
  boundary (2026-12-27); see the [operating contract](docs/research-tenancy.md) and
  [qualification record](docs/research-tenancy-qualification-2026-12-27.md).
  Maintained JupyterHub/DockerSpawner provides individually authenticated servers,
  native UIDs and database identities, private home/scratch and kernels, enforced
  resource quotas, explicit source grants, revocation and verified recovery.
  The complete native two-user scenario passes, including actual TLS reads,
  filesystem/PID/CPU limits, missing-mount and failed-provision isolation, unchanged
  restart deadlines, expiry without Hub, idle expiry and zero-resource cleanup.
  PostgreSQL 16/17 each pass 36 cases; the full local suite passes 1,072 tests.
  Production/provider IAM, storage and integrated rollout remain REX-008 gates;
  the frozen single-user pilot is unchanged.
- **P8.7 / REX-007 — Real-time collaboration.** Complete at the managed Linux
  component boundary (2026-12-27) in PR #154; see the
  [operating contract](docs/research-collaboration.md) and
  [qualification record](docs/research-collaboration-qualification-2026-12-27.md).
  Maintained Jupyter collaboration uses individually authenticated participants,
  explicit document grants and a separate edit-only account/UID/server. Actual
  two-browser concurrent edits, interrupted transport/reconnect, live revocation,
  native audit, authoritative immutable snapshots, generation-safe restore and
  private execution pass. Native idle shutdown preserves reserved charges and
  cleanup leaves zero owned resources. PostgreSQL 16/17 each pass 26 cases; the
  full local suite passes 1,098 tests. Marimo remains private; its collaboration
  is not exposed. Production/provider rollout remains separate. P8.8 / REX-008
  is next; the frozen single-user pilot is unchanged.
- **P8.8 / REX-008 — Integrated research/provider acceptance.** Complete the
  outstanding P5.8 cloud notebook-to-batch/reproduction, point-in-time and EFS
  qualification; exercise section-12 items 1–19 in GCP, then AWS and Azure.
  P11 adds the independently usable capabilities in items 20–27, reusing these
  native controls without changing the scope of historical P8 receipts.
  Preserve owner-approved exchange-calendar/corporate-action source contracts.
  JPR-023's calendar/version/action/universe implementation is
  [fixture-qualified](docs/point-in-time-qualification-2026-12-26.md) with native
  PostgreSQL, both notebook formats and detached publication. Source-owner
  approval and integrated cloud acceptance remain required. Include the P8.9
  dashboard publish/view/group-revoke/update/restore journey before closing this
  integrated exit; milestone numbers do not defer it until after acceptance.
  The [integrated verification plan](docs/research-integrated-acceptance-plan.md)
  and [bounded staging envelope](docs/research-integrated-staging-budget.md) track
  engineering preparation; they do not close the provider, dashboard-pilot or
  owner-acceptance gates.
- **P8.9 / REX-009 — Publish live Marimo dashboards.** Required; in progress under the
  [dashboard delivery plan](docs/marimo-dashboard-project-plan.md), DASH-001–006.
  DASH-002's owner workflow, isolated authenticated candidate checks and transactional
  update/rollback/unpublish have [native component evidence](docs/dashboard-release-qualification-2026-12-28.md)
  at approved source `d50690b`. #154 and #156 merged in order after explicit human
  approval and passing fixed-host recovery (RPO 31.189 seconds, RTO 355.586 seconds).
  The resulting main tree exactly matches the qualified source. Five fixed-host
  native load batches pass at 1.367–1.411 seconds p95; private-TLS batches pass at
  1.349–1.384 seconds, with the unchanged two-second/ten-viewer gate. Idle cleanup,
  reconnect and release controls pass. Earlier failures remain retained in the
  [GCP qualification](docs/dashboard-gcp-qualification-2026-12-28.md).
  Full observer rehearsal passes registry recovery, live revocation/unpublish and
  actual 900-second leases. Post-merge shared-runner load CI fails at 2.544 seconds;
  The explicitly approved CI correction #157 merged with 46/46 PR checks;
  fresh main `86dc672` passes all 46 after one retained functional-timeout replay.
  DASH-006 remains open for remaining technical/client/provider gates and explicit
  owner acceptance, without a minimum duration or dated observations. Both pilot
  calendars and their jobs were withdrawn. The approved exact private hostname/TLS,
  USD 11 GCP allocation and USD 5 cleanup reserve remain within USD 25; removal
  of five unused compute/IP hours reduces the modeled bound to USD 7.9835.
  Editor and dashboard technical acceptance remain independent.
  The [DASH-006 client handoff](docs/dashboard-gcp-client-acceptance-2026-12-28.md)
  records native macOS Safari/Firefox component results, added Linux Chrome/Firefox
  qualification lanes and still-open Windows/private-ingress evidence. Full client
  qualification and owner acceptance remain open; component results do not close them.
  After owner-approved #158/#159 merge, main `b27290f` passes all50 checks. The
  [private-GCP client handoff](docs/dashboard-private-gcp-client-handoff-2026-12-28.md)
  retains the input-pacing correction and native Safari/Chrome blockers. The
  [updated-viewer diagnosis](docs/dashboard-viewer-reopening-diagnosis-2026-12-29.md)
  confirms a stale Hub readiness redirect after deployment. The controller fix
  and regression tests await fresh candidate CI/review before exact-subject GCP
  qualification. All task resources are cleaned up and the VM is stopped;
  full DASH-006 remains unaccepted.
  Publish reviewed immutable native notebooks through a managed `marimo run`
  service at a stable HTTPS URL independent of the author's private workspace.
  Support explicit user/group view grants, fresh membership and active-session
  revocation, approved read-only data identity/disclosure, isolated viewer state,
  quotas/costs, health and versioned update/unpublish/rollback/restore. Reuse the
  Hub login and existing runtime/governance/publication primitives; qualify the
  distinct gateway and app boundary. Two viewers interact independently, a third
  is denied, user/group removal closes access, and host replacement recovers the
  URL and retained release. Require technical staging qualification and named
  research/security/data/operations acceptance; qualify providers under REX-008.
  Merged PR #156 implements the native release/group/gateway/data component slice;
  its Linux/browser proof does not establish complete service or deployment
  acceptance. The [engineering checkpoint](docs/research-integrated-acceptance-status-2026-12-27.md)
  retains exact proof scope and remaining blocking gates.

Exit gate: each research delivery-matrix row has retained functional, access,
recovery and operating evidence; two isolated users complete an authorized shared
research task; a saved notebook result is reproduced after workspace loss; tracking,
lineage, report and dataset identities agree; required CPU/high-memory/accelerator
profiles have native evidence; and each production-labelled provider accepts the
expanded contract. A reviewed live dashboard remains usable after the author
workspace stops, enforces individual/group access and viewer isolation, and passes
update, active revocation, rollback and host-loss recovery. P6 paging, backup
coverage and 30-day reviews remain required.

### Phase 9 — Required desktop and browser IDE integration

Status: required; planned. The platform/workspace maintainer owns implementation,
security owns access acceptance and operations owns lifecycle/recovery. Adopt the
useful M8/M11/M12/M13 requirements from the surveyed drafts through the current
contracts in [the IDE delivery plan](docs/ide-integration-project-plan.md).

Terminal-first amendment 2027-01-01: make one-time setup followed by installed
`ctl start` the primary development entry point. Start or resume an owned
workspace, attach its terminal, and optionally open Jupyter, Marimo or an IDE
through the same context. The [terminal startup plan](docs/terminal-start-project-plan.md)
defines defaults, local/remote selection, authentication, reuse, stop, diagnostics
and automation. Implement through IDE-001/003/004 and XPL-002/003/006 without
waiting for the console or project hub. This interface is required and planned;
production remains inspection-only and existing command semantics are preserved.

Production-release requirement 2027-01-01: ship an installed `jarvis` command
that defaults to this development startup flow, with `ctl start` as the explicit
controller interface. Support explicit `jarvis dev`, `jarvis stage` and
`jarvis prod` selection; production opens its authorized inspection surface,
and a bare command never inherits production from a prior session.
A versioned installer, first-run setup/authentication,
approved digest-pinned runtime, update/rollback and native-platform support must
work outside the source tree without manual Docker commands. IDE-001/003/004 and
XPL-002/003/006 deliver it; IDE-007 and XPL-007/008 verify released artifacts.
The repository local launcher is interim and cannot close this release requirement.
See [production terminal delivery](docs/terminal-start-project-plan.md#required-production-release-command--added-2027-01-01).

- **P9.1 / IDE-001 — Environment and workspace contract.** Add atomic `ctl env`
  selection for development/testing/production and a versioned workspace manifest
  binding user, environment, source, digest, configuration, approved databases,
  extensions, resources, ports and lifetime. Reject inconsistent targets.
- **P9.2 / IDE-002 — Shared approved-run API.** Reuse and extend existing run and
  research contracts for CLI, desktop and web; persist status/logs/cancellation,
  manifests and audit independently of the editor connection. Testing uses clean
  candidates; production permits only registered jobs from accepted signed images.
- **P9.3 / IDE-003 — Local desktop integration.** Qualify VS Code and JetBrains
  local dev-container and remote edit/test/debug paths, plus a third compatible
  client such as Zed under a documented support matrix.
- **P9.4 / IDE-004 — Isolated remote workspace lifecycle.** Implement `ctl ide`
  start/open/status/stop/doctor, individual identity/storage, restricted tunnels,
  quotas, idle/absolute expiry, cost labels and verified cleanup. Reuse P8.6's
  identity/storage provisioning rather than building another tenancy system.
- **P9.5 / IDE-005 — Web launch and authorization.** Deploy environment-fixed
  SSO/MFA-protected console launch/status/run surfaces and an HTTPS IDE gateway;
  qualify a browser editor in an ADR. Authorize HTTP and WebSocket connections
  per user/workspace, with session revocation and no direct backend ingress.
- **P9.6 / IDE-006 — Production inspection.** Pin an isolated read-only surface
  to deployed source/image; deny arbitrary terminal, write, install, task/debug
  execution and production credential access on the server. Provide a dedicated
  source/log viewer where a general IDE cannot enforce the profile.
- **P9.7 / IDE-007 — Joint acceptance and provider rollout.** Verify desktop and
  browser loops, copied-link/cross-user/cross-environment denial, active-session
  revocation, approved previews, save/reconnect, replacement/restore, upgrades and
  rollback. Qualify GCP first, then independently AWS and Azure.

Exit gate: all IDE delivery rows pass; desktop and browser clients use the same
accepted workspace/run contracts, identity isolation and data restrictions; source
survives replacement according to the declared recovery policy; expiry removes
resources and identity; production restrictions hold on every exposed API; and
provider/client limitations are explicit. Notebook browser access alone does not
satisfy the browser IDE gate. Full project completion requires P8–P14 as well
as the outstanding P0–P7 gates.

### Phase 10 — Required macOS, Windows and Linux support

Status: required; planned. Platform owns portability, developer experience owns
installation/client integration, release engineering owns the compatibility
matrix/CI and operations accepts lifecycle/recovery. The detailed
[cross-platform delivery plan](docs/cross-platform-delivery-plan.md) defines the
support contract and common acceptance journey.

- **P10.1 / XPL-001 — Supported combinations.** Pin maintained OS releases,
  shells, CPU architectures, browsers and runtime tools. Require Intel/Apple
  Silicon macOS, x86_64 Windows PowerShell plus WSL2, and x86_64/arm64 Linux.
- **P10.2 / XPL-002 — Setup and diagnostics.** Deliver repeatable install/update/
  removal, native host CLI dependency isolation and actionable prerequisite checks.
- **P10.3 / XPL-003 — Portable controller.** Fix Unix-only user IDs, host paths,
  quoting, permissions, cancellation and cleanup without requiring elevated use.
- **P10.4 / XPL-004 — Architecture/runtime parity.** Qualify Linux amd64/arm64
  images, dependencies and explicit emulation behavior; retain per-architecture
  digest identity and build-once production promotion.
- **P10.5 / XPL-005 — Files and persistence.** Qualify Windows/WSL/container path
  conversion, CRLF/LF, case/Unicode, mounts, ownership/ACLs, SQLite and notebook
  persistence, atomic writes and recovery.
- **P10.6 / XPL-006 — Client workflow parity.** Integrate P9's desktop and browser
  clients on every required host, including remote access, reconnect and save.
- **P10.7 / XPL-007 — Compatibility CI.** Add native three-OS CLI checks and
  architecture/runtime tests; qualify actual Docker Desktop/WSL2 and GUI paths
  on suitable machines rather than treating unavailable capabilities as passes.
- **P10.8 / XPL-008 — Release acceptance.** Demonstrate clean setup, equivalent
  fixture results, interruption/reboot, cross-machine source reuse, upgrade,
  rollback and removal in every required cell; publish evidence and limits.

The native host CLI controls the same Linux container runtime on all three OSes;
production service hosts remain Linux. Native Windows Airflow/systemd services
are not required. XPL-001–005 can start alongside P8/P9; final client acceptance
depends on their implemented features and does not duplicate provider delivery.

Exit gate: all XPL items and declared required matrix cells pass without source
patches or undocumented shell workarounds. Publish supported versions, measured
performance budgets, troubleshooting and recovery evidence. A browser session or
one successful Linux build cannot close this mandatory full-completion gate.

### Phase 11 — Required integrated team research platform

Status: required; TEAM-001/002 scoped source merged in PR #203 (2027-01-02),
with deployed qualification pending; TEAM-003 in progress;
TEAM-004–008 planned.
The opt-in [project hub](docs/project-hub.md) adds native dataset/personal checkpoint
discovery, own workspace state/checkpoint/notebook handoff and completed runs
through reviewed publications with exact authorized HTML/PDF opening, plus exact
active dashboard releases and guarded native viewer opening, shared-notebook
snapshots/inert source opening and retained source commit references. Installed
setup targets/saved logins now support project commands and bounded cross-Hub
discovery. Explicit verified manifest registration now supports completed-run
history without a published report and links exact matching reports. The remaining
[deployed qualification](docs/team001-staging-qualification.md) target is
the user's existing development/staging Hub; URL/test access are pending.
Source review and deployed qualification remain.
TEAM-002 now supplies [optional versioned research records](docs/research-records.md)
through Hub/API/installed CLI, immutable revisions and template versions, current
project/record/source checks, explicit sharing, conflict/idempotency protection,
approved retention and complete study backup/restore. See its
[verification record](docs/team002-verification.md); source review and matching
staging/client/full-environment qualification remain required.
TEAM-003 now supplies the [synthetic agent inspection slice](docs/agent-connection.md):
selected local Codex CLI 0.180.0 / stdio adapter 1.0.0, exact retained workspace
source/evidence, expiring grants and current native permission/disclosure checks.
[Revision-checked source editing](docs/agent-editing.md) now adds exact human
approval, native version/permission checks, retained checkpoints/receipts and
fenced recovery of uncertain writes. [Bounded kernel execution](docs/agent-kernel.md)
adds separately approved exact code in one designated dedicated synthetic kernel,
current source/authority checks, metadata-only receipts and owned cancellation.
[Durable-run submission](docs/agent-runs.md) adds exact approved requests, current
input/disclosure checks, pinned explicit GCP profiles, non-replaying submission
and human-only execution readback, qualified with synthetic provider fixtures.
[The scoped repository broker](docs/agent-repository.md) adds separately approved
exact source exports, current native/GitHub rights, fixed operation branches and
draft PRs, with non-replaying uncertainty and human-only readback. The reference
sequence is implemented locally with synthetic fixtures; current source CI/review,
live provider and deployed acceptance remain. Real research/model access stays
disabled. TEAM-001/002 scoped source merged in PR #203 on 2027-01-02;
their matching staging/client/full-environment qualification remains required.
Originally added 2026-12-29. The platform/product maintainer
coordinates the [team research delivery plan](docs/team-research-project-plan.md).
Research owns findings/methodology; identity/security and data owners accept
authority/disclosure; operations accepts lifecycle, capacity and recovery. Name
assignees before implementation. Reuse P8 runtime, identity, provenance and
publications, P9 environment/editor/run contracts and P10 client qualification.
No deployment or operating acceptance is claimed by this implementation slice.
Support individual, segregated and joint work through independently usable
capabilities and configurable fields, templates, statuses and review policies.
Study records, protocols and method reviews are optional; notebooks, IDEs, runs
and dashboards do not depend on following a prescribed research process.

- **P11.1 / TEAM-001 — Unified project hub and search.** Provide one permission-aware
  project page connecting owners, source, workspaces, datasets, runs, tracking,
  reports, documents and dashboard versions. Define a versioned control API and
  rebuildable search projection; denied users cannot learn restricted metadata,
  snippets or counts. Extend P9's narrower launch/status console.
- **P11.2 / TEAM-002 — Research lifecycle.** Version research questions, hypotheses,
  assumptions, evaluation protocols, evidence and decisions, including negative
  and inconclusive findings. Offer configurable fields and states for optional
  use. Preserve version history and exact evidence links; expose stale references
  after corrections.
- **P11.3 / TEAM-003 — Agent-harness and Git/GitHub integration.** Qualify one
  reference harness and documented Jupyter/Marimo/file/run/IDE-context adapters,
  with expiring per-user/project/environment capabilities and a scoped repository/
  PR broker. Promote the selected Mos/agent proposal into this required work;
  preserve independent review/release authority and approved model-data disclosure.
- **P11.4 / TEAM-004 — Artifact discussion and review.** Add version-bound comments,
  annotations, mentions, review requests and resolutions on charts, runs, reports
  and dashboard releases. Current object permissions and attribution apply;
  discussion resolution does not substitute for publication or method approval.
- **P11.5 / TEAM-005 — Self-service team/access lifecycle.** Add approved project
  onboarding, access requests, directory/group reconciliation, offboarding and
  ownership transfer over existing native grants. Prevent self-approval, stale
  membership, revoked sessions/deliveries and orphaned projects.
- **P11.6 / TEAM-006 — Shared research document library.** Index authorized papers,
  documents and notes with immutable versions, extraction status and source
  citations. Apply current permissions to originals, search, derived indexes,
  caches and agent retrieval; retain explicit licensing/classification boundaries.
- **P11.7 / TEAM-007 — Research subscriptions and notifications.** Provide opt-in
  in-app notifications and approved channel adapters for runs, reviews, corrections,
  stale findings and dashboard releases. Recheck audience at delivery; deduplicate,
  bound retries and respect unsubscribe/retention. Existing paging deferrals stand.
- **P11.8 / TEAM-008 — Optional methodology and review tools.** Support versioned
  protocols, baselines, metrics, sensitivity/comparison evidence and review
  decisions when users choose them. Teams configure their own policies; no
  mandatory protocol timing, reviewer count or method-acceptance gate is imposed.
  Missing metadata remains explicit rather than inferred.

Verify each capability and its exposed API/adapter boundaries for authorization,
version integrity, revocation and recovery, including use without studies or
reviews. There is no prescribed team acceptance scenario. The full platform
requires delivery of P11 in addition to P0–P10. No new pilot duration is added.

### Phase 12 — Required usability, scheduling integration and measured efficiency

Status: required, planned; added 2027-01-01. The source-referenced
[survey/delivery plan](docs/usability-efficiency-project-plan.md) defines owners,
dependencies and technical checks for UX-001–012. Platform/product coordinates;
developer experience, workspace/runtime, research/data, identity/security, release
engineering and operations own the relevant rows. Name implementers and technical
reviewers before work. Reuse existing APIs and qualify changed surfaces; count
shared P8–P11 implementation once.

Scope amendment 2027-01-01: required ES-01–07 in the
[efficiency/security delivery plan](docs/efficiency-security-project-plan.md)
extend UX-009/010/011 and existing runtime/identity contracts with the concrete
survey findings below. Their evidence remains local/code-level until each item
passes implementation and affected native qualification. These ES slices extend
the required PERF-001–009 plan integrated alongside them; shared work is counted
once and opt-in warm capacity remains bounded and measurement-dependent.

ES-01 source/local qualification is complete through explicit native NULLS LAST
and matching-index tests on SQLite and PostgreSQL 16/17; see the
[qualification and rollback](docs/es01-ordering-qualification.md). It retains
null/duplicate/checksum/permission contracts and older/custom-adapter fallback.
The evidence covers synthetic query-stage behavior, not production deployment
or completion of broader PERF-003/009, ES-02 or ES-04–07 or P12.

ES-03 source/local qualification implements one end-to-end database read deadline,
including authority/credentials/connect/retries, query/fetch and bounded cleanup;
see [qualification and rollback](docs/es03-read-deadline-qualification.md). Native
driver waits and contained SDK/DNS workers preserve current grants and validation,
with explicit unsupported driver/plugin limits and unresolved-cleanup failures.
It supplies ES-05's deadline foundation; scoped SDK reuse, live provider
qualification and production deployment retain their independent gates.

ES-04 source/local qualification removes native registry operations from existing
Hub workspace/dashboard/collaboration request loops using bounded worker lanes,
owned connections and batched Hub-thread ORM projection. Post-await authority,
revision/generation, cancellation and recovery boundaries have native fault tests;
see [qualification and rollback](docs/es04-bounded-registry-qualification.md).
This supplies SS-05's execution foundation; per-principal/ingress limits and
production enablement remain separate gates.

- **P12.1 / UX-001 — Installed entry point.** Deliver production `jarvis`, explicit
  dev/stage/prod selection and the terminal plan's defaults/production boundaries.
  The first bounded installed startup slice implements those entry points,
  retained local development and current Hub lifecycle access; see
  [the interface](docs/terminal-start.md) and
  [verification record](docs/packaged-start-verification.md). Full release/matrix
  qualification and additional client adapters remain required.
- **P12.2 / UX-002 — Guided setup and context.** Discover authorized projects,
  environments and data profiles; guide login/renewal and an offline synthetic
  example without requiring infrastructure administration or manual tokens.
  Target-bundle setup, project selection and private validated Hub-token login
  are implemented in the startup slice. Automated identity/profile discovery,
  token-free renewal and OS keychain integration remain open.
- **P12.3 / UX-003 — Clients and development scheduling.** Open qualified Jupyter,
  Marimo and IDE clients without manual tunnels. Deliver AF-001–006's optional
  development Airflow profile, project scheduling/preflight, input readiness,
  console/hub Airflow view with native-UI access and reviewed promotion. Default
  terminal startup does not start Airflow; notebooks remain independently usable.
  The first managed Hub notebook slice implements installed
  `jarvis --open jupyter|marimo`, workspace reuse, current authority/readiness
  checks and credential-free browser/headless handoff. Production editors are
  denied before mutation. See [usage](docs/terminal-start.md#open-a-managed-notebook)
  and [verification](docs/notebook-opening-verification.md). Local notebook/IDE
  adapters, broader qualification and AF-001 remain separate open work.
- **P12.4 / UX-004 — Unified runs.** List/watch/status/log/cancel/result/reproduce
  by authorized project and stable/short ID, connecting research/native jobs and
  Airflow tasks to durable references without manual receipt paths.
- **P12.5 / UX-005 — Guided dashboard publishing.** Manage persisted operation IDs,
  current versions, conflicts and stable URLs over existing publication controls.
- **P12.6 / UX-006 — User diagnostics.** Identify setup, identity, permission,
  quota, endpoint, image and storage failures with safe codes and repair guidance.
  `ctl start --doctor` provides read-only local/remote checks and safe human/JSON
  errors for the first startup slice. Wider backend quota/storage diagnosis and
  the full supported-boundary qualification remain required.
- **P12.7 / UX-007 — Reliable CLI.** Correct legacy child exit propagation and
  validate generated-configuration projection; standardize help, human/structured
  output and optional completion without silently breaking machine interfaces.
  The independent legacy controller fix and opt-in completion are implemented;
  see the [verification record](docs/ux007-ux008-verification.md). The installed
  startup facade adds human/JSON output under UX-001; supported-boundary
  qualification remains open.
- **P12.8 / UX-008 — Tested onboarding/tool versions.** Separate user/contributor/
  operator paths, exercise a complete first-result example and use one reviewed
  source for documented installer/build/workflow versions.
  Distinct paths, a runnable synthetic preview and generated toolchain references
  are implemented in the same slice. Native/container matrix observations remain
  required; see the [verification record](docs/ux007-ux008-verification.md).
- **P12.9 / UX-009 — First use/reconnect.** Pull verified compatible immutable
  release images, cache them and resume compatible work; measure first/warm start
  and cleanup, with explicit refresh and rollback.
- **P12.10 / UX-010 — Input/cache efficiency.** Measure read/validation/compute
  cost and cache reasons; implement justified bounded improvements preserving
  current grants, exact input/source/runtime identity and mandatory validation.
  PERF-001–009's [detailed plan](docs/performance-efficiency-project-plan.md)
  extends this work plus UX-009/011 and AF with scheduler capacity, streaming,
  query plans/intermediates, sweeps/coalescing, placement and warm execution.
  PERF-009 establishes stage-level correctness/performance regression baselines.
- **P12.11 / UX-011 — Trusted efficient CI.** Measure queue/build/test/cache cost;
  implement conservative dependency-aware check selection and compatible shared
  caches, retaining affected checks and full release/scheduled qualification.
- **P12.12 / UX-012 — Work continuity.** Expose saved/checkpointed/committed state
  and scoped reconnect/recovery/source-sync without overwriting source conflicts
  or promising survival of unsaved process memory.
- **ES-01 — Database ordering and plan tuning.** Remove avoidable sorts only with
  verified non-null/order/collation semantics or compatible reviewed indexes.
  Retain independent SQLite/PostgreSQL plan and correctness/regression evidence.
- **ES-02 — Bounded validation and streaming.** Precompile invariant checks,
  qualify vectorized/exact bounded uniqueness handling and eligible streaming
  consumers. Measure byte/peak-memory bounds and preserve checksum, completeness,
  point-in-time and numerical guarantees across batch boundaries.
- **ES-03 — End-to-end read budgets.** Start the total deadline before authority/
  credential/connect work; bound retries/query/fetch/cancel and cleanup. Separate
  total/query-stage timings and reject successful completion after the total budget.
- **ES-04 — Responsive Hub authority.** Move remaining blocking registry work
  off the event loop through bounded operations; preserve connection/ORM thread
  ownership, current grants, post-await checks and mutation/recovery ordering.
- **ES-05 — Scoped SDK transport reuse.** Measure and reuse appropriate cloud
  transports with explicit retry/deadline/close policies. Keep secret/version/
  rotation checks fresh; no unreviewed global credential-value cache.
- **ES-06 — Governed preparation reuse.** Expose input/cache preparation cost and
  reuse exact-version validated inputs only with fresh permissions/policy/source/
  runtime identity and equivalent immutable proofs. Retain rereads where needed.
- **ES-07 — Efficient trusted CI.** Deliver UX-011's affected-work classifier,
  scoped persistent caches and proven test deduplication. Preserve required check
  reporting, PR/publication trust separation and full release/scheduled coverage.

The optional [Tailscale backend](docs/tailscale-access-project-plan.md), TS-001–006,
extends UX-001/002/003/006/009/012 and IDE-004/005: explicit backend/context selection,
private routes, separate network/application identity, connection diagnostics,
reconnect/active-session revocation and native lifecycle/recovery. Keep qualified
non-Tailscale paths independently usable and production restrictions unchanged.
Do not enable Funnel or use a public fallback for private research services.

Exit: declared UX and ES capabilities and native boundaries pass their technical checks,
confirmed CLI/documentation issues are corrected, and efficiency work retains
baselines and explicit measured decisions. Missing evidence stays unknown. P12
is required for full completion, with existing provider/runtime/access/recovery
gates unchanged. No mandatory team journey, participant count, method gate or
pilot duration is added. Quick fixes and foundations can proceed alongside P8–P11;
neither a complete frontend nor full expanded provider parity is a serial prerequisite.

### Phase 13 — Required reusable connectors and data ingestion

Status: required, planned; added 2027-01-01 at the project owner's request.
The [connector and ingestion delivery plan](docs/connectors-ingestion-project-plan.md)
defines contracts, reference adapters, dependencies and technical acceptance.
Platform/data engineering coordinates; identity/security, source/data owners,
developer experience and operations own their respective gates. Name assignees
before implementation. Reuse P5/P8 dataset/publication/state/lineage controls,
P9 environment/run APIs, P11 scoped integrations and P12 setup/scheduling UX.
Current implementation and historical acceptance remain database-only; this
phase expands required scope without claiming delivered connections.

- **P13.1 / CONN-001 — Shared connector contract.** Deliver a versioned protocol,
  reviewed registry, explicit capabilities, environment/project-bound connection
  profiles, dataset mappings and sync specifications. Keep upstream SDK/dialect
  details in adapters; preserve existing database readers and consumer code.
- **P13.2 / CONN-002 — Authentication and authority.** Reuse runtime secret stores;
  add scoped API-key/bearer, OAuth2 consent/refresh/revoke and qualified warehouse
  authentication. Separate user/workload, source-read/destination-write and external
  mutation grants; test expiry, concurrent refresh, isolation and redaction.
- **P13.3 / CONN-003 — Resumable ingestion engine.** Provide bounded pagination,
  shared rate limits, safe retries, full/incremental sync, backfill, durable
  checkpoints/leases, deterministic deduplication, correction/deletion handling,
  quarantine and immutable publication before checkpoint advancement.
- **P13.4 / CONN-004 — Reference SaaS adapters.** Qualify GitHub metadata and Slack
  authorized-content ingestion through the shared runtime; publish an adapter
  authoring/conformance guide. Reuse TEAM broker/library/notification authority;
  an ingestion connection does not grant external write or message authority.
- **P13.5 / CONN-005 — Direct market-data vendor ingestion.** Implement licensed
  historical API/SDK/bulk acquisition and streaming feeds without requiring an
  upstream database. Qualify named vendor(s), entitlement checks, source/time/
  revision semantics, corrections, backfill and stream-gap recovery. Publish
  governed datasets and preserve point-in-time research correctness.
- **P13.6 / CONN-006 — Snowflake and other warehouse ingestion.** Deliver Snowflake
  first, followed by BigQuery, Redshift and Databricks SQL. Each supports approved
  discovery/query and materialized full/incremental ingestion or explicit snapshot
  reconciliation, bounded extraction, type mappings, cancellation, provenance,
  query/compute/egress limits and safe staging/cleanup where applicable.
- **P13.7 / CONN-007 — Common user and scheduling workflows.** Provide authorized
  connection discovery/test/preview and ingest plan/run/status/cancel/backfill/
  reconcile through CLI/API/Python/notebooks and scheduled batch. Reuse durable
  run IDs, production workload approval and dataset-ready events. Hub integration
  consumes the same APIs and is not required to start backend delivery.
- **P13.8 / CONN-008 — Qualification and operations.** Retain real-source adapter
  evidence, affected compute-provider/client compatibility, auth/state recovery,
  quota/freshness/lag/cost monitoring and upgrade/rollback runbooks. Source outage
  never causes silent substitution or a successful incomplete publication.
- **P13.9 / CONN-009 — Local and shared-file intake.** Add client uploads and
  approved local/SMB/NFS roots with separate source ACLs/Jarvis grants, stable
  capture, scoped credentials and native client/container path handling.
- **P13.10 / CONN-010 — File parsing and publication.** Qualify CSV/TSV, Parquet,
  JSON/JSONL and Excel `.xlsx`/`.xlsm` data extraction with explicit schemas,
  worksheet/table/range and formula-cache policies. Preserve original bytes,
  provenance, bounded parsing, point-in-time validation and immutable publication.
- **P13.11 / CONN-011 — File workflows and reconciliation.** Reuse common CLI/API/
  notebook/scheduled-run interfaces for select/upload/preview/map/import/status/
  cancel and folder scans. Separate original download, preview and dataset grants;
  handle file replacement/deletion, deduplication and dataset-ready publication.
- **P13.12 / CONN-012 — File qualification and recovery.** Independently qualify
  required formats, local/shared access, native clients and affected compute
  providers. Test untrusted parser isolation, source changes, missing/revoked
  shares, capture/publication/checkpoint failure, replay/restore and rollback.

The [file delivery plan](docs/file-ingestion-project-plan.md) defines owners and
acceptance for these four added items. Existing CONN-001–008 keep their scope;
file work reuses their shared contracts and P12/P14 budgets/controls. Uploading
a macro-bearing workbook does not execute VBA, recalculate formulas, refresh
external links or reproduce its Excel-specific interactive dashboard.

Exit: every reference adapter in the detailed plan independently passes auth,
access-denial, ingestion/publication, cost and recovery checks; existing database
conformance still passes. All declared source/provider/client cells have evidence
or remain explicitly unsupported during staged delivery. New paths stay disabled
until qualified. P13 is required for full completion and may proceed alongside
P8–P12. No pilot duration or production deployment is authorized by this plan edit.

### Phase 14 — Required security strengthening

Status: required, planned; added 2027-01-01 at the project owner's request.
The [efficiency/security delivery plan](docs/efficiency-security-project-plan.md)
owns per-item dependencies, technical gates and sequencing. Security/release,
identity, runtime/workspace/network and operations own their respective rows;
assign named implementers and reviewers before each slice. Preserve existing
production approvals, source entitlements, permissions and recovery controls.
Priority labels indicate engineering order, not a demonstrated vulnerability rating.

- **P14.1 / SS-01 — Complete scan inventory and freshness.** Retain all-severity
  fixed/unfixed findings separately from the blocking merge gate; rescan deployed
  digests/SBOMs against current advisories on a declared cadence. Bind coverage/
  freshness to exact runtime/service/lock identity, enforce existing remediation
  and exception expiry, and reject failed/stale/unknown scans as clean evidence.
- **P14.2 / SS-02 — Authenticated Hub metadata transport.** Validate verified
  hostname/CA TLS for remote production PostgreSQL, or an explicitly qualified
  authenticated proxy/socket contract. Reject downgrade/override settings and
  test wrong-host/CA, rotation and redacted connection failures.
- **P14.3 / SS-03 — Deterministic production identities.** Select approved managed/
  workload credentials explicitly; a missing identity cannot fall back to unrelated
  environment/developer credentials. Qualify supported federation separately and
  keep local developer chains explicit.
- **P14.4 / SS-04 — Consistent runtime hardening.** Qualify a per-role minimum for
  legacy Jupyter/feed and other supported services: non-root, capability/privilege
  restrictions, read-only root, bounded writable mounts and CPU/memory/swap/PID/
  supported seccomp/AppArmor policy. Preserve persistence, logs, checkpoint and
  recovery behavior; document legacy and managed multi-user boundaries accurately.
- **P14.5 / SS-05 — Request and authority budgets.** Enforce byte/type limits before
  decode, compatible proxy/server body/header/time limits and bounded per-principal/
  project/service work queues. Test overload and slow/malformed requests without
  starving revoke/stop or weakening current-grant checks.
- **P14.6 / SS-06 — Atomic firewall lifecycle.** Reconcile controller-owned egress
  rules with uninterrupted deny coverage. Inject command/restart/cleanup failures
  against running fixtures on each supported Docker/firewall backend; preserve
  ownership, allowed connections, IPv6 policy and metadata/cross-user denials.
- **P14.7 / SS-07 — External connector transport and credentials.** Gate P13 source
  enablement on destination/tenant/account, resolved-address/redirect/proxy/TLS,
  cross-origin credential and response/decompression bounds. Qualify OAuth grants/
  refresh/revoke, explicit private warehouse profiles, reader/scan/compute/egress
  budgets, immutable input identity and export staging cleanup.

Exit: every SS item and affected declared provider/source/client cell has current
native allow/deny, failure/recovery and release evidence, with documented supported
limits and rollback. Unknown cells remain unsupported during staged delivery;
all required gates must close for full project completion. ES work stays in P12;
shared controls are implemented once and P13 adopts SS-07 before source enablement.
P14 can proceed alongside P8–P13. No new pilot duration is introduced and the plan
does not itself fix a finding or authorize production changes.

## 7. Verification matrix

| Layer | Pull request | Staging | Production/drill |
|---|---|---|---|
| Python | unit, types, lint, architecture rules, job fixtures | real adapter contract and synthetic DAG | data-quality and freshness canaries |
| Image | clean frozen build, role smoke, SBOM, vulnerability policy | run by digest through every role | signature/admission verification and rollback |
| Terraform | format, validate, lint, policy, speculative plan | apply and idempotent re-plan | reviewed plan, drift detection, restore of state |
| GitHub access | ruleset/config tests, explicit workflow permissions, App permission review | cross-repo allow/deny tests and OIDC claim test | quarterly team/App/PAT/deploy-key audit and emergency-access exercise |
| IAM/secrets | static policy checks | positive and negative role tests | quarterly access review and secret rotation |
| Storage | local atomicity/idempotency tests | cloud lifecycle and version recovery | sampled recovery and retention audit |
| Database | migration compatibility | backup restore and application smoke | scheduled PITR drill |
| Batch | dispatcher contract | success, failure, timeout, retry, large-memory test | SLO, quota, cost, and rollback evidence |
| Database consumer | query/result and checkpoint state-machine tests | disconnect, malformed results, checkpoint replay, no vendor fallback | lag/gap alert and reconciliation drill |
| Hosts | image build and policy scan | replacement, reboot, disk restore | rolling replacement and incident exercise |
| Notebook storage | mount/ownership configuration tests | EFS TLS/IAM allow/deny, multi-host visibility, backup restore | missing-mount fail-closed test and quarterly recovery drill |
| Research reproducibility | notebook execution, template, and manifest schema tests | reproduce a fixture through notebook and batch paths | sampled published-result reproduction and provenance audit |
| Research access | policy and negative-access tests | per-role dataset/export checks | quarterly entitlement, export, and shared-workspace review |
| Research additions | locked Marimo/profiles, lineage, report, cache and retention contracts | integrated notebook/batch/tracking/catalog reproduction, accelerator and two-user collaboration | expanded provider qualification, restoration, retention and operating review |
| Live research dashboards | immutable release/review, audience/group/data-policy and isolated-session contracts | two real viewers, denied third user, widgets, source-policy/group revoke, saturation and author-workspace independence | stable URL, active revocation, update/rollback/unpublish, host/registry restore and provider acceptance |
| Desktop IDEs | workspace manifest/dev-container and client configuration | VS Code, JetBrains and third-client edit/test/debug; environment and tunnel denial | pinned inspection, extension policy, revocation and workspace recovery |
| Browser IDEs | gateway route/identity and browser editor contracts | authenticated HTTP/WebSocket, copied-link denial, reconnect, preview and expiry | active-session revocation, backend production denial, upgrades/rollback and restore |
| Cross-platform clients | native macOS/Windows/Linux CLI, dependency isolation, path/permission/cancellation contracts | actual Desktop/WSL2/Engine and amd64/arm64 common journeys; qualified editor/browser matrix | supported-version evidence, reboot/persistence, upgrade/rollback, performance regression and cleanup |
| Project/research capabilities | project/reference/API schemas, configurable fields/states, current-authority search and version history | independent capability/API checks; optional study/review usage; individual and shared access boundaries | ownership transfer, index/registry recovery and current-grant replay |
| Agent and self-service authority | capability/revision/repository scopes, approved membership requests and disclosure limits | actual harness/notebook/run/PR connection; expired/revoked/cross-user/environment/model-disclosure denials | directory/broker outage, session revoke, recovery reconciliation and supported adapter matrix |
| Knowledge, discussion and delivery | version-bound annotations/citations, content permissions, event/idempotency/retention | authorized search/agent retrieval, document faults and delivery-after-revoke denial | bounded ingestion/queues, restore/index rebuild, replay without duplicate or unauthorized notification |
| Usability, scheduling and efficiency | CLI/output/config contracts, onboarding/tool consistency, DAG/schedule schemas and CI dependency classifier | installed startup/client/dev-Airflow/run/dashboard flows, current-grant/native-UI denial and measured startup/input/cache baselines | scoped restore/reconnect, reviewed schedule/image promotion, rollback and complete affected/release qualification without false passing skips |
| Reusable SaaS connectors | registry/capability/auth schemas, pagination/rate/retry/state contracts and database compatibility | real GitHub/Slack reads and sync, token refresh/revoke, scoped discovery/sample, duplicate/deletion/cursor and crash/replay tests | current-grant enforcement, credential/state restore, quota/cost alerts and SDK upgrade/rollback |
| Vendor market-data ingestion | entitlement, canonical schema, source-time/revision, publication and point-in-time contracts | real named-vendor historical/bulk/stream acquisition, corrections, backfill, gap detection/reconciliation and incomplete-result denial | licensed source/provider acceptance, lag/gap/quality alerts, outage/recovery and reproducible dataset replay |
| Warehouse ingestion | portable reads plus materialization/type/snapshot/cursor/limit contracts | independently exercise Snowflake, BigQuery, Redshift and Databricks SQL auth, full/incremental-or-reconciled extraction, cancellation and staging cleanup | per-source/provider evidence, source-change consistency, bounded compute/egress, credential/state recovery and replay |
| Local/shared files | upload/root/format/schema, immutable capture, workbook/cache and parser-resource contracts | actual local/client upload and SMB/NFS paths, all required formats, explicit mappings, concurrent changes, ACL/revoke/traversal/partial/malformed-file denial and recurring reconciliation | native client/provider compatibility, original/dataset/state restore, idempotent replay, share outage, byte/deadline quotas and parser upgrade/rollback |
| Further efficiency and speed | ordering/nullability/collation, exact validation/checksums, deadline/thread ownership, SDK/cache/CI trust contracts | independent query plans, streaming/variable-width memory, delayed auth/connect, Hub saturation, rotation and changed/revoked input checks | native stage/latency/memory/bytes/RPC/runner-cost evidence, supported limits, full affected release checks and rollback |
| Security strengthening | complete scan/coverage/freshness schemas, metadata TLS/identity/role/request/firewall/egress contracts | stale/missing/secret/unfixed scan cases, wrong-CA/identity, oversized/slow/overload requests and interrupted-rule/connector denials | deployed-digest rescan, exception expiry, native provider/source lifecycle/recovery and current deployment-boundary evidence |
| Research performance | representative fixtures and phase identities, numerical equivalence, bounded streaming/sweep/coalescing contracts | baseline vs deferred-wait/query/incremental/sizing/warm measurements; current-grant and duplicate/cancellation fault cases | native supported load/latency/memory/bytes/cost observations, stage budgets, rollback and full affected release qualification |

## 8. Initial service objectives and recovery targets

These are engineering targets, not measured service-level claims. The
[versioned service-objective policy](config/operations/service-objectives.v1.json)
and [measurement/error-budget contract](docs/service-objectives.md) define exact
scope, deadlines, clocks, unknown-data handling, owners and release decisions.
P6.1 is complete locally; live measurement and acceptance remain later Phase 6 work.

| Concern | Initial target |
|---|---|
| Scheduled datasets | 99% per DAG over 30 days: UTC timetable release + 1 hour for OHLCV/P&L, + 2 hours for weekday risk |
| Scheduled job completion | 99% per DAG with verified publication within 6 hours of release; queueing/retries count |
| Batch correctness | zero successful Airflow tasks with a missing/invalid completion marker |
| Feed freshness | 99% per consumer minute: verified source frontier, completed polls and publication-to-checkpoint lag ≤ 120 seconds |
| Feed detection | disconnect or sustained lag detected within 2 minutes |
| Feed recovery | detected gap reconciled within 30 minutes when the upstream market-data database is available |
| Control availability | 99.5% of continuous UTC minute probes pass API, metadata SQL and scheduler-heartbeat checks |
| Airflow metadata RPO | 5 minutes or better through PITR |
| Airflow metadata RTO | 2 hours from observed loss through validated cutover and functioning scheduling; PITR clone timing alone is component evidence |
| Object data RPO | no acknowledged published partition lost; recovery through versioning or source replay |
| Published data recovery | restore and validate required inventory/manifests/reads within 2 hours of detected loss/corruption |
| Deployment rollback | prior compatible digest restored within 15 minutes |
| Critical alert acknowledgement | 10 minutes; escalate to platform owner/backup at that bound; live delivery testing remains P6.3 |
| Research reproducibility | 100% of designated published results carry a valid run manifest and immutable input references |
| Interactive cost attribution | 100% of remote notebook and research-batch compute is labelled to a user, project, environment, and resource class |

At 50% budget consumption, restrict the affected path to reliability work. At
exhaustion, any zero-budget miss, unknown coverage or stale review, pause
discretionary changes until the documented remediation/exception requirements are
met. Fractional event budgets are not rounded up; a single miss in a 30-release
daily stream exhausts its 99% budget. Incidents, corrections and maintenance never
reset the original deadline or hide a missed obligation.

## 9. Critical path and first implementation backlog

The [2026-12-24 completion survey](docs/next-completion-survey-2026-12-24.md)
records the queue, implementation gaps and production gates as of that date.
Use the phase status and required delivery plans below for the current sequence;
the historical survey changes no acceptance decision.

The critical path is:

```text
reproducible build
  -> GitHub organization access + immutable repository links
  -> GCP environment + remote state + networking
  -> runtime secrets + recoverable storage/database
  -> replaceable hosts + transactional deploy
  -> staged digest promotion
  -> generic cloud/local data-access plugins and dataset contracts
  -> reproducible research workflow + dataset discovery
  -> observability + 30-day production proving period
  -> required research additions + isolated collaboration + shared dashboards (P8)
  -> desktop/browser workspace acceptance (P9)
  -> macOS/Windows/Linux lifecycle and architecture acceptance (P10)
  -> flexible project / knowledge / agent / optional review capabilities (P11)
  -> usable terminal/client/scheduler workflows + measured efficiency (P12)
  -> reusable SaaS + direct vendor + warehouse ingestion acceptance (P13)
  -> security strengthening + affected-path performance qualification (P14 / P12 ES)
  -> independent expanded AWS/Azure qualification + full project completion
```

This shows completion dependencies, not a requirement to serialize every task.
GCP research and IDE implementation may overlap provider parity; REX-006/IDE-004
share individual identity/storage provisioning. Release/qualification gates still
apply before enablement.
P10 setup/CLI/runtime work can start alongside these phases; final OS/client
acceptance reuses their delivered features rather than duplicating implementation.
P11 project/reference and research-record foundations can start alongside P8–P10.
Its integrations depend on their qualified runtime/editor/client controls;
phase numbers do not require all frontend and provider work to run serially.
P12 setup/CLI fixes and scheduling/performance/CI foundations can start alongside
these phases, integrating against qualified contracts without waiting for the hub UI.
P13 connector/auth/state foundations can start alongside P8–P12. Qualify one SaaS
source, direct vendor ingestion and Snowflake before extending the shared framework
to the other required sources; adapter and affected compute-provider gates remain
independent. Reuse dataset, identity, provenance and run controls once.
ES/SS work may start alongside these phases. ES-03/04 and SS-01/02/04/05 are early
independent slices; SS-07 gates each new P13 source enablement. Phase numbering
does not require waiting for complete frontends or all warehouse adapters before
shared deadline/identity/validation/transport work.

Create the first work items in this order:

1. `JPR-001` — replace the editable `ggstyle` dependency with a released package or
   commit-pinned transitional dependency and restore a valid frozen lock.
2. `JPR-002` — move production repositories under the chosen GitHub organization;
   create teams, base permissions, `CODEOWNERS`, and organization rulesets.
3. `JPR-003` — record the repository topology, GCP-first, and no-Kubernetes decisions.
4. `JPR-004` — add clean image builds and five-role smoke tests to CI.
5. `JPR-005` — create `jarvis-ci-reader` and `jarvis-release-bot`; test their
   selected-repository and permission boundaries.
6. `JPR-006` — add GCP remote-state bootstrap and `dev/stage/prod` live roots.
7. `JPR-007` — manage/import the private VPC, subnet, NAT, DNS, and IAP access.
8. `JPR-008` — configure protected GitHub environments and GCP OIDC; prove repository,
   environment, and cloud IAM boundaries.
9. `JPR-009` — split secret and non-secret runtime configuration; remove production
   database and Fernet values from `.env` deployment flow.
10. `JPR-010` — harden Cloud SQL and automate a staging PITR restore test.
11. `JPR-011` — add temporary/log/data lifecycle policies and object recovery tests.
12. `JPR-012` — build a versioned VM image and systemd-managed service deployment.
13. `JPR-013` — create the App-authenticated promotion PR flow into `jarvis-live`.
14. `JPR-014` — implement staged digest promotion, health gates, and rollback.
15. `JPR-015` — centralize stable CI components in `jarvis-automation` with restricted
    caller access and immutable workflow pins.
16. `JPR-016` — define the generic data-access plugin protocol, portable query/
    result contracts, capability discovery, dataset mappings, and connection/
    authentication profiles; deliver local and cloud database adapters passing
    the same conformance suite with unchanged consumer code. All raw and derived
    market data in this original implementation remains database-backed. P13 adds
    separately qualified direct vendor acquisition and SaaS/warehouse ingestion.
17. `JPR-017` — bake and validate `amazon-efs-utils` in the AWS notebook machine
    image; test multi-host sharing, cross-environment denial/allow, missing-mount
    failure, and EFS backup recovery. **Implementation complete locally:** pinned
    AMI recipe, helper inventory, monitoring and qualification tooling. Live AMI,
    sharing/denial and restore acceptance remain the AWS rollout gate.
18. `JPR-018` — add Jupytext, notebook hygiene checks, and a standard research-project
    template with `src`, `notebooks`, `tests`, `reports`, ownership, and data-contract
    scaffolding. **Complete locally under P5.8.**
19. `JPR-019` — define run-manifest schema v1 and emit it from the shared job harness;
    capture code, image, lock, parameters, seeds, input snapshots, hardware, and
    output references. **Complete locally under P5.8.**
20. `JPR-020` — add notebook-to-batch submission, status, log, cancellation, and
    result retrieval without requiring the browser session to remain alive.
    **Complete locally under P5.8; native cloud acceptance pending.**
21. `JPR-021` — deploy an authenticated MLflow tracking service with a dedicated
    metadata database, object-storage artifacts, backup policy, and retention rules.
    **Native GCP staging service qualified; [evidence](docs/tracking-lineage-acceptance-2026-12-26.md).**
22. `JPR-022` — introduce a dataset catalog and OpenLineage events for Airflow and the
    shared job harness; verify an end-to-end input-to-result lineage graph.
    **Implemented and native GCP component-qualified; shared-runtime rollout
    remains outside the frozen pilot. [Evidence](docs/tracking-lineage-acceptance-2026-12-26.md).**
23. `JPR-023` — add point-in-time data helpers and tests for corrections, market
    calendars, time zones, survivorship bias, and look-ahead leakage.
    **Implemented and synthetic-fixture qualified:** immutable correction
    selection, source-owned sessions, pinned timezone data, explicit corporate
    actions and historical populations; future/ambiguous/tampered inputs fail
    before study execution. [Evidence](docs/point-in-time-qualification-2026-12-26.md).
    Integrated provider and real source-owner approval remain P8.8 gates.
24. `JPR-024`–`JPR-030` — deliver required Marimo runtime, authenticated service,
    operational integration and staged recovery/rollback acceptance (REX-001).
25. `REX-002`–`REX-008` — complete the remaining required research matrix,
    including JPR-021/022/023, profiles, governance, reports/cache/retention,
    isolated multi-user notebooks, collaboration and integrated qualification.
26. `IDE-001`–`IDE-007` — deliver environment/run/workspace contracts, desktop
    clients, browser console/gateway, production inspection and joint native
    acceptance. Preserve existing Marimo JPR identifiers.
27. `XPL-001`–`XPL-008` — deliver the mandatory macOS/Windows/Linux support
    contract, native controller/setup, filesystem and container-architecture
    portability, compatibility CI and end-to-end release qualification under P10.
28. `TEAM-001`–`TEAM-008` — deliver the required project hub, research lifecycle,
    agent/GitHub adapters, artifact discussions, controlled self-service access,
    document library, notifications and optional method-review tools under P11.
    Verify technical integrations without prescribing a team research process.
29. `UX-001`–`UX-012` — deliver required onboarding/client/scheduling, run/dashboard/
    diagnostic/CLI/documentation and continuity improvements under P12, including
    AF-001–006's optional Airflow development and console/hub integration. Measure
    startup, input/cache and CI behavior; preserve existing authority/release checks.
    TS-001–006 qualifies the optional Tailscale private access backend, diagnostics
    and reconnect/revocation over the same existing environment/application contracts.
30. `CONN-001`–`CONN-012` — deliver the shared SaaS connector/authentication/runtime
    layer, GitHub/Slack reference adapters, direct market-data vendor historical/
    bulk/stream ingestion, and Snowflake/BigQuery/Redshift/Databricks SQL query and
    materialized ingestion under P13. Qualify each source, publication/recovery,
    entitlement/cost limits and common CLI/notebook/scheduling workflows.
    CONN-009–012 adds local/shared uploads and filesystem roots, CSV/TSV/Parquet/
    JSON/JSONL/Excel parsing, bounded preview/mapping, original/dataset grants,
    scheduled reconciliation and independent native/format/recovery qualification.
31. `ES-01`–`ES-07` — deliver required P12 query-ordering, bounded-validation/
    streaming, total read deadlines, Hub concurrency, scoped SDK reuse, governed
    preparation reuse and trusted CI efficiency, with per-item budgets and
    correctness/current-authority/recovery evidence.
32. `SS-01`–`SS-07` — deliver required P14 scan inventory/freshness, Hub metadata
    transport, deterministic production identities, role hardening, request/work
    budgets, atomic firewall reconciliation and P13 external transport/credential
    gates; retain independent native denial/recovery/release evidence.

`JPR-016` can be investigated in parallel, but implementation should not outrun the
storage, secret, and recovery foundations.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Three-cloud work prevents one production deployment | GCP-first gate; other providers cannot block GCP release |
| A personal account or PAT becomes production infrastructure | Organization ownership, team grants, separate GitHub Apps, short-lived tokens, and quarterly credential inventory |
| Cross-repo reader is compromised | Read-only App, selected repositories, no secrets repository, token generated per job, and provenance records every consumed SHA |
| Promotion bot can self-deploy | Bot opens PR only; rulesets, CODEOWNERS, protected environment, and human approval prevent merge or deployment bypass |
| Shared workflow leaks private implementation through logs | Restrict allowed callers, prohibit outside-collaborator callers unless reviewed, minimize outputs, and test log redaction |
| Database data/availability contract remains undefined | Approve schemas, access, query limits, consistency, freshness, correction and recovery semantics; test no vendor fallback |
| Generic connectors hide source semantics or expand authority | Explicit capabilities, source-specific contracts, current-grant checks and separate read/ingest/write scopes; qualify every adapter independently |
| Vendor ingestion violates entitlement or point-in-time correctness | Licensed source profiles, bounded approved transport, source publication/revision fields, correction history and governed dataset publication |
| Warehouse extraction is incomplete, inconsistent or unexpectedly expensive | Snapshot/watermark contract or explicit reconciliation, bounded partitions/queries/compute/egress, idempotent publication, cancellation and staging cleanup |
| File import captures partial data, untrusted active content or stale spreadsheet results | Stable original capture, rooted source access, bounded isolated parsers, explicit schema/formula-cache policy, immutable provenance and publication-before-checkpoint (CONN-009–012) |
| SaaS refresh or checkpoint recovery leaks access or skips data | Protected scoped token state, refresh coordination/revocation, durable fenced checkpoints and publication-before-advance crash/replay tests |
| Performance work silently weakens validation or current authority | Exact ordering/checksum/uniqueness and numerical regression checks, immutable-version proofs, fresh grants and explicit rollback (ES-01/02/06) |
| Authentication/connect or Hub queue work exceeds apparent deadlines | Total lifecycle budgets, bounded SDK retries/worker queues, thread ownership and slow-authority/overload tests (ES-03/04/05, SS-05) |
| Filtered or stale scans are mistaken for a complete clean runtime | Separate complete inventory from merge policy; deployed-digest advisory rescans, coverage/freshness and exception-expiry checks (SS-01) |
| Identity/metadata/runtime/network controls differ across roles | Validated TLS and deterministic identities, qualified per-role hardening and atomic deny-preserving firewall lifecycle (SS-02/03/04/06) |
| Database consumer loses or duplicates data on process/host failure | Durable checkpoints, idempotent processing, commit boundaries, ordering, and reconciliation |
| Airflow metadata credential leaks through `.env` | Runtime secret fetch with attached identity; scan hosts and deployment artifacts |
| SSH deployment partially updates roles | Digest manifest, health-gated role convergence, status command, and rollback |
| Startup scripts drift or package repositories change | Versioned machine images and replacement-based upgrades |
| Infrastructure plans are technically valid but unaffordable | Budgets, cost labels, quotas, representative load tests, and monthly cost review |
| Data reruns silently differ | Source checksums, schema versions, lineage, deterministic transforms, and correction manifests |
| Notebook output cannot be reproduced | Reviewable text pairing, clean execution tests, immutable run manifests, and published-result sampling |
| Shared notebook storage causes overwrite or data leakage | Individual workspace identities/storage, explicit shared-document grants, qualified collaboration instead of concurrent ordinary filesystem edits, and approved database inputs |
| Interactive research consumes unbounded resources | Named profiles, idle shutdown, duration/concurrency limits, project labels, and budget alerts |
| Production label is applied to untested providers | Capability matrix backed by provider-specific integration and recovery evidence |
| An IDE leaks credentials or authority across users/environments | Individual identities, fixed origins, manifest/extension policy, restricted tunnels, active-session revocation and enforced production inspection |
| Mandatory profiles and editor services diverge from accepted batch runtime | One controlled provider/profile image family, pinned digests, compatibility ADRs and joint notebook/CLI/IDE/batch reproduction |
| Linux-only success is mistaken for seamless desktop support | Native three-OS CLI checks, real Desktop/WSL2 mounts and lifecycle tests, explicit CPU/runtime matrix and required per-cell acceptance |

## 11. Completion artifacts

The production release should leave behind:

- architecture decision records for the decisions in sections 2 and 3;
- an organization access matrix, team membership review, GitHub App permission and
  installation inventory, ruleset export, and PAT/deploy-key exception register;
- Terraform bootstrap, live environments, reviewed plans, and drift reports;
- a signed image digest, SBOM, provenance, vulnerability report, and promotion record;
- data contracts, adapter contract tests, lineage and data-quality evidence;
- connector/capability schemas, authorized connection inventory, and per-source
  SaaS/vendor/warehouse ingestion, entitlement, cost and recovery evidence (P13);
- local/shared-file and format compatibility, workbook/original capture and mapping
  evidence, parser isolation, dataset permissions and sync/recovery records (CONN-009–012);
- ES-01–07 plan/latency/memory/bytes/RPC/CI measurements, exact-semantics/current-
  authority evidence, supported limits and measured optimization/rollback decisions;
- SS-01–07 full scan inventory/freshness, metadata TLS/production identity, role/
  request/queue/firewall/egress deny/recovery evidence and accurate deployment models;
- a research-project template, notebook policy, run-manifest schema, dataset catalog,
  and at least one independently reproduced published result;
- qualified Jupyter/Marimo workflows, MLflow and OpenLineage restoration/reconciliation,
  locked CPU/high-memory/GPU profiles, immutable reports, cache and retention evidence;
- accepted per-user tenancy and collaboration with access/revoke/save/restore proof;
- reviewed live Marimo dashboard releases, stable authenticated URLs, individual/group
  audience and data approvals, isolated viewer and update/revoke/rollback/restore evidence;
- workspace manifests, extension lock and supported desktop/browser client matrix,
  gateway authorization, production inspection and lifecycle/recovery evidence;
- a versioned macOS/Windows/Linux support matrix, reproducible setup/diagnostics,
  compatibility CI and native host/architecture lifecycle and upgrade evidence;
- a project hub/API/search contract and versioned study/protocol/finding records
  linking exact source, run, input, document and publication identities;
- qualified agent/notebook/IDE/GitHub adapter and capability matrices, self-service
  membership/access/ownership-transfer and revocation/recovery evidence;
- authorized document citations, version-bound discussion/method reviews and opt-in
  notification replay/retention evidence for the delivered capabilities;
- packaged `jarvis` installers and tested onboarding/tool-version sources, safe
  diagnostics and run/publication histories, scoped development Airflow and
  console/hub integration, schedule promotion/recovery and measured efficiency decisions;
- a qualified optional-access matrix, private Tailscale/Serve configuration and
  scoped diagnostics, reconnect/revoke and recovery evidence for TS-001–006;
- PERF-001–009 benchmark fixtures, source/runtime/input identities and stage-level
  latency/memory/bytes/allocation records, correctness/revocation proof, supported
  workload limits and measured optimization/rollback decisions;
- dashboards, alert routes, service objectives, and cost budgets;
- deploy, rollback, restore, backfill, feed-gap, and incident runbooks;
- results from IAM, load, failure, rollback, and restore exercises; and
- a provider capability matrix that records each cloud's independently accepted
  maturity, including the required expanded research and workspace contracts.

## 12. Mandatory research environment roadmap

The [Marimo survey and delivery plan](docs/marimo-project-plan.md) adds required
Marimo alongside Jupyter under P5.8, with backlog JPR-024 through JPR-030. It
includes the current-code survey, production-template guidance, deployment and
recovery integration, and explicit acceptance gates. See P8.1 for current component
and pilot status. The [dashboard plan](docs/marimo-dashboard-project-plan.md) adds
required live run-mode publication under P8.9 / REX-009. A partial synthetic native
slice is integrated through PR #156; full service/provider acceptance remains open.

The research environment should optimize for rapid exploration without allowing a
notebook session to become the only record of how a result was produced. Notebooks
are an interactive interface, approved cloud or local databases supply all raw and
derived market-data inputs, object storage retains artifacts and reproducible
snapshots, batch services perform durable computation, and run manifests connect
code, environment, database/query/snapshot identity, parameters, and outputs.

Every numbered capability below is mandatory for full project completion. The tiers
retain their dependency order: individual research, team governance, then isolated
multi-user collaboration and shared dashboards, followed by integrated team
research. P8 maps items 1–19 to delivery/acceptance; P11 adds items 20–27 under the
[team research plan](docs/team-research-project-plan.md). P9 adds mandatory desktop
and browser IDE integration.
Existing local functionality is credited, while its remaining live gates still
require evidence.

### Tier 1 — Reproducible individual research

1. **Adopt a reproducible notebook standard.** Pair maintained notebooks with
   reviewable `py:percent` or Markdown source using
   [Jupytext](https://jupytext.org/using/paired-notebooks/). Strip incidental output,
   validate metadata, and require designated notebooks to execute from a clean kernel.
   Scratch notebooks remain permitted but cannot be published as evidence.
2. **Emit research run manifests.** Record the Git commit, image digest, dependency
   lock hash, parameters, random seeds, immutable input identifiers and checksums,
   timestamps, resource profile, actor/project identity, metrics, and output URIs.
   Version the manifest schema and store each manifest beside its durable result.
3. **Provide a standard project template.** Add `ctl research init` with `src/`,
   `notebooks/`, `tests/`, `reports/`, configuration, ownership, environment, and data
   contract scaffolding. Include a small end-to-end example and CI checks.
4. **Promote notebook work to batch.** Add a Python API and `ctl research run` flow
   that submits a versioned function to the existing batch backend and returns a run
   identifier, status, logs, cancellation control, manifest, and result URI. Closing
   a browser must not terminate durable work.
5. **Catalog datasets and immutable snapshots.** Make dataset description, owner,
   schema, partitions, freshness, source, licensing restrictions, quality state, and
   snapshot identifiers searchable. Every published result references an immutable
   database snapshot or a documented point-in-time database query. Consumers access
   market data through the approved connection even when tables are object-backed.
6. **Build point-in-time research safeguards.** Standardize market calendars, time
   zones, correction versions, `as_of` semantics, universe membership, and corporate
   actions. Add automated checks for future information, survivorship bias, and
   accidental cross-environment reads.
7. **Complete shared-storage operations.** Finish `JPR-017`, monitor EFS capacity,
   throughput and connections, test backup recovery, and use separate roots or access
   points for teams and environments. EFS remains working storage rather than the
   authoritative data or provenance store.

Tier 1 exit criteria:

- a new project is created from the template and passes CI without manual setup;
- one notebook result is reproduced through the batch path in a clean environment;
- the resulting manifest resolves every code, environment, input, and output
  reference; and
- losing and replacing the notebook host does not lose the published result or the
  evidence needed to reproduce it.

### Tier 2 — Team research and governance

8. **Add experiment tracking.** Operate an authenticated
   [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking) service for shared
   parameters, metrics, dataset references, models, and artifacts. Use a database
   separate from Airflow metadata, object storage for artifacts, attached identity,
   backups, retention, and environment-aware access controls.
9. **Collect automatic lineage.** Use the maintained Airflow
   [OpenLineage provider](https://openlineage.io/docs/integrations/airflow/) and emit
   matching events from the job harness. Connect datasets, jobs, runs, code versions,
   manifests, and experiment records without making the lineage backend a runtime
   dependency of successful data publication.
10. **Offer controlled environment profiles.** Publish locked `core`, `quant`, `ml`,
    and `gpu` image profiles with digests, owners, resource limits, and
    support windows. Do not allow runtime `pip install` changes to masquerade as a
    reproducible production environment.
11. **Provide resource-aware interactive compute.** Let users choose approved CPU,
    high-memory, or accelerator profiles and dispatch large work remotely. Enforce
    idle shutdown, maximum duration, concurrency, quotas, and user/project/environment
    cost labels.
12. **Expose research observability.** Present dataset freshness, run state, queue
    time, resource use, estimated cost, failed quality checks, EFS health, and upstream
    incidents in a small portal, CLI view, or Jupyter extension.
13. **Enforce research data guardrails.** Separate research, production, and
    restricted-data identities; default production access to read-only; classify
    sensitive fields; audit queries and exports; and require approval for bulk or
    cross-environment movement.
14. **Publish executable reports.** Generate immutable HTML/PDF reports from reviewed
    notebooks or text sources. Attach the run manifest, snapshot identifiers, code
    revision, image digest, author, reviewer, and generation time.
15. **Add content-addressed result caching.** Hash code, parameters, environment, and
    input snapshots so identical deterministic jobs can reuse verified output. Allow
    explicit cache bypass for upstream database corrections and nondeterministic
    research. Reused raw or derived market data must still be served through an
    approved database connection.
16. **Define research retention states.** Classify work as scratch, active, published,
    or regulated. Expire abandoned scratch artifacts automatically while retaining
    published manifests and all referenced evidence for the approved period.

### Tier 3 — Required multi-user capabilities

17. **Introduce per-user notebook tenancy.** Provide individually authenticated and
    isolated servers with independent revocation, using an implementation such as
    [JupyterHub](https://jupyterhub.readthedocs.io/en/latest/explanation/singleuser.html).
    Give each user a separate workspace identity and storage root; expose shared data
    through explicit read or write grants. This is required for full completion
    after the initial single-user release.
18. **Deliver real-time collaboration after individual identity.** Qualify a supported
    [real-time collaboration extension](https://jupyterlab.readthedocs.io/en/stable/user/rtc.html),
    with an approved authentication, authorization, audit, and recovery
    model. Collaboration does not replace Git review, run manifests, or experiment
    tracking, and the same notebook must not be edited concurrently through ordinary
    EFS-backed sessions.
19. **Publish live interactive Marimo dashboards.** Give a reviewed immutable
    notebook a stable authenticated URL and explicit individual/group audience.
    Viewers interact with widgets in isolated sessions using an approved read-only
    app data identity and disclosure policy, without access to the author's private
    editor, home or credentials. The managed service survives author disconnect
    and workspace stop. Deliver publish/review/status/grant/revoke/update/unpublish,
    tested release rollback, bounded capacity/cost and host-loss recovery under
    [P8.9 / REX-009](docs/marimo-dashboard-project-plan.md); complete the active
    group-revocation and two-viewer journey in REX-008 provider acceptance.

### Tier 4 — Required flexible research capabilities

Deliver these as independently usable tools for individual, segregated or joint
work. Teams choose their workflow and any study templates or review policies.

20. **Provide a unified project hub and search.** TEAM-001 joins authorized project
    owners, repositories, workspaces, datasets, runs, experiments, reports,
    documents and dashboard versions behind one versioned control API and current
    per-object discovery/open permissions. Rebuild indexes from authoritative refs.
21. **Record the research lifecycle.** TEAM-002 versions questions, hypotheses,
    assumptions, protocols, findings and decisions, including negative/inconclusive
    results, through optional records and configurable fields/states. Preserve
    evidence and version history; expose stale references after corrections.
22. **Connect approved agent harnesses.** TEAM-003 binds a supported harness to the
    selected project/environment/runtime and Jupyter/Marimo/IDE source context,
    durable-run tools and scoped Git/GitHub actions. Enforce capability expiry,
    revision conflicts, revocation and owner-approved model-data disclosure.
23. **Discuss and review research artifacts.** TEAM-004 provides attributed,
    permission-checked comments, annotations, mentions and review requests anchored
    to exact artifact versions, with explicit stale anchors and resolution.
24. **Make team/access lifecycle self-service.** TEAM-005 routes project membership,
    dataset and compute requests to accountable owners, reconciles approved groups,
    and supports offboarding and ownership transfer without broadening grants.
25. **Build a shared research document library.** TEAM-006 stores authorized
    papers/notes/documents and versioned extraction/citation anchors, with current
    authority on search, originals, derived indexes and agent retrieval.
26. **Support research subscriptions.** TEAM-007 delivers opt-in run/review/input/
    finding/dashboard events through an in-app inbox and approved adapters, with
    current recipient authority, deduplication, bounded replay and unsubscribe.
27. **Offer methodology and review tools.** TEAM-008 supports optional versioned
    protocols, baseline/sensitivity/comparison evidence and review decisions.
    Teams choose when and how to use them; no platform-wide method-acceptance
    gate applies. Missing metadata or evidence cannot be inferred.

Before adopting an additional platform such as a table format, distributed execution
engine, catalog UI, or feature store, document the measured limitation in the current
Polars/DuckDB/Parquet and cloud-batch design. Prefer extending the existing interfaces
until concurrency, scale, transaction, or discovery requirements justify the new
operational surface. This measured-need rule applies to additional unlisted systems,
not to the mandatory capabilities above.

## 13. Remaining engineering effort

Planning baseline from 2026-12-24, extended on 2026-12-27 for dashboard publishing;
person-hours, not committed dates or measured time. Existing rows are carried
forward, not a fresh estimate of components completed since that baseline; phase
status remains authoritative. The original 300–500-hour estimate covered remaining
P0–P7 production/provider work only. Mandatory research, IDE and cross-platform
delivery expands the baseline as follows.
Shared identity, tenancy, storage, approved-run and provider tooling are counted
once; each new capability includes its focused verification and documentation.

| Remaining work | Engineering hours |
|---|---:|
| Existing GCP acceptance, AWS qualification and Azure parity (P0–P7) | 300–500 |
| Marimo runtime/editor/release/recovery (P8.1) | 40–70 |
| Tracking, catalog extension and lineage (P8.2) | 80–140 |
| Locked profiles, accelerator and resource observability (P8.3; observability part of P8.4) | 80–140 |
| Data guardrails, reports, cache and retention (remaining P8.4–P8.5) | 70–120 |
| Shared per-user tenancy and real-time collaboration (P8.6–P8.7) | 100–180 |
| Live Marimo dashboard publishing (P8.9; incremental to shared P8 foundations) | 120–200 |
| Environment/run contract, desktop IDEs, console/gateway and production viewer (P9.1–P9.6) | 220–360 |
| Expanded research/IDE qualification across providers (P8.8/P9.7; incremental to base parity) | 80–140 |
| Cross-platform CLI/setup, filesystem/runtime portability and OS qualification (P10; incremental to P8/P9) | 120–220 |
| **Carried-forward planning subtotal with dashboards** | **1,210–2,070** |
| **Planning allowance including 20% integration uncertainty, rounded** | **1,450–2,500** |

These ranges assume approved source schemas, reusable identity/workspace components,
one qualified browser IDE, one Jupyter collaboration implementation, one managed
Marimo dashboard service and maintained provider services. Dashboard scope includes
component verification and GCP qualification; shared identity/profiles/publication are
counted once, and expanded AWS/Azure qualification remains in P8.8/P9.7. Re-estimate
after DASH-001's gateway/data-identity ADR, the profile/accelerator and IDE
qualification ADRs and the P10 support/dependency/arm64 feasibility spike. P10 reuses P8/P9
features and counts only incremental OS portability and qualification work.
These historical figures exclude P11. The selected agent-authoring/GitHub broker
requirements are now required under TEAM-003 and estimated below; the rest of the
older Mos proposal, domain-model redesign and unlisted infrastructure platforms
remain outside scope. The 2027-01-01 P13 amendment separately adopts reusable SaaS,
direct market-data vendor and warehouse ingestion; those new requirements are
excluded from these historical figures. The separate 30-day operating review adds elapsed
time; the two five-day editor/dashboard pilots were withdrawn on December 28.
Technical qualification and explicit owner acceptance remain required. Engineering
attention for setup, review and fixes is included rather than billing waiting hours.

### Incremental P11 planning allowance — added 2026-12-29

| New required work | Incremental engineering hours |
|---|---:|
| Project hub and cross-object search (TEAM-001) | 100–160 |
| Versioned research lifecycle (TEAM-002) | 60–100 |
| Agent-harness and scoped Git/GitHub integration (TEAM-003) | 120–200 |
| Artifact discussions/reviews (TEAM-004) | 60–100 |
| Self-service membership/access lifecycle (TEAM-005) | 80–140 |
| Authorized research document library (TEAM-006) | 80–140 |
| Subscriptions and notifications (TEAM-007) | 40–70 |
| Optional methodology/review tools (TEAM-008) | 60–100 |
| **New P11 subtotal** | **600–1,010** |
| **P11 allowance with 20% integration uncertainty, rounded** | **720–1,220** |

These are planning estimates for new scope, not measured remaining effort. Reuse
P8–P10 identity, runtime, provenance, storage and provider/client foundations once;
the P11 allowance includes technical verification of changed surfaces and
integrations.
Assume one reference harness/directory integration, a bounded document path and
in-app plus a selected channel adapter. Re-estimate after the project/API,
identity and agent ADRs. Do not add this allowance to the stale historical table
and present the sum as a current completion forecast. No pilot duration or paid
execution is authorized by adding these requirements.

P12 / UX-001–012 (including AF-001–006 and PERF-001–009) has no approved
incremental estimate yet.
Re-estimate after interface/authentication, optional local Airflow and performance/
CI dependency spikes. Count existing IDE/XPL/TEAM/DASH/REX foundations once; do not
add unpriced work to stale historical totals and present a current completion forecast.

P13 / CONN-001–012 has no approved incremental estimate yet. Re-estimate after
connector/authentication, licensed vendor transport and warehouse snapshot/cost
spikes, with identified source accounts and qualification fixtures. Count shared
P5/P8/P9/P11/P12 foundations once and price each reference adapter's real-source
qualification separately; historical totals are not a current completion forecast.
Include parser/source-agent/mount, large-file/workbook and native shared-drive
qualification for CONN-009–012. Full spreadsheet editing/rendering and VBA runtime
integration are outside this ingestion allowance and require separate scope.

P12 / ES-01–07 and P14 / SS-01–07 have no approved incremental estimate yet.
Re-estimate after ordering/validator/deadline, Hub/threading, identity/transport and
scan/CI design slices. Count overlapping UX/PERF/P5/P8/P9/P13 foundations once;
price affected provider/source/native qualification separately. Survey probe
durations are not implementation estimates or production speedup commitments.
