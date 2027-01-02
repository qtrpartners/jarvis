# TEAM-001: retained completed-run history beyond published reports

Status: locally implemented and verified; base context extension `6ec9e2b` / PR #200.
Guide: production-project-template `c5b331b` brief/threat/verification loop.

## Outcome and blocking rubric

An individual explicitly records a completed run through the existing research
CLI after native completion marker/output verification. Retain the exact complete
manifest using an additive owner migration, an approved active retention policy
and the individual's native publication role/current report-disclosure permissions.
The Hub discovers authorized retained manifests without fetching arbitrary storage
URLs; inspection verifies exact payload/manifest/scope and exposes only bounded
safe run metadata. Link only currently authorized reports containing that exact
manifest. Existing reviewed-report-backed run references keep their exact versions.

No project grant, publication cache, unchecked manifest URL or controller identity
can establish completion or source disclosure. Operations-only identities cannot
record researcher runs. Repeated identical registration is idempotent; conflicting
manifests, changed policies, purged tombstones, expired data and mismatched identities
cannot replace an earlier record. Current data/identity/project revocation denies
discovery and opening. Retention/holds/recovery remain native publication controls.

Blocking evidence: PostgreSQL 16/17 owner migration, least-privilege execute/RLS,
distinct users/capabilities, immutable/idempotent/conflicting registration,
completion/output integrity, source-disclosure/identity/scope changes, expiry/purge,
safe Hub metadata and exact related reports. Include native publication backup/
restore compatibility, project/publication regressions, contracts, lint/types and
wheel packaging. Three evidence-changing passes or one engineering day; unresolved
authority, completion or integrity failures block this slice.

No deployed migration or production write. The user chose an existing development/
staging Hub and will provide URL/test access; deployed login/proxy/client and full
authority backup/restore qualification remain pending. Recorded completion is a
producer assertion verified against its retained manifest/output protocol, not
independent attestation of methodology or scientific validity.

## Verification results — 2027-01-01

- PostgreSQL 16 complete project/native publication regression: **217 passed,
  3 skipped** (explicit report/dashboard browser and installed-wheel replays,
  already recorded under their separate opt-in verification).
- Final completed-run native/CLI/Hub-handler suites: **28 passed on PostgreSQL 16
  and 28 passed on PostgreSQL 17**. This includes independent publication backup/
  restore with the additive schema, concurrent idempotent retries, migration rollback,
  separate registration-grant revoke, raw SQL contract/disclosure enforcement,
  operations-only rejection, source/index integrity, exact related report versions
  and revoke after verification. Read-only project/native permission boundaries
  survive all denied registration cases.
- Existing project CLI/client/context suite: **54 passed**. Actual Hub handlers
  used synthetic authentication for completed-manifest search/detail, exact related
  report links, private responses and copied-link denial after disclosure revoke.
- Ruff passed; mypy passed (**169 source files**); OpenAPI **1.5.0** matches its
  generated artifact; frozen/offline wheel build and diff checks passed. The wheel
  contains the additive SQL migration and both native/history runtime modules.
- Both synthetic PostgreSQL containers were ownership-checked, removed and verified
  absent after all native checks. Local runtime/browser processes also exited.
  No remote target, production authority or paid resource was changed.

Reproduce with `JARVIS_TEST_POSTGRES_PORT=<owned-loopback-port> .venv/bin/pytest
-q tests/test_projects tests/test_publication`; focused tests are
`test_run_history.py` and `test_run_history_http.py` under `tests/test_projects`.
Registration and owner migration are explicit commands, not side effects of Hub
discovery. Existing report-backed references remain usable without this migration.

Source review and deployed owner acceptance remain outstanding. Use the
[existing staging Hub runbook](team001-staging-qualification.md) after Josh supplies
the selected URL/test access and operators identify the approved resource/restore
boundaries. The local publication restore is scoped evidence; it does not qualify
complete Hub identity/proxy/client or whole-authority operational recovery.
