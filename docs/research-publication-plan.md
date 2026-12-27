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

Native staging qualification will use only task-owned synthetic metadata on the
existing staging database/service foundations, with an explicit bounded resource
plan before execution. No new VM, SQL instance, GPU, production mutation, pilot
upgrade, merge or unapproved cloud workload is part of local implementation.
