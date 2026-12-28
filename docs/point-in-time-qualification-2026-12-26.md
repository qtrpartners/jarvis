# JPR-023 point-in-time qualification — 2026-12-26

## Current authority — December 28, 2026

The owner [withdrew both mandatory five-day pilots](pilot-requirement-removal-2026-12-28.md).
No five-date/day-count requirement or January 4 wait remains. The observation jobs
and pilot-dependent review/handoff jobs are cancelled. Technical qualification,
normal CI/release controls, retention/cleanup and explicit owner acceptance remain.
The withdrawal is not a passing observation, acceptance or automatic rollout.

## Historical checkpoints before the withdrawal

The recorded plans, schedules, costs and pending pilot gates below describe their
pre-withdrawal checkpoint. Their mandatory calendar/duration statements are
superseded by the decision above; measured results and failures remain retained.


Engineering scope: point-in-time research safeguards under REX-008/P8.8. Joshua
Myers requested implementation while the frozen JPR-030 pilot remains scheduled.
This record qualifies owned synthetic fixtures; it does not approve a real
exchange calendar, data vendor, model, provider rollout or production workflow.

## Delivered behavior

The [operating contract](point-in-time-safeguards.md) and versioned policy schema
extend the approved-database adapters and existing research API. Preview, Jupyter,
Marimo and detached batch use the same validation and maintained study function.

- Corrections: complete publications are selected by actual publication time,
  including noncurrent historical versions. Explicit snapshot/revision pairs
  reproduce an older correction. Later information requires a labelled
  restatement; missing, ambiguous and changed versions fail closed.
- Calendars: source-owned database publications declare open/closed dates,
  holidays, early closes, overnight conventions and immutable versions. The
  pinned `tzdata==2026.4` wheel supplies timezones on every host. Ambiguous DST
  wall times require a fold; nonexistent times and missing calendar coverage fail.
- Actions: explicit versioned split, cash-dividend, symbol-change and cash-delisting
  terms preserve permanent identities. Announcement/knowledge/effective times are
  checked separately; future effective actions are not applied early. Unsupported
  currencies/events, ambiguous terms and missing payouts are rejected.
- Universes: effective membership intervals come from snapshots known at each
  associated session's open. Historical delisted members remain available and a
  later current-only population cannot replace them. Separate sessions require
  separate population roles; overlaps, stale membership and future IPOs fail.
- Publication: requests pin policy/timezone/calendar/input identities; manifests
  retain population counts/hashes, action identity and helper-operation evidence.
  Workers recheck committed input roles, partitions, knowledge cutoffs and actual
  source sessions before importing the study. Legacy UTC projects remain readable.

## Retained verification

The [evidence summary](evidence/research/jpr023-point-in-time-2026-12-26.json)
binds implementation/lock/schema hashes and bounded local verification receipts.
The owned fixture uses two instruments, a later IPO, an historical delisting,
an early close, an explicit holiday, correction versions and explicit actions.
It is not a production-market-data publication.

The native PostgreSQL run passed 78 tests using the pinned PostgreSQL 16.12 image,
an ephemeral loopback-only database and a read-only research role. The test role's
DELETE was denied; only the test's own schema/role were cleaned up. The temporary
container was removed and its absence independently checked. SQLite exercises the
same correction and temporal contract. Both real notebook formats and the detached
harness passed; a tampered session produced no success marker and left the prior
successful publication unchanged. Negative fixtures include observations after
the decision/early close, future announcements, missing action terms, overlapping
membership, changed calendars/roles/policies, wrong revisions and wrong environments.

Repository lint, type checks and broader regression results are recorded with
their actual scope in the evidence summary. Synthetic qualification does not
prove that arbitrary Python strategies are free of causal errors; the maintained
boundary validates declared inputs and helper operations for trusted research code.

## Pilot and rollout boundary

PR #148 is merged, all 21 checks passed, and its exact-main CI
[52027510690](https://github.com/qtrpartners/jarvis/actions/runs/52027510690)
succeeded for `6526b88f5628d02ed406c64bc6916aff8451f2d1`.

The existing Mac LaunchAgent, six pinned pilot scripts and accepted notebook image
remain frozen. The pilot dates are December 28–31, 2026 and January 4, 2027 at
10:00 AM Eastern. At this record there are zero completed pilot days and no
operating/research acceptance. Joshua Myers is the named reviewer for both roles.

A separate hourly Mac watcher is registered and was read back successfully. It
validates the frozen plan/script hashes and invokes the frozen packet validator
after the dates. Only five actual qualifying days can queue this conversation
for Joshua's exact-bundle review and the requested subsequent rollout. The watcher
writes no review decision and performs no deployment. The Mac must stay available
with existing IAP/Codex access. Its initial observed state is `awaiting_pilot_dates`.

After actual acceptance, qualify one signed shared runtime/configuration across
normal GCP notebook/control/batch roles, including real tracking/catalog/lineage
delivery and outage/replay. Recheck current CI, source/digest/signature identities,
migration compatibility and protected staging approval for that exact publication.
Native tracking/lineage component receipts and fixture tests do not complete that
future integrated workflow, the full P8 exit gate or production acceptance.
