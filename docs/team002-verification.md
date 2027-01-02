# TEAM-002: versioned research records

Status: implemented and locally verified (2027-01-02); base TEAM-001
`577f3a3` / PR #202. Source review and deployed acceptance remain pending.
Guide: production-project-template brief/threat/verification-loop templates.
Implementation: Codex at Josh's request; source review and deployed acceptance
remain separate from local synthetic verification.

## Outcome and invariants

Create, find, read and revise optional project-scoped research records through the
Hub, API and installed CLI. Question, hypothesis, protocol, findings and decisions
are optional text. Teams can publish immutable template versions with typed custom
fields and configurable statuses/transitions; no record/workflow is required to
use notebooks, data, runs or reports. Existing records pin their exact template.

- Default private records; explicit current view/edit grants or project visibility.
  Every read/write checks native individual/project and current record authority.
  Owner/configuration privileges do not silently disclose private content.
- Append-only, digest-bound retained revision envelopes, optimistic revision/ETag
  checks, idempotent operation IDs, immutable templates and metadata-only audit.
  Restore epoch rotation invalidates stale edit tokens without altering history.
- Store exact typed evidence identities/digests, never copied source titles/snippets
  or arbitrary URLs. Check original native permissions/integrity when linking and
  displaying. Unavailable evidence blocks body disclosure; owners can see neutral
  revision metadata for repair, others cannot discover blocked content. No silent
  replacement with a newer object. Search returns no hidden source counts.
- Explicit owner-approved classification/retention policy; reuse publication holds,
  expiry, verified recovery and immutable tombstones. Native publication readers/
  reviewers gain no private study read capability. Controllers receive only scoped
  functions, no study/publication table writes. Production mutation is disabled.
- Opt-in feature, bounded inert text/JSON/forms, native authenticated scopes/XSRF,
  private responses, fixed guarded links, eight evidence links, 128 KB payloads,
  101-candidate searches and bounded history pages/worker admissions. No source body,
  prompt/transcript, private reasoning or credential in operational events.

## Blocking rubric, budget and rollback

| Dimension | Required evidence |
|---|---|
| Journey | Native create/find/read/revise/history, all optional fields, configurable template evolution/statuses, exact evidence, browser and installed CLI |
| Concurrency/integrity | Two editors, identical/conflicting retries, expected revision/ETag, immutable payload/template, purge and restore epoch |
| Authority/disclosure | PostgreSQL 16/17 private/project/explicit ACL, view-only/wrong-scope/denied users, project/identity/source revoke, disabled/missing authority, raw SQL negatives |
| Web/operations | XSRF/escaping/bounds/private headers, no source-URL fetch or execution, backup/restore/holds compatibility, schema/package/type/lint and project/publication regressions |

Reassess after three evidence-changing passes or one engineering day; no paid/cloud
resources or production mutation. Use only labelled task-owned synthetic local
PostgreSQL/runtime fixtures; stop on disclosure, privilege expansion, lost history
or cleanup failure. Rollback disables new record routes/mutations and restores prior
qualified artifacts, retaining additive schema, grants and immutable payloads.
Staging URL/test access remain pending under the existing TEAM-001 qualification
runbook; local checks cannot self-approve deployment or owner operating acceptance.

## Local implementation and evidence

The implementation adds opt-in project `study` references, bounded Hub/API/browser
and CLI records, immutable template versions, current private/selective/project
authority, optimistic revisions and stable operation receipts. Configurable fields,
statuses and transitions remain optional. Native study metadata uses forced row
security; retained payloads reuse the publication authority without granting ordinary
publication readers private record access. Every evidence body/open remains guarded
by its original permissions and exact digest. No external source service was added.

Reassessed after native/HTTP, browser and recovery passes: the blocking rubric and
resource limits remain unchanged. Corrections addressed form/schema validation,
inert conflict preservation, body/query logging, private draft context binding and
complete study recovery. Verification uses only the labelled task-owned PostgreSQL
16/17 containers (`com.jarvis.task=team002-records-20270101`), a loopback synthetic
Hub scope/XSRF fixture, local Chromium and an offline-built wheel. Synthetic HTTP
identity injection is explicit; it does not qualify a real identity provider/proxy.
No cloud resources, real research files, paid models or production grants were used.

Locally verified cases include native immutable history; explicit view/edit/project
visibility and revocation; restricted-purpose/template metadata denial; concurrent
edit conflicts and stable retry receipts; ACL/restore epoch invalidation; immutable
template evolution/retirement; exact report/dataset evidence with disclosure revoke;
capacity, expiry/tombstone/hold and raw SQL negatives; signed XSRF and wrong scopes;
inert rendering and conflict drafts; parameter-safe database logging and access/error
query redaction; private origin-bound CLI drafts; and the packaged CLI outside the
checkout against native HTTP/SQL. Source review remains independently required.

The recovery rehearsal backs up the publication closure and all eight study tables,
rejects a stripped publication-only backup, restores into another matching database,
verifies the exact backup digest, reconciles synthetic native/project/record grants,
rotates the study epoch and proves preserved old history plus stale-edit/revoked-user
denial before serving. Existing publication hold/recovery rules still prevent purge.
This is complete study-authority recovery; full deployed Hub/source/directory backup,
supported-client/platform and RPO/RTO qualification remain required.

The [operating guide](research-records.md) documents opt-in owner provisioning,
approved classification/retention, templates, private drafts, bounded capacity,
logging prerequisites, migration rollback and isolated restore reconciliation.
The new PostgreSQL 16/17 workflow replays records, Chromium, HTTP, packaged CLI and
recovery; actual hosted workflow results must be reviewed before merge.

Final local verification:

- PostgreSQL 16 affected project/study/publication/workspace suites: 350 passed,
  three explicit runtime/browser checks skipped (managed dashboard browser,
  report browser, root Linux notebook fixture). No deployed qualification claimed.
- PostgreSQL 17 study/HTTP/project contract/packaged-client suite: 106 passed,
  including local Chromium and native create/revise/retry/exact-history clients.
- Final restore logging/privacy/classification/retirement subset: seven passed;
  unexpected-error/access-log and HTTP scope checks: ten passed.
- Portable host regressions: 128 passed. The installed project wheel replay was
  separately rerun successfully with an absolute artifact path after its fixture
  changed working directory; no ambient credential fallback was introduced.
- Ruff and mypy passed (177 source files); generated API/Hub contracts matched;
  offline wheel build and documented owner/CLI entrypoints passed.
- Both labelled task-owned PostgreSQL containers were removed; the task label
  query returned no remaining fixture containers.

## Remaining acceptance

The first hosted record jobs stopped before tests because `uv build` does not
support `--frozen`. The workflow now builds with `uv build --wheel`; the exact
corrected build command passed locally. Dependency installation retains its
existing `uv sync --frozen` gate. Hosted record checks must rerun before merge.

TEAM-001 PRs #194/#196/#197 currently have 51 successful checks each. PRs
#198/#199/#200/#202 have 48 successful and three failed managed-dashboard native/
Chrome/Firefox checks (candidate proxy probe failures). No review approval is
recorded. The stack is not ready to merge; this change does not bypass those gates.
The new record PR stacks on #202. Keep its source review and CI explicit.

Use the selected existing development/staging Hub when URL/test access and resource
limits are supplied. Deploy matching approved Hub/runtime/client artifacts, perform
the TEAM-001 login/proxy/supported-client/full backup-restore qualification, and add
records/templates/sharing, copied exact revisions, permission/disclosure revocation
between steps, uncertain-save retries and isolated study restore reconciliation.
Named research, security/data and operations owners retain their acceptance roles.

## Protected merge integration follow-up (2027-01-02)

PR #203 is the combined TEAM-001/002 merge point; its dependency commits remain
in history. Current-head managed load qualification exposed one
`start_authority:ResearchError` with the fixture's data-unavailable indicator and
Hub registry-busy errors. Cleanup completed; the failing viewer remained running.
The previous route/timing corrections did not eliminate this admission burst.

The runtime now retries only HTTP 503, at most three attempts within the original
query/permission deadline, checking native permissions on every attempt. A denial,
changed binding or expired budget still fails closed. Query-start/finish events use
stable per-Hub/session/query/event identities and an atomic primary-key conflict
check, so uncertain authorization responses cannot duplicate the logical audit
event. This does not replay evaluation, cache permission or increase test budgets.
The native event test repeats the exact event and then revokes the same viewer;
that retry is denied. The runtime/operations/timing subset passed 31 checks;
Ruff and targeted mypy passed. Full hosted current-head load qualification remains
required before merge. No branch protection or load threshold was changed.

The following current-head pass completed 50 checks but exposed three remaining
gates: macOS 26 descendant state and Chrome/Firefox native viewers. Firefox's
bounded worker diagnostic classified a finish-authority `ReadTimeout`; its client
cutoff was two seconds while the native Hub authority lane allows five. Query
permission I/O now uses at most five seconds **within the same original query
deadline**; default standalone permission work keeps its original two-second total.
No test or release-query budget changes. Chrome's separate cold widget timeout
remains subject to full hosted qualification; it is not declared solved.

The Darwin fixture now verifies the actual state of its exact owned child PID,
using the same absent-or-zombie criterion already used on Linux. A zombie cannot
execute; a live/unverifiable descendant still fails. The real local Darwin
runtime/deadline subset passed 22 checks, including native process-group teardown,
without changing its time bounds. Hosted current-head checks must rerun.
