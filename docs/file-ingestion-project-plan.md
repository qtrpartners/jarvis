# Local and shared-file ingestion

Status: required, planned; added 2027-01-01 at the project owner's request.
Authority: P13.9–P13.12 / CONN-009–012 in the
[production plan](../PRODUCTION_PLAN.md) and
[shared connector plan](connectors-ingestion-project-plan.md).
Baseline: main `75d5b17`. No file connector, workbook viewer or VBA runtime is
implemented by this amendment. Existing database-only runtime enforcement remains
until each new ingestion path passes its own gates.

## Outcome and supported sources

Users can select local files or an authorized shared folder, preview/map their
contents and publish a governed, versioned dataset for notebook, job, scheduled
batch and dashboard use. Reuse the P13 connection, authentication, sync, run and
publication APIs. A cloud runtime must receive an upload or an approved remote
connection/mount; a path on a user's computer is not automatically cloud-visible.

Required access paths are client uploads, approved local filesystem roots and
registered shared filesystem roots, including mounted SMB/NFS shares. Qualify
native macOS/Windows/Linux paths, Windows drive/UNC paths and container/remote
path mapping separately. Define whether a connection runs on a managed runtime
or an approved source-side agent; do not require mounting a whole personal drive
into a notebook. Source ACLs and Jarvis project/dataset grants both apply.

| Format | Required ingestion contract |
|---|---|
| CSV / TSV | Explicit encoding, delimiter/quoting/header, null, decimal/date/time and column-type mapping; deterministic multi-file ordering |
| Parquet | Declared schema, partition/glob selection and compatible schema evolution with bounded batch reads |
| JSON / JSON Lines | Explicit record path or line framing, nesting/flattening/type rules, encoding and bounded document/record sizes |
| Excel `.xlsx` | Worksheet/table/named-range selection, header/range/merged/hidden-cell policy, canonical types and Excel date-system handling |
| Excel `.xlsm` | The same explicit data extraction with retained original bytes; no automatic macro, external-link or data-connection execution |

Choose and pin maintained parser versions during implementation, including
dependency/license/security review. Publish a tested matrix for these formats;
legacy `.xls`/`.xlsb`, encrypted/password-protected files and other variants need
their own qualified adapter before being advertised as supported. File extensions
alone do not establish format safety or compatibility.

## Capture, validation and repeatable synchronization

Register source/project/environment and approved roots, filename/glob scope,
read-only source access, mapping/version and destination policy. Keep share
credentials in the existing secret boundary. Confine resolution to approved roots
and reject traversal, unexpected symlink/reparse-point escapes and mount/identity
drift. Missing/revoked shares fail explicitly rather than switching to another
local directory or a cached unapproved source.

Capture stable source bytes before parsing: detect concurrent writes, partial
uploads and changed file identity; use source snapshots/atomic publication where
available, otherwise bounded retry and an explicit unstable-source failure.
Retain an immutable original when licensing/retention permits, a content checksum,
logical connection/file version, parser/mapping versions, extraction time and
output publication identity. Filenames/mtime alone are not a snapshot. For a
multi-file dataset, record the exact inventory and each member's hash/version.
Sensitive host paths and share credentials do not enter user-visible provenance.

Preview is bounded and inference is a proposal; published datasets use explicit
reviewed schema/type/unit/calendar/primary-key and completeness rules. Apply P5/P8
contracts, source entitlements, point-in-time availability/revision semantics,
quarantine and current-grant checks. Reject incomplete/invalid publications and
advance durable checkpoints only after successful validated output publication.
Source uploads are data, not executable adapters or permission instructions.

Support explicit one-off import, recurring folder scans and reconciliation after
added/changed/renamed/deleted files. Declare append, replace/snapshot and any
row-level merge/delete semantics; file replacement is not automatically change
data capture. Deduplicate compatible imports by exact identity while preserving
per-run audit and current grants. Persist checkpoints/leases across disconnect,
restart and worker replacement. Resume transfers only where the transport
supports it safely; otherwise restart that capture and retain completed work.

Bound source/upload/download/decompressed bytes, records/columns, file/sheet counts,
parse time, memory and concurrency. Parse untrusted workbooks/archives in a
restricted worker with external links/connections and active content disabled.
Validate archive/XML expansion, malformed files and formula/spreadsheet-export
injection behavior. Keep original workbooks intact rather than resaving them
through a parser that might discard unsupported workbook objects.

For formulas, record whether the imported value is a literal, formula text or
stored calculation result. Missing/stale/unknown cached values remain explicit;
data import does not claim fresh calculation. For example,
[openpyxl distinguishes formula text and cached values](https://openpyxl.readthedocs.io/en/stable/tutorial.html)
and [does not evaluate formulas](https://openpyxl.readthedocs.io/en/stable/simple_formulae.html).
Any calculation engine needs its own qualified compatibility and execution contract.

## Delivery and technical acceptance

Platform/data engineering coordinates; data owners accept mappings/licensing,
identity/security owns grants and file/parser boundaries, workspace/developer
experience owns intake and operations owns sync/recovery. Assign named owners
before implementation. All four rows are **required, planned**; existing
CONN-001–008 retain their scope and implementation credit.

| ID / dependencies | Deliverable and accountable owner | Required acceptance |
|---|---|---|
| P13.9 / CONN-009; CONN-001/002/003, ES-03/04, SS-04/05/07 | Platform/integrations: uploads and approved local/shared-root connections with stable capture and scoped credentials | Exercise actual client-to-runtime upload, local roots and SMB/NFS access under the declared native matrix; test ACL/revoke, traversal/link/mount drift, concurrent writes, disconnect/partial upload, byte/deadline limits and cross-user/project/environment denial |
| P13.10 / CONN-010; CONN-009, P5/P8 contracts, ES-02 | Data/runtime: CSV/TSV/Parquet/JSON/JSONL and `.xlsx`/`.xlsm` parsers, explicit mappings, original/version retention and governed publication | Qualify each format independently with malformed/schema/locale/null/date/partition cases, large files and workbook ranges/formulas/cache/hidden/merged-cell policy. Verify bounded parsing, checksum/provenance, unchanged original workbook, disabled active content and complete point-in-time dataset validation |
| P13.11 / CONN-011; CONN-009/010, CONN-007, UX-004, AF readiness; TEAM integration where exposed | Developer experience/scheduling: discover/select/upload/preview/map/import/status/cancel/reconcile through CLI/API/Python, notebook and optional hub, plus recurring folder scans | Same authorized source/spec works for interactive and scheduled runs; show progress, mapping conflicts and unknown formula freshness. Share original downloads, previews and derived dataset reads under separate grants. Detect new/replaced/renamed/deleted files, deduplicate/replay correctly and emit dataset-ready only after publication |
| P13.12 / CONN-012; CONN-009–011 and existing CONN-008 release/operations | Operations/release: file/share/parser/native/compute compatibility matrix, monitoring, state/original/dataset recovery and staged rollout | Independently qualify required formats/access paths, supported native clients and affected compute providers; test parser isolation, source/credential outage/revoke, crash at capture/publication/checkpoint boundaries, multi-file consistency, restore/replay, quota cleanup and upgrade/rollback. Missing native cells remain unsupported |

Use the shared proposed `ctl connections` / `ctl ingest` interfaces rather than a
separate ingestion system; extend them with file selection/upload and mapping
operations through an implementation API ADR. Keep credentials and internal mount
configuration out of ordinary user flows. A native source agent/mount does not
grant users infrastructure administration or allow an arbitrary production task.

## Excel/VBA sharing and visualization boundary

Required scope includes protected original workbook downloads, bounded sheet/table
previews and importing selected data into governed datasets. Existing Marimo
dashboard/report workflows can consume those published datasets once file inputs
qualify; a workbook's existing charts, slicers, buttons and layout are not
automatically translated into a native dashboard.

There is currently no Jarvis Excel workbook viewer/editor, full Excel calculation
engine or VBA execution service. Full-fidelity Excel rendering/editing or a
desktop/Microsoft 365 connection is a separate integration proposal. Likewise,
running VBA needs a separately qualified Excel-compatible execution environment,
licensing/support decision and explicit code-execution/input/output/resource grants.
An ordinary upload/import/view action does not grant that authority. Microsoft
documents that [Excel for the web cannot run, create or edit VBA macros](https://support.microsoft.com/en-us/excel/work-with-vba-macros-in-excel-for-the-web).
Preserve macro-bearing originals as files while making execution status explicit.
This amendment does not adopt a full spreadsheet editor or macro runner.

P13 completion now includes CONN-009–012 alongside the existing service/warehouse
adapters. Reuse P12/P14 performance, request, resource, permission and transport
controls; preserve current restrictions until new paths qualify. No incremental
estimate is approved yet: re-estimate after parser, source-agent/mount and large-
file/workbook compatibility spikes, counting shared P13/P12/P14 work once. This
plan does not install parsers, open shares, purchase software or deploy a service.
