# Research reports, deterministic cache and retention

P8.5 / REX-005 implements research-delivery items 14–16. The acceptance rubric is
[the verification plan](research-publication-plan.md). The PostgreSQL authority
extends [REX-004 individual governance](research-governance.md); researchers cannot
create its schema, change owner policy or replace retained canonical bytes.

## Reports

A report starts from a successfully completed durable run, its verified manifest
and the exact reviewed project source. `report.json` uses
[the report schema](../schemas/research-report.v1.json). Customize the title,
subtitle, section order, explanatory text, selected metrics, decimal precision,
units, bar charts, accent and A4/Letter page size. Text is escaped. Arbitrary HTML,
JavaScript and external resources are unsupported. The embedded PDF font rejects
unsupported characters instead of silently losing content.

Author and native login, independent reviewer and login/time, project/environment,
run/time, code commit/tree, dependency lock, image digest, runtime, parameters,
seed, knowledge cutoff, snapshot/revision/checksum/contract/mapping identities and
renderer source/runtime/font hashes are mandatory. They cannot be hidden by report
configuration. The report retains the complete run manifest and source closure.
The renderer's identity is distinct from the analysis runtime's identity.

With individual research profiles configured using the normal `ctl` configuration:

```sh
ctl research report prepare RUN_MANIFEST_URI PROJECT_DIR PROJECT_DIR/report.json --policy ACTIVE_POLICY_ID
ctl research report review DRAFT_ID --policy PUBLISHED_POLICY_ID --ttl-seconds 3600
ctl research report publish REVIEW_ID
ctl research report download REPORT_ID APPROVED_PRIVATE_ROOT/new-report
ctl research report reproduce REPORT_ID EMPTY_RECOVERY_DIR
```

The reviewer runs `review` using their own delegated native login. Author and
reviewer must be different principals and logins. Review seals exact bytes against
native database time; the author cannot substitute content during publication.
Lease expiry, reviewer disablement, review revocation, source authorization changes
or policy mismatch deny publication. `revoke-review REVIEW_ID` revokes an approval;
it does not erase already published history. Any correction needs a new draft,
review and publication. Download requires an owner-approved destination root, a
private parent and a new directory. The retained database bundle is canonical;
downloads are hash-verified copies.

Workspace recovery restores source without requiring the former workspace or Git
checkout. Both HTML and PDF must regenerate byte for byte under the recorded
renderer. Metric recomputation bypasses the cache and re-reads the original
approved database snapshots. If the analysis runtime differs, reproduce through
the existing pinned batch workflow, then pass its verified manifest with
`--recomputed-manifest URI`. That run must match the original code, runtime,
parameters and input pins, and explicitly bypass cache. Legacy frozen workers that
predate result caching retain their original uncached wire format. A missing original runtime
or source snapshot is a failed recovery, never inferred data.

## Cache

Caching is disabled by default and remains compatible with existing manifests and
frozen workers. To opt in, commit this project configuration and select an execution
mode through `ctl research run ... --cache-mode use`:

```toml
[cache]
deterministic = true
policy = "owner_approved_active_policy"
```

Opt-in cache modes require a runtime built with this implementation. They do not
upgrade an existing frozen worker or authorize image promotion; legacy workers
continue using the uncached default until a reviewed runtime rollout.

`use` looks up a result, `refresh` recomputes and checks deterministic agreement,
`bypass` computes without reading or writing the result cache, and `off` preserves
the previous workflow. A project declaring `deterministic = false` never uses or
populates the cache, even with `use`/`refresh`. Runs record their cache state and,
when used, key, immutable record ID and original producer run ID.

Keys include code/lock/image/actual runtime, project/environment/principal, source
connection profile hashes, parameters, seed, temporal plan and full immutable input
pins. New correction snapshots and revisions produce new keys; old pinned results
remain reproducible. Source mutation under an existing pin fails checksum
validation. A hit re-reads and validates approved database inputs and current
individual grants before skipping computation. Neither cache lookup nor bypass
introduces a file/vendor market-data input route. Cached payloads contain bounded
numeric aggregate metrics and temporal evidence, not source tables. Native policy
must explicitly allow each dataset/revision/mapping for cache and/or reports;
`no_export`, unknown classification or insufficient grants deny use.

Concurrent equivalent writes share a native lock and return one retained record.
Different results for the same identity fail rather than replacing a result.
Expiry creates a new retained generation; reference edges protect cache records
used by live drafts and reports.

## Owner bootstrap and policies

An authorized database owner installs
[publication-schema.sql](../jobs/common/research/publication-schema.sql) in the
existing approved governance database. Runtime logins receive SELECT through
forced RLS and EXECUTE on selected functions only. They receive no DDL, table
mutation, recovery certification or policy-management authority. Bootstrap is a
separate reviewed owner operation, not worker startup.

`python -m jobs.common.research.publication_admin --help` exposes `install`,
`policy`, `capability`, `dataset`, `backup`, `restore` and `certify-recovery`.
`RP_RESEARCH_PUBLICATION_OWNER_CONFIG` contains a validated PostgreSQL source
profile referencing credentials through the existing environment/secret mechanism;
never put credentials in command arguments or policy files. `install --login LOGIN`
installs the schema once and grants the narrow runtime interface. Capability
assignments `review`, `operate` and `read_published` are explicit owner decisions.
`dataset LOGIN DATASET --cache --report` binds permissions to the current native
owner-policy revision and mapping, requiring an existing dataset grant. Omit a
flag to deny that use. Revise grants when source-owner policy changes.

[Retention policies](../schemas/research-retention-policy.v1.json) explicitly bind
an immutable policy ID to environment, project, lifecycle, minimum duration,
optional expiry, deletion enablement, approving owner and approved private download
roots. There are no invented production durations or automatic deletion defaults.
Download roots must be absolute paths; changing the caller's working directory
cannot broaden an approval.
Use a new policy ID to change rules; existing records keep their policy, minimum
and expiry. Scratch, active, published and regulated states have separate policies.
Drafts use scratch or active policies; cache writes require active; reviewed publication requires published or
regulated; scratch uses scratch. Expiry is deletion eligibility, not a promise that
legal holds or referenced objects disappear. Cache lookup and review leases enforce
their own expiry without destroying retained evidence.

```sh
ctl research retention inspect RECORD_ID
ctl research retention hold RECORD_ID LEGAL_CASE_TICKET
ctl research retention hold RECORD_ID LEGAL_CASE_TICKET --release
ctl research retention expire RECORD_ID
ctl research retention sweep --limit 100
```

Expiry/sweep default to dry run; `--apply` requests deletion. Only a delegated
operator in the same native environment/project can place/release a hold or purge.
A live hold on a record or any referencing ancestor blocks deletion. Live incoming
references, minimum retention, missing approved expiry/deletion enablement and
unverified recovery also block deletion. Purge removes payload only; identity,
SHA-256, provenance metadata, reference edges, hold history and audit tombstones
remain. Purge removes full manifest/spec/result copies from tombstone metadata,
keeping run/code/image/runtime identities and hashes instead. Source market
databases and arbitrary user workspace/download files are
never swept. Workspace tenancy/storage lifecycle belongs to REX-006.
Sealed review copies inherit their live draft/report closure. Their bytes are
removed only when that closure is gone and the exact review hashes occur in a
certified restored backup; approval identity and digests remain as tombstones.

## Backup, recovery and operations

Before enabling deletion, the owner takes a consistent scoped backup, retains its
separate trusted SHA-256, restores into an independently provisioned empty database,
and certifies that restored state against the trusted backup. Existing individual
identity/grant foundations must be provisioned separately on the recovery target;
restore never invents or broadens access. Forced RLS remains enabled throughout.

```sh
python -m jobs.common.research.publication_admin backup --environment stage --project PROJECT --path PRIVATE_BACKUP
python -m jobs.common.research.publication_admin restore --environment stage --project PROJECT --path PRIVATE_BACKUP --sha256 TRUSTED_SHA256
python -m jobs.common.research.publication_admin certify-recovery --environment stage --project PROJECT --path PRIVATE_BACKUP --sha256 TRUSTED_SHA256
```

For `restore`, the owner profile points to the empty target. For certification,
the owner profile points to the source and
`RP_RESEARCH_PUBLICATION_RESTORE_CONFIG` points to the independent restored target.
Certification checks exact scoped table state and original payload hashes before
recording owner-only recovery facts. Same-database proof, tampered backups, wrong
scope, nonempty targets, schema mismatch or source changes fail. Restrict backup
storage through the same approved legal-hold and access procedures as reports.
Certification proves recovery at its recorded time; the operator must keep that
backup and its recovery target available through the applicable retention/hold
period. Never destroy the sole certified backup while relying on its receipt.

Monitor immutable `publication_event` operations and non-success purge states.
Runtime publication connections use a 30-second statement budget, five-second
lock budget and 120-second idle-transaction budget; owner recovery statements use
60 seconds with the same lock/idle limits. Lock/timeout failures roll back and do
not trigger automatic retries. On ambiguous completion, inspect the native scoped
record/review ID, producer run and exact digest before retrying. Retention mutations
share the project lock; cache writes additionally lock the exact logical key.
Policy/capability/source-owner approvals remain reviewable native facts. Audit
contains operation, identity, record/digest and bounded labels, not query rows.
Operators inventory live record metadata `manifest` and `inputs` plus
`publication_reference` before coordinating any upstream snapshot/OCI/source
retirement. External source owners must retain referenced immutable snapshots and
original runtimes; this component cannot prevent an unrelated database owner from
deleting them. Retention of published source/manifest closures is enforced here.

Backups fail above 64 MB or 10,000 scoped rows per table; publication fails above
16 MB per bundle, 5 MB of source, 128 input pins or the renderer's output/page
ceilings. Those limits fail explicitly without truncation. Larger deployments need
a separately reviewed backup/renderer scale path before enabling deletion.

Privileged database owners and deliberately hostile Python are outside the
cooperative-code integrity claim. Native individual grants, independent exact
review, immutable bytes and reference/hold locks form the runtime access boundary.
Publications do not automatically declassify data or override source licensing.
