# Versioned research records: TEAM-002

Research records are optional project content. The opt-in Hub page at
`/hub/projects/PROJECT/records` lets a user create, find, share and revise a record,
then open an exact historical revision. The project hub also exposes the
`study` reference kind. Notebooks, runs and reports require no study record.
The [verification record](team002-verification.md) distinguishes local checks from
pending source review and deployed qualification.

## Using a record

A title identifies the record. Question, hypothesis, protocol, findings and
decisions are optional plain text. An approved template can add typed fields
(text, integer, number, boolean, choice or date), optional status names, required
custom fields and explicitly configured transitions. Teams can represent negative
or inconclusive findings without a prescribed research sequence. All content is
rendered inert; record text, notebook source and evidence never execute.

Every save appends an immutable canonical envelope with author, operation ID,
policy, exact template revision/digest, body and exact evidence identities.
History opens the selected revision/digest rather than silently following the
latest record. An edit requires the observed revision and ETag. A conflicting save
returns 409; the browser preserves submitted content for manual reconciliation.
ACL changes and restore epoch rotation also invalidate an old edit token.
Retrying the same operation/request returns its original receipt while currently
authorized; changing its content or actor is a conflict.

Records start private. Owners can explicitly grant view/edit to a current project
member, revoke that grant, or enable project visibility if the approved policy
allows it. Project visibility grants read access; editing still needs an explicit
edit grant. Only the record owner manages sharing. Project ownership alone grants
no private record read. Reads/writes check current native individual identity,
project membership, record authority and approved classification/retention policy.
Restricted records additionally require the existing native restricted-purpose
identity. A revoked or disabled authority cannot use a stale cached projection.

Add at most eight evidence references, one per line in the browser:
`kind identifier exact-version-digest`. Supported kinds are dataset, checkpoint,
workspace, run, report, dashboard, document and repository. Obtain identities and
digests from project search/inspection. Only exact native references are stored;
arbitrary URLs, nested studies and copied source snippets are rejected.
Original permissions and integrity are checked when linking and reading; dataset
evidence also needs the native report-disclosure approval. Sharing a record grants
no underlying evidence access. A revoked, expired or changed evidence reference
blocks the body: owners get neutral revision metadata and a way to append a
complete replacement; other readers cannot discover the blocked record. Search
does not expose inaccessible text or hidden result counts. Original history
retains the original link; corrections do not rewrite earlier revisions.

## CLI and API

Use the existing installed setup targets and private saved login. Reads require
the individual's `read:users!user=USERNAME`; writes additionally require
`servers!user=USERNAME`, matching existing project/workspace mutation controls.
Explicit legacy `RP_WORKSPACE_URL`/`RP_WORKSPACE_TOKEN_FILE` remains supported.
Installed selection never falls back to ambient origins, credentials or another
environment. Production mutation is disabled in both service and native functions.

```bash
ctl projects --installed --env stage records options PROJECT
ctl projects --installed --env stage records list PROJECT --query findings --limit 20
ctl projects --installed --env stage records prepare PROJECT draft.json --content content.json --policy APPROVED_POLICY --template APPROVED_FAMILY
ctl projects --installed --env stage records save PROJECT draft.json
ctl projects --installed --env stage records show PROJECT RECORD_ID
ctl projects --installed --env stage records history PROJECT RECORD_ID
ctl projects --installed --env stage records show PROJECT RECORD_ID --revision 1 --version EXACT_DIGEST
ctl projects --installed --env stage records prepare PROJECT revision.json --content updated.json --record RECORD_ID
ctl projects --installed --env stage records sharing PROJECT RECORD_ID
ctl projects --installed --env stage records access PROJECT RECORD_ID change.json
ctl projects --installed --env stage records template PROJECT FAMILY
ctl projects --installed --env stage records publish-template PROJECT FAMILY change.json
```

Content files contain a body such as `{"title":"Example","question":"Optional question"}`.
Content, sharing/template change and prepared draft files must be private regular
files, without symlinks; use a private directory and user-only permissions.
`prepare` creates a new file exclusively with user-only permissions, binds it to
the observed project/environment/Hub/origin and edit token, and records a stable
operation ID. Keep that same draft for a retry after an uncertain response.
It contains authorized research content; protect or delete it according to its
classification/retention policy. No token is embedded. To reconcile a conflict,
read current state and prepare a separate revision explicitly.

The versioned [OpenAPI contract](../config/projects/api.v1.json) describes records,
options, exact revisions, history, grants and template GET/POST endpoints under
`/hub/api/projects/PROJECT/records`. POST requests use strict bounded JSON.
Sharing changes supply operation, expected_revision, expected_etag, action
(`grant` or `visibility`) and either username/mode (`view`, `edit`, `revoke`)
or visibility (`private`, `project`). Template changes supply operation,
expected_revision and definition. Current project owners/backup owners may
publish new versions of an already approved family; other writers cannot.
Existing records retain their pinned schema. Policy/classification/capacity
approval and adding a family remain schema-owner operations.

## Owner provisioning and rollback

Prerequisites: matching Hub/runtime/client artifacts, existing native research
tenancy/publication/workspace/project authorities and a current project.
Back up those authorities before the additive migration. Using the existing
private `RP_WORKSPACE_OWNER_CONFIG` connection (never runtime credentials):

```bash
python -m jobs.common.studies.admin install
python -m jobs.common.studies.admin controller APPROVED_CONTROLLER_LOGIN
python -m jobs.common.studies.admin initialize --hub HUB --project PROJECT
python -m jobs.common.studies.admin template template.json --hub HUB --project PROJECT --expected-revision 0
python -m jobs.common.studies.admin policy policy.json
```

Install once, after project/publication bootstrap. The controller receives scoped
function execution only, with forced row security and no study table reads/DML or
publication writes. Use a matching nonproduction Hub config with
`project_hub: true` and `research_records: true` (default false).
Provision no production write route. Initialization returns the restore epoch;
retain it as controlled operational metadata.

A minimal template is `{"id":"research","title":"Research note"}`.
An example policy is:

```json
{
  "id": "research_internal_v1",
  "hub": "HUB",
  "project": "PROJECT",
  "environment": "stage",
  "classification": "internal",
  "retention_policy": "APPROVED_ACTIVE_RETENTION_POLICY",
  "templates": ["research"],
  "allow_project_visibility": false,
  "approved_by": "NAMED_OWNER"
}
```

Use valid native names and an existing active retention policy for that exact
project/environment. Published policies are immutable; allocate a new ID for a
new policy. Defaults cap a project at 1,000 records, 1,000 revisions per record and
16,000,000 retained record bytes, with at most 64 policies/template families.
An owner may set bounded numeric limits in the policy. Each body is at most
128 KB, templates 32 KB and 16 custom fields, searches inspect at most 101
candidates and history pages contain at most 50 headers. Capacity fails explicitly
with 429. Retiring a template prevents new saves using that family, preserves
historical schema reads, and requires an explicit approved replacement for edits.
Disabling a policy removes its records from current access.

Require parameter-safe PostgreSQL logging: error bind parameters are disabled
per session. If statement/duration/sample logging is enabled, configure
`log_parameter_max_length=0` through approved database administration; otherwise
record authority and study restore fail closed. Keep SQL audit extensions, HTTP
middleware and
external collectors from retaining bodies/parameters. Project routes redact query
strings from Hub access logs; malformed JSON errors never log submitted bodies.
Operational events contain IDs/digests, not research text.

Rollback sets `research_records: false`, retires new mutations and restores the
previous qualified artifacts. Keep additive tables, function grants and retained
payloads for reconciliation/recovery; do not drop history or revert the publication
kind constraint while study rows exist.

## Retention and recovery

Study envelopes use native retained `publication_record.kind=study` payloads.
Ordinary publication creator/reviewer/reader privileges do not expose private
study bodies. Existing explicitly trusted maintenance/operator authority remains
responsible for holds, expiry, purge, backup and independent recovery proof.
Immutable revision metadata survives a payload purge and cannot recreate a body.

Publication backups automatically use schema version 2 when study authority is
installed for the selected scope. They include all eight study tables plus the
publication policy/payload/hold/recovery/audit closure. A publication-only backup
cannot claim study recovery. Version 1 remains supported for scopes without studies.
The existing private-file, 64 MB and row ceilings remain in force; exceeding them
fails explicitly and needs a separately qualified larger recovery path.

Restore into an isolated matching schema, verify the expected backup digest and
independent native recovery, then restore/reconcile workspace/project identity,
grants, current approved policies and source authorities before exposing any Hub.
The publication backup is not a full Hub/directory/source-store backup.
Reconcile restored per-record grants with current authorization; an old backup
must not revive revoked access. Rotate each restored project's study epoch:

```bash
python -m jobs.common.studies.admin rotate-epoch --hub HUB --project PROJECT --expected-epoch RESTORED_EPOCH
```

Recheck exact history, current source permission, tombstones, stale-edit denial
and revoked users while isolated. Resume only after the named security/data and
operations owners accept the matching artifacts and full restore evidence.
Extend the [staging qualification runbook](team001-staging-qualification.md) with
record/template/sharing clients, revocation between discovery/read/write and
uncertain-save retry. Local synthetic checks establish neither deployed login/
proxy support nor full deployment RPO/RTO; the staging URL/test access are pending.
