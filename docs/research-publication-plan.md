# REX-005 verification plan

Authority: P8.5 in [the production plan](../PRODUCTION_PLAN.md), section 12 items
14–16 in [the research delivery plan](required-research-delivery-plan.md).
Implementation owner: platform maintainer. Production retention periods, dataset
licensing decisions and reviewer/operator capabilities remain owner-approved
database facts. No production periods or legal obligations are invented.

The work follows the production project template's verification-loop, telemetry
review and threat-model guides. Branch: `feat/research-publication-20261227`,
starting at `bec8ab8`, stacked on REX-004. The frozen pilot stays unchanged.

## Acceptance rubric

| Blocking outcome | Required evidence |
|---|---|
| Immutable configurable reports | Real HTML and parsed PDF contain selected sections, metrics and mandatory author/reviewer/time/code/image/lock/runtime/run/snapshot provenance; native database permissions prohibit replacement; changed content needs a new exact review |
| Deterministic database result cache | Hit skips computation but revalidates source snapshots and individual access through approved database connections; changed code/parameters/runtime/inputs/corrections miss; corruption fails; refresh checks deterministic agreement; bypass/nondeterministic runs do not reuse or populate cache |
| Retention and recovery | Owner-approved scratch/active/published/regulated policies, database time, legal holds and reference closure block premature deletion; verified restore precedes payload purge; tombstones retain provenance; revoked identities cannot read retained bytes |
| Workspace-loss reproduction | Restore reviewed source and manifest from the retained publication, re-read approved immutable database snapshots, reproduce metrics and byte-identical HTML/PDF under the recorded renderer |
| Isolation and failure handling | Two native PostgreSQL logins cannot impersonate, read or mutate each other's cache/drafts; only delegated reviewers approve; only delegated operators hold/expire; source grants, classifications, licensing and approvals are freshly checked |

## Design boundaries

Canonical report bundles, source/manifest closure and cached aggregate metrics live
in a dedicated approved PostgreSQL authority using native individual identities,
RLS and narrowly scoped server functions. HTML/PDF downloads are verified copies;
they cannot replace the canonical immutable publication. No market-data file cache
or alternate data-input route is introduced. Cache entries contain only bounded
numeric research results and temporal evidence, never source tables.

Reports are assembled from typed text, metric tables and charts. HTML is escaped
and has a restrictive CSP; the PDF renderer cannot fetch URLs or execute HTML.
An embedded pinned font and invariant PDF rendering support reproduction.

Cache use is opt-in for committed deterministic project code. It is scoped to
the authenticated principal/project/environment. Source validation and final
authorization remain mandatory on a hit. Exact input snapshots and correction
revisions, code, parameters, seed, image, runtime and environment identify a key.

Native records are insert-only for researchers. An exact, independent reviewer
approval seals publication bytes; publishing cannot substitute a different bundle.
Policies and dataset/reviewer/operator capabilities are owner-maintained. Owner
recovery is a separate privileged path. Arbitrary hostile Python and privileged
database owners are outside the cooperative research-code integrity claim; native
grants, review and immutable receipts preserve the access boundary.

## Verification and stopping rules

Implement and verify the database boundary, renderer/cache integration, then
retention/recovery. Use isolated PostgreSQL 16/17 fixtures and synthetic inputs.
Run focused failure/concurrency cases before the full regression suite and CI.
Retain hashes and controlled aggregates, never credentials, query rows or private
reasoning. Stop destructive operations on missing policy, unresolved publication,
restore mismatch, legal hold, reference conflict or authorization failure.

Component qualification uses task-owned PostgreSQL 16/17 databases and synthetic
inputs in local/CI native engines. It does not claim a new GCP frozen-image or
Cloud SQL deployment. Installation into existing staging foundations requires a
separate reviewed owner rollout; integrated provider acceptance remains REX-008.
No new VM, SQL instance, GPU, production mutation, pilot upgrade, merge or cloud
workload is part of this component qualification. Cloud resource spend is zero.

## Verification disposition

Risk class: material transactional/data-integrity change. No paid cloud resources
are authorized or needed for this verification path. The pass rule is every
blocking row above, focused native failure/concurrency tests, the complete local
regression suite and PR CI. Stop on unresolved access, recovery or retention
failure; do not weaken assertions or invent missing owner facts. Migration rollout
and independent production acceptance remain separate decisions.

| Pass | New evidence | Finding and correction |
|---|---|---|
| Renderer and cache identity | Real parsed PDF, escaped HTML, metric selection/order, independent exact provenance and key mutation cases | Retain renderer source/font and complete package inventory separately from analysis runtime; paginate the maximum chart selection |
| Native PostgreSQL | Separate SQL logins, server functions, RLS, current grants/source hashes, concurrent cache writes and real correction publications | Correct PL/pgSQL CASE syntax; make synthetic Git identity and UTC calendar contracts explicit; preserve existing temporal checks |
| Workspace loss | Delete project, restore source from retained publication, bypass cache and recompute original approved snapshots | Resolve only internally allocated macOS temporary paths; user symlink, Windows drive/stream/device source paths and unapproved/relative download paths remain denied |
| Retention and recovery | Independent empty-database restore, trusted checksum, legal hold/reference closure, stale-backup denial and tombstones | Govern sealed review copies as part of the draft/report closure; require their exact backed-up hashes; remove expired text/metrics from metadata |
| Final quality gates | Full local native regression plus PostgreSQL 16/17 and repository CI | See the dated qualification record for final counts, file identities and cleanup |

The PostgreSQL production-readiness template informs transaction/search-path/
role separation, bounded statements and locks, migration aborts, restore checks
and runbooks. Existing provider networking, TLS, credential rotation, backup
scheduling, regional failover, capacity/SLO ownership and production rollout are
inherited operating foundations, not established by these small synthetic tests.
