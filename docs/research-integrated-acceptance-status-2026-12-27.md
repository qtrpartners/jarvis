# REX-008 preparation checkpoint — 2026-12-27

Status: **incomplete**. No provider maturity, integrated acceptance, dashboard
pilot day or final owner approval is established by this checkpoint.

The [verification plan](research-integrated-acceptance-plan.md) follows the
production project's verification-loop, threat-model, telemetry and PostgreSQL
readiness guides. The [budget envelope](research-integrated-staging-budget.md)
records the corrected USD 25 combined ceiling. Joshua Myers is the named
research/security/data/operations reviewer for synthetic staging; actual design,
operating and final acceptance remain separate decisions. The
[proposed dashboard boundary ADR](adr/0004-live-dashboard-boundaries.md) is unratified.

## Delivered engineering

A joined native PostgreSQL journey now executes the generated Jupyter and Marimo
notebooks and independent research worker against the same approved synthetic
input publications. It compares results and catalog/manifest/lineage input
identities, interrupts the actual loopback lineage HTTP sink, replays into the
maintained PostgreSQL graph without duplicate edges, proves cache hit/bypass and
correction invalidation, obtains independent report review and tests peer denial
and legal hold. After deleting both project and local output tree, immutable
native database publications recover byte-identical HTML/PDF and recompute the
original pinned result despite a later source correction.

The journey found a real template defect: the generated Marimo notebook asserted
the sample SQLite fixture's exact mean/count, rejecting legitimate native data.
Those assertions now remain only in the generated synthetic tests. The notebook
uses the same maintained function as Jupyter and batch for the approved source.

The [controlled journey receipt](evidence/research/rex008-preparation-2026-12-27/joined-journey.json)
and [validation manifest](evidence/research/rex008-preparation-2026-12-27/validation.json)
record the narrower scope, hashes, counts and remaining gates. The joined case
passes; the local regression passes **1,099 tests with 17 skips**, Ruff passes and
mypy passes over 128 source files. [Native workflow 52191165659](https://github.com/qtrpartners/jarvis/actions/runs/52191165659)
passes the joined case on both PostgreSQL 16 (21.908 seconds) and 17 (28.819 seconds)
with zero skips/failures/errors. Its actual shared-image run-mode widget prototype
passes in 16.863 seconds. Two separate nonroot, read-only, CPU/memory/PID-bounded
containers require authentication, exchange actual WebSocket frames and maintain
independent widget values without an editor. No owned container remains, and the
token is absent from backend logs. The [controlled prototype receipt](evidence/research/rex008-preparation-2026-12-27/run-mode-prototype.json)
records the exact image/source/lock. This is an API/isolation prototype, not an
implemented individually authenticated shared dashboard gateway. It is skipped
on the local macOS host.

GCP inventory, renewed AWS STS and Azure ARM access were checked read-only.
Browser login alone initially left CLI sessions expired; the correct CLI flows
were completed without weakening Azure security defaults. Original AWS hosts
remain stopped. No new paid cloud resource, production migration, accepted image
change or frozen-pilot mutation was performed.

## Blocking exit gates

REX-008 explicitly depends on REX-009 despite its later number. The exact-image run-mode prototype passes. DASH-001 still needs
accepted audience/data identity, group authority and numeric operating budgets. DASH-002–005 need the actual immutable publisher,
shared gateway/group revocation, governed app data and release/recovery service.
DASH-006 requires five real working-day observations and accountable acceptance.
There are no dashboard pilot observations at this checkpoint. The separate
JPR-030 editor pilot cannot supply them.

Expanded native GCP, AWS and Azure journeys, managed accelerators, AWS baked
AMI/EFS multi-host allow/deny/alarm/restore, equivalent provider operations,
MLflow/run/result linkage after replacement and real source/model approvals
remain open. Local/CI component evidence and authenticated account inventories
cannot substitute for these gates. No missing measurement, pilot day or approval
is inferred. PR #154's collaboration prerequisite still requires human merge.

The task-owned local PostgreSQL fixture was removed after confirming zero test
connections. Both pre-existing PostgreSQL containers remain running and healthy.
The initial evidence head is `de11763400ce29f42ce48b4add8de9cd38860151`;
CI built PR merge revision `1e170e1106017843379d14c124e671d30457c2de`.
Later documentation-only updates preserve the recorded source hashes. Current-head
CI and human review remain required before merging this engineering preparation.
