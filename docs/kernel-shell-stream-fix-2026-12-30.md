# Kernel shell-stream baseline correction

PR #160 was owner-approved at `61e4f5f46587884e3a45dba49d29f71e0f660ded`
and merged as `d77b270b7829d8277f42172bfb3e7ba072a75ceb`. Its 50 PR
checks passed. Merged-main CI completed with 49 passing checks and one failing
[native notebook job](https://github.com/qtrpartners/jarvis/actions/runs/52852115894/job/163612108226).
The earlier single-reconnection fixture correction was insufficient: both initial
and replacement shell paths could stall before user code was sent.

## Diagnosis and correction

The affected lock resolves ipykernel 7.3.0. Local Linux diagnostics reproduced a
shell channel that stopped dispatching requests while control replies continued.
The stalled route had zero ROUTER/main-dispatch/kernel-info-handler receives;
healthy-route calibration recorded one at each stage. The Jupyter bridge had
the expected endpoint, identity and registered IOLoop handler, with no queued
outgoing messages. Opening a fresh connection released eleven queued replies
on the earlier route. The server used 28 descriptors against a 1,048,576 limit.
Explicit bridge flushes and request-header changes did not recover the stall.

This mechanism matches [upstream issue #1554](https://github.com/ipython/ipykernel/issues/1554):
raw shell reply sends can consume the edge-triggered wake-up without refreshing
the stream's event state. [Upstream PR #1529](https://github.com/ipython/ipykernel/pull/1529)
sends replies through the ZMQStream and was included in
[ipykernel 7.4.0](https://github.com/ipython/ipykernel/releases/tag/v7.4.0).

Require `ipykernel>=7.4.0,<8` in the shared runtime extra and resolve 7.4.0 in
the frozen lock. All 477 package names remain present; ipykernel is the only
package whose resolved version changes. Its upstream dependency metadata drops
its direct psutil requirement; psutil remains in the lock through other packages.
Airflow 3.4 and PyArrow 26.0.1 retain their existing versions. The release's
Python minimum 3.11 is compatible with this project's Python 3.12 baseline.

Every provider/profile image smoke now checks the installed kernel distribution
and imported module agree and meet the supported version range. This catches an
old installed wheel even when the source lock is correct. Native authenticated
notebook/collaboration checks remain the functional execution gates. No new
retry or user-code replay is added.

## Validation and limits

[Local evidence](evidence/research/kernel-shell-stream-2026-12-30/local-provenance.json)
records the isolated Linux ARM64 comparison. The original client, with no
reconnection fallback, encountered one natural failure in 299 connections on
7.3.0. With the official SHA-256-verified 7.4.0 wheel overlaid on the same cached
component image, the unmodified kernel passed 1,500 connections in 158.499
seconds, with zero transport recovery events. Each connection performed metadata
readiness followed by one synthetic print execution. Temporary kernels were
deleted, the server stopped, and zero task containers remained. Authentication
and XSRF controls stayed enabled. No cloud resource was started.

The installed-wheel guard rejected cached 7.3.0 and accepted the official 7.4.0
overlay. All 25 existing readiness, transport and diagnostic controls passed;
Ruff, shell syntax, whitespace and offline lock consistency checks passed.
These observations support the upstream correction; they do not prove absence
of all intermittent failures or qualify a complete rebuilt image. Exact-head
CI and fresh image/client qualification remain required.

The separate earlier collaboration restore HTTP 409 did not recur in the
passing PR checks. Its cause remains unresolved; this dependency correction
does not claim to fix it. Existing failure-stage diagnostics remain in place.

## Approval boundary

This is a new source candidate and needs its own exact-commit owner merge
approval after required CI. PR #160's approval does not cover it. The frozen
Airflow 3.3.2 production-maintenance image is a separate candidate and remains
unchanged. No publication, deployment, paid runner activation, GCP/client start,
budget increase, evidence waiver or full DASH-006 acceptance is granted here.
Production PyArrow exposure and its recorded remediation deadlines remain open.
