# TEAM-001: shared notebook and retained source commit references

Status: locally implemented and verified; base dashboard extension `bee37bd` / PR #198.
Guide: production-project-template `c5b331b` brief/threat/verification loop.
Scope selected by Josh: existing shared notebooks and retained research source
commits. No new library, Git service, credential or external fetch is required.

## Outcome and blocking rubric

Discover an authorized shared notebook's recorded immutable source snapshot,
inspect and open that exact sanitized source using current native collaboration
view rights. Reading must not launch an editor/kernel or require edit permission.
Current project/native actor/owner/grant/state/epoch and snapshot integrity remain
authoritative; restoration changes invalidate old context. Purged payloads remain
unavailable and are never replaced by newer source. Source preview is inert,
escaped, bounded and private; no notebook outputs or scripts execute.

Discover retained source commit metadata through the individual's existing native
report publication rights. Inspect verifies the retained report/source closure;
show the exact commit and source digest with related run/report references. The
project's approved repository name is operator metadata, not verified Git hosting
access. Do not fetch Git, imply a remote commit exists, download a source archive,
or send project metadata to an external service in this slice.

Blocking evidence: native PostgreSQL 16/17 distinct owner/view/edit/denied users;
project and native revoke; owner disable; restore epoch, purged/corrupt source;
old snapshots and exact source commits; disabled/missing authority; actual Hub
HTTP search/detail/preview/copied-link denial; CLI/schema/types/lint/package and
prior project/collaboration/publication regression checks. Three evidence-changing
passes or one engineering day; stop on unresolved disclosure/integrity failures.

No database migration/grants or deployment is planned. Deployed login/proxy,
supported clients and complete authority backup/restore remain pending the user's
selected existing development/staging Hub URL and test access. No operational
acceptance is claimed by local synthetic checks.

## Verification results — 2027-01-01

- PostgreSQL 16 complete project and native collaboration registry regression:
  **146 passed, 2 skipped** (explicit report and dashboard browser replays, already
  covered by their separate opt-in records).
- PostgreSQL 17 focused document/source/HTTP/client and native collaboration
  registry regression: **61 passed**.
- Actual native Hub HTTP handlers with synthetic authentication exercised
  view-only search/detail/exact plain-text preview, private/sandbox response headers,
  wrong versions, unauthenticated access and copied-link revoke. Native tests cover
  owner disable, project revoke, restoring/disabled documents, epoch changes, exact
  older snapshots, purged/corrupt source and revoke after verification.
- Retained commits are discovered under native individual publication rights;
  current disclosure revoke denies old links; substituted metadata is rejected
  against the verified source closure. CLI rejects a mismatched source snapshot.
- Ruff passed, mypy passed (**166 source files**), OpenAPI **1.4.0** matches the
  generated artifact, frozen/offline wheel build passed and git diff check passed.

Reproduce with `JARVIS_TEST_POSTGRES_PORT=<owned-loopback-port> .venv/bin/pytest
-q tests/test_projects tests/test_collaboration/test_registry.py`. All database
changes used isolated synthetic databases. No source/archive bytes, transcripts,
credentials or raw tool logs are retained as evidence in this record. The existing
task-owned PostgreSQL services are cleaned up after the remaining native checks.

No native schema/grant or production change. Source review and deployed operations
acceptance remain outstanding. Rollback disables the project feature and restores
the prior qualified artifact while retaining native source snapshots and grants.
