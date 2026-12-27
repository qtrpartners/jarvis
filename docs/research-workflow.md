# Reproducible research workflow

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P5.8 is implemented locally. Maintained notebooks preview the same Python function
that a detached batch worker executes from a committed project image. Every raw or
derived market-data input comes through the governed cloud/local database plugin.
Artifact storage holds numeric results and provenance; it is not an input fallback.

## Create and review a project

Use the frozen Jarvis runtime, including its development extra for tests:

```sh
ctl research init /data/notebooks/alpha --name alpha --owner alice
ctl research check /data/notebooks/alpha
cd /data/notebooks/alpha
python -m pytest -q
```

The generator creates a private directory and an independent Git repository with
an initial scaffold commit. It includes `src/rp_alpha/study.py`, paired
`notebooks/jupyter/study.ipynb`/`study.py` and native `notebooks/marimo/study.py`, tests, reports, ownership, parameter schema,
`research.toml`, data-contract notes, and an exact copy of the platform `uv.lock`.
Generated tests seed isolated synthetic SQLite databases and execute the designated
notebook in a new kernel. They require no live source or vendor credentials.

Maintained Jupyter notebooks must have matching Jupytext percent source, stripped outputs
and execution counts, and reviewed metadata. After editing, synchronize the pair
and remove incidental output before committing. `ctl research check` checks input
routes as well as pairing/hygiene; it does not execute arbitrary notebooks. Generated
tests execute both formats without saving output. Native Marimo Python is never
paired with Jupytext; see [both-editor workflows and migration](notebook-workflows.md). Scratch notebooks are outside this gate
and cannot establish a published result. See
[Jupytext configuration](https://jupytext.readthedocs.io/en/latest/config.html).

The generated GitHub workflow needs the organization variable
`JARVIS_RESEARCH_IMAGE` set to an approved Jarvis image pinned by repository digest.
It installs the frozen development extra, checks the project and runs its tests.
Publishing that approved runtime and enabling the workflow are deployment steps;
the generator does not publish images or modify organization settings.

## Discover and pin approved inputs

Configure `RP_ENV`, `RP_CLOUD` and the reviewed `RP_ANALYSIS_CONFIG` described in
[governed analysis](analysis-access.md). Add a `catalog` object keyed by granted
dataset name to that policy. Each entry contains a description, contract owner,
license/restrictions, `quality`, `calendar` and `adjustments`. Quality must be
`validated` for publication, and owner/calendar must match the dataset mapping.
Adjustment values are `unadjusted`, `point_in_time_adjusted` or `not_applicable`.
The scaffold's synthetic database fixture demonstrates the complete configuration.

```sh
ctl research catalog --search prices
ctl research catalog --dataset prices --start 2026-12-19 --end 2026-12-21
```

Discovery lists granted schemas, units, calendars, capabilities and documentation.
The second command returns bounded publication metadata, including partition,
publication/source timestamps, quality status, snapshot ID and checksum. Use these
timestamps to judge freshness against the dataset's agreed objective. Date windows
are start-inclusive/end-exclusive; there is no unbounded source scan. Discovery is
audited and does not expose market rows or bypass grants.

`research.toml` lists input roles, logical datasets and offsets from the run date.
The request preflight reads and validates complete contracted database partitions,
then pins snapshot IDs, checksums, contract/mapping hashes, revision and publication
time. The worker re-reads those retained snapshots through the approved connection
and rejects identity changes. Missing historical source state fails explicitly.
Retain source snapshots, contracts and mappings for as long as results must remain
reproducible; a result archive cannot replace that database retention obligation.

## Preview, submit and recover

Move computation into the reviewed `src/` function. Its `ResearchContext` supplies
`table(role)` Arrow tables, validated parameters and a seed. Version 1 returns a
bounded dictionary of finite numeric metrics; it does not export arbitrary tables.
The notebook uses `jobs.common.research.api.preview(project, run_date, seed=17)`.
Preview permits source edits and produces no publication receipt.

Commit reviewed changes, then build a separate project image from an immutable
approved platform image. The build uses Git archive, embeds the source inventory
and build contract, and does not change production services:

```sh
ctl research build . --base-image REGISTRY/base@sha256:DIGEST --tag alpha:reviewed
ctl research run . --image sha256:LOCAL_IMAGE_ID --date 2026-12-20 --seed 17
ctl research status .research/runs/RUN_ID.json
ctl research logs .research/runs/RUN_ID.json
ctl research result .research/runs/RUN_ID.json
ctl research cancel .research/runs/RUN_ID.json
```

Use actual 64-character digests in place of the placeholders. Local execution
requires Docker, `RP_LOCAL_ROOT` pointing to a dedicated private output directory,
and an approved `RP_RESOURCE_CONFIG` (or worker-only
`RP_RESEARCH_RESOURCE_CONFIG`). Market SQLite files mount read-only; audit and
admission databases have separate writable mounts. Overlapping reader/writer
mounts fail. The container has a read-only root, bounded CPU/memory, caller UID/GID,
and no network by default. Configure an explicitly approved Docker network only
when the source is a reachable database. The notebook container itself does not
receive a Docker socket.

Closing the client does not terminate a submitted worker. A private submission
intent is persisted before provider I/O. If an API response is lost, the receipt
stays unresolved: reconcile the native job/container before retrying. A repeated
receipt or run ID cannot overwrite an existing published run. Partial failed runs
require a new run ID. Cancellation waits for the provider's terminal state; a
cancelled worker does not create a successful result.

Recover without the original workspace or receipt:

```sh
ctl research result --manifest-uri ARTIFACT_ROOT/artifacts/research/RUN_ID/run-manifest.json
ctl research reproduce ARTIFACT_ROOT/artifacts/research/RUN_ID/run-manifest.json /tmp/research-receipts
```

`reproduce` uses the original image, source, parameters, seeds and input pins with
a new run ID. It also requires the original installed-package/platform inventory
hash, rejecting runtime drift. Retrieve the new result after completion and compare
metrics. Retain the project image by digest and reviewed Git revision separately
from the notebook volume. Do not rebuild an old image from a mutable base tag.

Python callers can use `prepare` from `jobs.common.research.api` and
`submit`, `status`, `logs`, `cancel`, `reproduce`, `verify_result` from `ctl.research`.
The API accepts the same approved configuration dictionary as the CLI. Preparation
uses the caller environment for database preflight; keep it identical to the
submitted reader policy.

## Manifest and research safeguards

The harness publishes `result.json`, `run-manifest.json` and `_SUCCESS` only after
contract validation, exact artifact inventory checks and output digest validation.
[Manifest schema v1](../schemas/research-run-manifest.v1.json) records the project
Git revision and source-file inventory, immutable image, lock hash, installed
package inventory, OS/architecture, resource class, actor/project/environment,
parameters, seed, timestamps, all input identities, metrics and output references.
Result retrieval checks the publication receipt, complete inventory, submitted
request and every referenced output's exact bytes/digest. These hashes detect drift;
storage IAM, review and retention remain the trust boundary.

Projects without a temporal policy retain the original schema-v1
`UTC_calendar` restriction. Configure the source-owned
[point-in-time policy](point-in-time-safeguards.md) for exchange-session calendars,
holiday/session offsets, overnight dates and pinned timezone semantics. Requests
then pin actual source sessions and workers independently validate their bounds.
Aware knowledge cutoffs are mandatory. `as_known` cannot use knowledge after the
decision-session close (or the logical UTC date in legacy mode); later corrections
require explicit `mode="restatement"`. Future knowledge is rejected. The CLI offers
`--known-at`, `--mode` and explicit snapshot/revision pairs through
`--input-versions`.

Every data input needs a historical universe known by its session open. In legacy
UTC mode it is dated that day or the prior day; the temporal policy uses the source's
current/preceding open session and effective intervals over permanent identities.
Use `universe_role` on individual input
entries for multi-date studies; a single present-day universe cannot qualify old
partitions. Empty/duplicate membership and symbols outside the selected universe
fail. The temporal policy derives adjustments from unadjusted observations and an
explicit pinned `corporate_actions_role`; opaque pre-adjusted series are rejected.
All inputs enforce source-event and publication cutoffs. Source owners declare
split/cash/symbol/delisting terms; maintained helpers preserve those semantics and
reject unknown or ambiguous events. See the policy contract for supported units
and research-only quantity limitations.
Wrong-environment policies, changed metadata/mappings, unplanned database reads and
unfinished reads prevent publication. Seeds cover Python/NumPy and startup hash
randomization; additional stochastic libraries must expose and record their seeds
in parameters. GPU/distributed determinism is outside this workflow's qualification.

The AST source guard is a review aid for trusted individual code, not an arbitrary
Python security sandbox. Native read-only database roles, append-only audit roles,
restricted network routes and separate research execution identities are required.

## Cloud rollout

Cloud submissions use `--provider gcp|aws|azure`, immutable registry references and
a dedicated `RP_RESEARCH_STORAGE_URI`. Research runtime identities have no market
bucket write grants. Database readers, audit insertion, admission budget access,
secret resolution and private endpoint routing must be provisioned for each
research identity. Do not pass admission-writer credentials to a notebook.

| Backend | Provisioning and controls | Qualification |
| --- | --- | --- |
| Local | Detached Docker; read-only database bind; bounded named class; no default network | Synthetic clean notebook and manifest-driven reproduction |
| GCP | Optional separate versioned report bucket, `research` service account, three named Cloud Run Jobs, scoped execution/view/log access | Typed SDK requests and Terraform mocks; live job/identity/network acceptance pending |
| AWS | Optional separate versioned/TLS-only report bucket, `research` task role, Fargate definition, scoped notebook submit/cancel/log access | SDK lifecycle mocks and Terraform mocks; live Batch/EFS acceptance pending |
| Azure | Separate private report container, research identity and scoped writer/reader grants; ACI lifecycle API | SDK lifecycle mocks and Terraform plans; live ACI/RBAC acceptance pending |

For GCP/AWS set Terraform `research_artifact_name`, immutable
`research_application_image`, and reviewed `research_runtime_environment` containing
`RP_ANALYSIS_CONFIG` and `RP_RESOURCE_CONFIG`. Empty profiles cannot enable a target.
Research storage cannot reuse data/log/scratch/backup boundaries. GCP/AWS submission
checks the deployed image before execution; AWS overrides named-class resources.
GCP executes the matching pre-sized target. Per-run attribution includes actor,
project, environment and class; assign the GCP target's billing labels to the
reviewed project/owner when provisioning it. There are no automatic worker retries.

Azure requires `RP_AZURE_RESEARCH_IDENTITY_ID`, `RP_AZURE_ACI_SUBNET_ID`, resource group,
subscription, region and a worker resource profile. Terraform also exports
`RP_AZURE_RESEARCH_IDENTITY_CLIENT_ID` for worker secret resolution; the caller
notebook identity selector is never copied to the ACI worker. Grant an approved submitting
operator ACI create/read/log/stop, subnet join and assignment of only the research
identity at reviewed scopes. No notebook-wide production control grant is added.
Azure's existing hierarchical-namespace account has soft-delete recovery rather
than blob versioning; published hashes do not substitute for tested backup.

Generated config exports research storage/target/log settings where available.
GCP log reads use a research-only Cloud Logging view, not project-wide log access;
see [log view filtering](https://docs.cloud.google.com/logging/docs/logs-views).
Request parameters must be non-secret JSON; credential material belongs in the
existing secret-reference mechanism. Review logs for source-library disclosures.
Retain published artifacts and manifests together; never let scratch cleanup
delete evidence. A cloud deployment must prove output recovery and re-execution
from a replacement notebook host before claiming production qualification.

## AWS working-storage operations (JPR-017)

`packer/aws/notebook.pkr.hcl` extends an exact approved ARM64 AMI with a local,
SHA256/version-pinned `amazon-efs-utils` package. The base must already contain
Docker, SSM, NFS dependencies and the host security baseline. Packer uses a private
subnet and Session Manager; it records an AMI build manifest and baked helper
inventory. Terraform now requires an explicit `notebook_ami_id`; it does not install
or compile the helper at boot. Syntax/plugin validation does not prove a booted AMI.

New access-point roots are `/teams/ENV/TEAM` (`notebook_team` defaults to `research`),
with existing TLS/IAM and UID/GID controls. Changing an existing `/notebooks` root
is a data migration: back up, copy/restore reviewed content to the new root, verify
ownership and remount before cutover. Retain the old root until acceptance; do not
treat an empty new root as lost data. A single AP authorizes one team/environment;
additional teams need separately managed roots/APs and native policies.

EFS alarms cover capacity spend thresholds and throughput utilization, with a
dashboard for connections, I/O limits and burst credits. Configure
`notebook_efs_alarm_actions` with tested notification routes. Throughput follows
[AWS metric math](https://docs.aws.amazon.com/efs/latest/ug/monitoring-metric-math.html):
metered-byte Sum/period divided by permitted bytes/second. Automatic backup remains
enabled on stack-owned EFS; it does not prove recovery.

`python -m scripts.qualify_research_storage prepare --configuration CONFIG --receipt RECEIPT`
uses explicit approved filesystem/AP/package IDs and three SSM-managed instances.
Configuration keys: `region`, `environment`, `filesystem`, `access_point`,
`source_instance`, `peer_instance`, `denied_instance`, `package_sha256`, `backup_vault`.
Source and peer need matching `Environment` tags; the denied host must have a
different known environment. The probe writes one uniquely named synthetic canary,
checks sharing from the peer and requires an actual native permission-denied
mount result from the third host. A timeout is not denial evidence.

Take and restore a backup using the approved recovery procedure. Then run `verify`
with the same configuration/receipt plus `--restore-job`, `--restored-instance`,
`--restored-filesystem` and `--restored-access-point`. Use a separate restored
filesystem and replacement host; mount an AP whose root resolves the recovered
team root. `--restore-subdirectory` permits a single recovery-directory component.
The qualifier verifies completed restore metadata identifies the original EFS and
checks the original canary bytes. See [AWS EFS recovery metadata](https://docs.aws.amazon.com/aws-backup/latest/devguide/restoring-efs.html).
It does not initiate backup/restore or collect notebook contents. After acceptance,
remove only the named synthetic canary through the approved mounted root.

The local tests mock sharing/denial/restore failures. No AMI was built and no live
SSM, multi-host EFS, alarm delivery or backup restore was performed for P5.8. Those
are provider rollout gates, along with the existing Phase 5 30-day scheduled-data
gate. Optional Marimo, MLflow and OpenLineage remain later backlog work.

## Repeat local acceptance

```sh
python -m scripts.exercise_research --base-image REGISTRY/base@sha256:DIGEST \
  --report docs/evidence/research/local-reproduction.json
```

The exercise executes the clean notebook, builds a committed project image,
submits from a process that exits, removes the notebook workspace and client
receipt, recovers the published result, then reproduces it from the manifest in a
new detached container. It checks equal code, database pins, runtime and metrics,
then removes its temporary containers/databases/artifacts. The retained report
records observed hashes and scope; it is a synthetic acceptance receipt, not a
retained production research result. The approved runtime, database snapshots and
report storage must be retained separately in a real deployment.

Original P5.8 local verification: **457 passed, 3 skipped** with real disposable PostgreSQL;
repository lint, scoped types/formatting, packaging and infrastructure mock checks
passed. See the [acceptance receipt and scope](evidence/research/README.md) and
[observed reproduction identities](evidence/research/local-reproduction.json).

## Reviewed reports and result reuse

The [REX-005 publication contract](research-publication.md) adds configurable,
independently reviewed HTML/PDF, opt-in deterministic database result caching,
correction invalidation, explicit bypass, and operator retention/hold/recovery
commands. `ctl research init` includes a typed `report.json` and a disabled-by-default
cache declaration. Existing frozen workers keep their original uncached wire format.
See the [component qualification](research-publication-qualification-2026-12-27.md)
for the current evidence and provider/deployment boundary.
