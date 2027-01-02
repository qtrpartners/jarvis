# TEAM-003: approved bounded kernel execution

Status: implemented and locally verified 2027-01-02, after editing PR #206;
source review, current hosted CI and deployed qualification remain.
Implementation owner: Codex for Josh; named platform/security/data/operations
owners retain source/deployed acceptance. Staging details remain pending.

## Selected reference and invariant

Retain Codex CLI 0.180.0 and add adapter contract 1.2.0. The first execution scope
is one explicitly designated kernel UUID in the current authorized **dedicated
synthetic workspace**. A protected owner policy must attest that stopping this
workspace on unconfirmed cancellation cannot interrupt unrelated work. There is
no shared-interpreter-state or arbitrary-kernel claim.

A retained proposal includes exact source/checkpoint digest, path/cell, kernel,
code and bounded duration. Human approval covers its full digest. Recheck current
native grant/project/evidence authority and actual source before sending the exact
approved code. Every apply claims its operation once. Return bounded execution
identity/status/output digest only, never output data, credentials or exception
text. Keep real research/model access disabled. Do not inherit controller secrets.

Use a fixed isolated root-owned worker module as the workspace's approved UID.
Validate the actual container labels/image/user/resource boundaries and private
kernel connection file. Refresh native authority while waiting. Interrupt on
expiry/revocation/time/output bounds; if cancellation is unconfirmed, stop only
that exact dedicated owned workspace. Unknown outcomes never replay execution.

## Rubric and budget

Prove retained human approval and exact code/source; wrong/revoked scopes and
foreign sessions/containers/kernels; native concurrent claim and uncertain retry;
actual unprivileged Jupyter execution, interrupt/cleanup, duration/output bounds,
current permissions during execution, metadata-only receipts and no secret/output
logging; CLI/MCP/package contract; owner migration, old-client compatibility and
retention/recovery. No paid/model/cloud calls or real research. Local fixture
budget starts with two labelled 512 MB databases and one 2 GB Linux controller
fixture. After the four actual UID-worker cases passed, reassessment replaces the
idle Linux fixture with a 1 GB trusted Linux driver and one 2 GB dedicated Docker
workspace, increasing the declared fixture allocation to four containers/4 GB.
Only the root Linux driver receives the explicit local Docker socket; neither
agent nor workspace receives it. The fixed controller transport and admission are
tested against real native SQL and Docker framing. No ambient Docker endpoint is
accepted by production code. The driver is unprivileged at the container level;
it does not require the old ext4 fixture's privileged mount capability.
Reassess after three evidence-changing passes; stop on privilege expansion,
foreign-resource mutation, unbounded execution or unresolved cleanup.

## Local evidence and reassessment

- PostgreSQL 16 and 17 native/project/client suites with the built wheel: each **115 passed,
  16 explicit platform/fixture cases skipped**. Exact human approval, native
  claim-once behavior, wrong code/kernel/source, current revocation, retained
  unknown outcomes, stopped-session human resolution and old policy wire shapes
  are covered. Real CLI/stdio tools prepare and submit stable execution intents;
  agents receive no human approval/recovery tool.
- Actual isolated unprivileged Linux Jupyter worker: **four passed** for normal
  execution, time bound, output bound and changed source. Raw output canaries
  remain absent from its receipt and stderr.
- Actual root Linux controller plus Docker/Jupyter/native SQL: **four passed**
  for approved execution, changed source, lost response after execution and
  revocation during execution. The real fixed Docker exec transport, approved UID,
  retained receipts, exact owned container removal and stopped-session resolution
  run without a simulated kernel or cleanup implementation. The synthetic test
  bootstrap supplies a dedicated kernel instead of a deployed Hub login.
- The real runtime boundary caught an inaccessible private `/app` path. The
  fixed standalone helper is now explicitly installed root-owned at the public
  libexec path; controller source directory permissions remain private. The
  fixture uses the same path and actual runtime profile, approved before native
  immutable user provisioning. No kernel connection key is returned to clients.
- Ruff, workflow YAML and mypy over **201 source files** passed. API **1.9.0**
  and adapter **1.2.0** publish execution and explicit human-only resolution.

Reassessment kept existing native grants, retention, operation journal and
workspace cleanup authority. It replaced a host-only transport probe with a real
root Linux driver and the declared four-container/4 GB budget. No model, cloud or
GitHub effect was used. Every kernel specimen was removed in test finalization;
the driver/databases still require cleanup at task completion. These tests do
not qualify deployed authentication/proxy behavior or full environment restore.

Hosted follow-up: the standalone UID test cannot execute a Python installed below
the CI runner's private home. Keep that directory private and run the same
time/output-bound cases inside the immutable runtime Docker fixture instead.
The editing job retains its actual ext4 tests; kernel execution, cancellation and
output suppression use the dedicated runtime job. No assertion or bound is
relaxed, and the private host Python path is never made public.
The expanded real-runtime regression passed **six cases** locally, including
time/output cancellation alongside approval, source conflict, lost response and
revocation. Hosted checks must rerun on this head before source merge.
