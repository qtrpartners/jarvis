# Governed analysis access

P5.6 is implemented locally for trusted, single-user notebooks and research code.
Raw and derived market inputs use the same P5.1 SQLite/PostgreSQL plugins and
parameterized `Query` model as batch jobs. There is no vendor, HTTP, market-file
or object-store fallback. Notebook-specific policy, native database permissions,
cloud IAM and outbound networking form the access boundary.

## Use the approved interface

```python
from datetime import date
from jobs.common.analysis import client, catalog
from jobs.common.data_access import Query, Filter

catalog()  # only granted logical datasets, types, units and capabilities
approved = client()
raw, raw_provenance = approved.read_partition("ohlcv_hourly", date(2026, 12, 20))
derived, derived_provenance = approved.read_partition("daily_pnl", date(2026, 12, 20))
rows, provenance = approved.read(Query(
    dataset="ohlcv_hourly",
    filters=(Filter(column="symbol", value="AAA"),),
    max_rows=1000,
    timeout_seconds=10,
))
```

The factory selects the exact approved connection/mapping set. Database placement
is independent of notebook compute placement. `read_partition` uses the smaller
of the contract and analysis grant row ceilings, plus the approved timeout, unless
an explicit request is provided. Explicit requests above grant limits fail.
Full partition reads retain P5.3 manifest/checksum validation; retained snapshots
and publication-time cutoffs use the P5.4 semantics. Filtered exploration validates
returned rows but cannot prove a complete publication; its provenance says so.
No raw SQL or write operation is exposed.

`RP_ANALYSIS_CONFIG` is reviewed non-secret JSON: environment, principal, project,
policy ID, P5.1 source/dataset mappings, dataset grants and a separate audit-writer
profile. Start with the complete
[PostgreSQL example](../config/analysis/postgresql.example.json), then replace its
illustrative endpoints, database users, contracts and secret references. Deploy it
through a runtime group/overlay. Rendering and deployment reject a policy whose
environment differs from the target. Production and cloud notebooks require a
central PostgreSQL audit store. Approved local SQLite market databases remain
supported, including on a cloud notebook host, when mounted read-only. Local-only
development can also use a private SQLite audit database.

Jupyter always starts with `RP_ANALYSIS_MODE=governed`. An unconfigured notebook
can edit code, but database market-data access fails closed. `DataClient.from_env`
and direct `DataClient` construction also apply governance in that process:
custom plugins, changed profiles, ungranted datasets and excessive query limits
are refused. The notebook no longer receives the batch source mapping or resource
admission writer profile through Compose. Research scripts outside Jupyter call
`jobs.common.analysis.client()` to opt into the same governed interface.
`python -m jobs.common.analysis catalog` displays the approved logical catalog.
Future Marimo work must use this same interface; this change does not install it.

## Read permissions and environment isolation

Give every environment its own database LOGIN identity, credentials, approved
views and policy. Use SELECT on named views/tables and the publication manifest,
plus USAGE on the required schema. No source owner, superuser, CREATE, writer or
BYPASSRLS membership belongs in an analysis credential. Review inherited/PUBLIC
privileges, executable functions and row/column controls as well as direct grants.
A default read-only setting alone is insufficient: the plugins open read-only
transactions, and database grants must independently reject writes and access to
unapproved tables. See the [reviewable role example](../config/analysis/roles.example.sql)
and PostgreSQL's [GRANT documentation](https://www.postgresql.org/docs/current/sql-grant.html).

The audit LOGIN is separate from every market-reader identity. Bootstrap its
`analysis_query_event` table using a privileged maintenance profile:

```sh
python -m jobs.common.analysis init-audit
```

Then grant its runtime role only INSERT and schema USAGE, without SELECT, UPDATE,
DELETE, TRUNCATE or schema ownership/creation. The reader cannot read or write the
audit database, and the audit writer cannot read market data. The example SQL
needs adaptation to the real source and separate audit databases; it is not
applied automatically. Use verified TLS outside local loopback tests and cloud
secret references in production. Mount the trusted CAs and read-only SQLite
sources explicitly. Review dedicated quarantine-writer permissions if production
contracts use the existing quarantine path. Never reuse batch/admin credentials.

Native database auditing must cover these LOGIN identities and any permitted
access outside the maintained API, with restricted log access/retention. The
configured principal identifies the current single-user session; it is not a
multi-user authentication system. Bind it to the approved SSH/IAP user during
provisioning rather than accepting an arbitrary notebook-cell identity claim.

## Query provenance and audit failure

Each governed query commits a `started` receipt before opening the data source.
It appends `completed`, `failed` or `abandoned` afterward; denied dataset/limit
requests append `denied`. A new UUID links receipts and returned
`provenance["analysis"]["attempt_id"]`. Receipts record policy hash, environment,
principal/project, query/mapping hashes, logical source, database identity digest,
row count and verified publication identity when available. Query values, market
rows, credentials, physical connection endpoints and driver error text are not
copied into the audit table.

Audit unavailability prevents a normal `read`/`read_partition` from returning a
result, including failure of the terminal receipt after source execution. A
stream can expose provisional batches before exhaustion: do not publish from
those batches until the context closes successfully and provenance is complete.
Early exit is `abandoned`; failed queries never become successful evidence.
An interrupted process can leave only a start receipt. Treat it as unresolved,
not completed, and correlate native database/platform logs. An outage cannot
create its own failure receipt in an unavailable store.

Back up and retain the audit database under the source/environment retention
policy. Its rows are append-only for the runtime writer, not immutable against
a privileged database administrator. Tamper-resistant export/retention and restore
exercises remain operational qualification. Never fabricate missing receipts or
modify an input snapshot identity to make a query appear reproducible.

## Block alternate input paths

The infrastructure now removes the GCP and Azure notebook market-file reader
grants. AWS attaches an explicit deny for data-bucket object/version reads and
listing. GCP shared bucket and direct BigQuery notebook grants are rejected;
BigQuery needs an approved governed adapter before notebook access is enabled.
Scratch remains writable for reports. Avoid placing reusable market inputs there.
The storage helper rejects notebook Parquet reads and raw/derived file paths;
research input queries must use database connections even when the file was
originally produced by Jarvis.

All three providers now have separate notebook outbound controls:

- GCP: identity-scoped allow rules at priority 100 and IPv4/IPv6 deny rules at 200.
- AWS: notebook security-group egress is an explicit list; empty `[]` revokes old
  allow-all rules. IPv6 egress is not granted.
- Azure: a notebook-NIC NSG allows named endpoints before an outbound deny at 200.

`notebook_egress` defaults to empty and accepts at most 64 explicit IPv4 CIDR,
TCP/UDP and port entries, using /24 or narrower ranges. GCP live roots expose this
input. Approve only database, secret, artifact/registry, identity, DNS, logging and
other required platform endpoints; private service endpoints are preferable.
Never include vendor endpoints, an unrestricted forward proxy, or another
environment's database. For example, `{cidr="10.1.2.3/32", protocol="tcp",
port=5432}` allows one database. World routes are rejected. DNS/metadata and
provider-managed control traffic have platform-specific exceptions; inspect
those together with higher-priority/hierarchical firewall and inherited IAM rules.
See the [GCP firewall reference](https://registry.terraform.io/providers/hashicorp/google/latest/docs/resources/compute_firewall.html).

The Python policy and [analysis source checker](../scripts/check_analysis_access.py)
are cooperative controls for maintained research code, not a sandbox for arbitrary
hostile Python. A kernel owner can use other Python libraries or alter process
state. The external database grants, no vendor credentials, effective network
restrictions, source mount permissions and native database auditing must remain
in force. Remove legacy market-data files from notebook workspaces during
migration. Do not give notebook users Docker socket, host administrator access,
extra cloud credentials or unrestricted identity impersonation.

CI checks maintained Python/notebook examples for direct vendor/driver imports
and alternate file-input APIs. Run `python -m scripts.check_analysis_access
/path/to/research` on private maintained research sources as well. This AST review
guard catches common routes and aliases; dynamic code and indirect imports still
require review and external controls.

## Reproduce the notebook and script

From a clean frozen runtime and the repository root:

```sh
python -m scripts.seed_analysis_fixture --directory /private/tmp/jarvis-analysis-fixture
export RP_ENV=dev
export RP_ANALYSIS_CONFIG="$(cat /private/tmp/jarvis-analysis-fixture/policy.json)"
python -m jobs.common.analysis catalog
```

Use an empty directory; the seed command refuses to overwrite a fixture. It is an
upstream synthetic database producer, not a consumer that reads market-data
files. Then open [governed.ipynb](../examples/analysis/governed.ipynb), or call
`summarize(date(2026,12,20))` from
[the shared research function](../examples/analysis/access.py). Both read raw and
derived publications from SQLite and retain query receipts. The synthetic result
is two rows in each dataset, mean close 11.5 and total P&L 4.0. The clean-kernel
test uses the frozen interpreter, not saved notebook outputs.

## Rollout and remaining acceptance

Drain notebook sessions and preserve their private source. Have source owners
create least-privilege reader views/roles, a separate audit writer and credentials;
bootstrap the audit table, then deploy the reviewed policy and CA/source mounts.
Review the IAM removals and outbound default-deny Terraform plan before applying.
Configure every necessary endpoint before restarting services, including approved
package mirrors if an AWS/Azure bootstrap still installs host packages. Default
empty egress intentionally cannot provide a working cloud environment by itself.
Never temporarily restore world egress to get a market-data query working.

In staging, prove approved queries and audit retention/restore, forbidden writes,
wrong-environment and unapproved-dataset denial, direct data-bucket read denial,
and failed outbound access to vendor/unapproved database endpoints. Confirm
image pulls, secret access, tunneling, DNS and logging still work under the
actual effective policies. Only then promote the same reviewed configuration.
No infrastructure apply, native live network test, new production credential or
release deployment is included in local completion. P5.7 [backfill exercises](backfills.md)
is complete locally; P5.8 is next and owns the wider reproducible research workflow
and promotion UI.

## Local verification record — 2026-12-20

- Full regression suite with disposable PostgreSQL 17: **433 passed, 3 skipped**.
  Targeted checks also passed after the final profile-drift safeguard and ownership
  documentation update, including clean-kernel notebook execution.
- Native PostgreSQL tests reject reader writes/ungranted tables and audit-writer
  market reads, UPDATE and DELETE; audit receipts remain INSERT-only.
- Terraform mock checks: **26 GCP, 8 AWS, 4 Azure passed**. Azure checks use plans
  to retain the existing database deletion protection; no cloud apply occurred.
- Ruff lint/affected-file formatting, `mypy jobs ctl` (43 source files), frozen
  offline dependency check (353 packages), source/wheel build, example-policy
  validation, ownership rendering, source-input checks and whitespace checks passed.

No release image was built or deployed. Effective live network/IAM behavior,
source-owner roles/secret grants, native database audit configuration and audit
restore remain environment qualification rather than local test claims.

## Individual research governance (REX-004)

The optional [individual authority and research status contract](research-governance.md)
extends this legacy trusted single-user interface with native per-person LOGIN
bindings, classified fields, bulk/export approvals, scoped observations and hard
revocation. Its [staging qualification plan](research-governance-staging-plan.md)
keeps source-owner approval and integrated/production acceptance separate.
