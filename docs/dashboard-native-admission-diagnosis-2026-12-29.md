# Dashboard reopening: native admission HTTP500 reproduced and corrected

The approved900-second GCP retry reaches rollback and reproduces the managed
OpenPOST500. A sanitized exception trace now establishes the cause: native
`workspaces.store.Registry.claim` raises its concurrency-quota WorkspaceError,
which propagates through the supervised spawn and is reraised by the dashboard
handler. The cold-start capacity precheck is a different limit and does not
classify this native concurrency failure. No quota bypass is appropriate.

Exact tested controller: `7bdae9e3ac9db59d4cd74c66d4d04287ed3b73da`; frozen
applicationd50690b/core image04c72cf1. The retained native store bytes match both
subjects. The source predicate rejects either an existing claim for the same
account or a full native session pool. The trace does not distinguish those two
branches; no unobserved account/count/policy value is inferred.

## Observed browser boundary

Operation `ab7fb86b280744f7b51b200838cebc3e` uses default-profile Firefox146.0.1
with normal TLS and no network-change override. Both updated viewers reopen in
29.809/31.667s. Before each update/rollback, both old sessions are nativeHTTP200;
after activation both are403, with independently denied old routes within0.15s.
Alice's rollback GET200 renders Open, then POST500 arrives in1.389s. The captured
exception ends at native store line141. The browser stops rather than waiting
for an editor/slider on a failed POST. Chrome and live revocation are not reached.
The first failures and earlier successful boundaries remain separate.

## Corrected behavior and invariants

Native admission retains the identical same-account/full-pool predicate and
project lock, but reports a typed concurrency error identifying the busy scope
without exposing an account or session ID. The dashboard POST checks fresh native
claims even when its local Hub spawner already reports stopped. A stale claim is
allowed to finish cleanup inside the original cold-readiness deadline; a current,
foreign or ambiguous replacement is rejected. It rechecks grants and local
spawner/session generation after asynchronous reads. A same-account claim race
returns to that same bounded loop; a global quota rejection returns429. Other
native startup failures return503. No cold deadline is reset, quota is raised,
current viewer is replaced, or authority/TLS/CSP check is bypassed.

A separate local control reproduces a reconciliation snapshot race: while cleanup
of Bob yields, Alice starts a new current viewer; the old callback then stops it
using its earlier native snapshot. Four regression cases fail against the tested
controller. The correction captures each spawner/session generation with its
native snapshot and skips a generation changed during another cleanup. Unchanged
revoked viewers are still stopped; changed but revoked sessions are checked on
the next tick. This separate race is not claimed as the direct cause of the500.
The same standalone control stops the new viewer before correction and preserves
it afterward. SQL/request authorization remains fresh throughout.

## Verification and release boundary

All216 local dashboard/workspace/collaboration cases pass;70 native SQL/browser
fixtures skip on this Mac. All44 focused reopening cases pass. Ruff passes and
`mypy jobs ctl` passes146 source files. Coverage includes native-claim cleanup,
original deadline, revocation while waiting, current/foreign/missing bindings,
concurrent start/stop during reads, native busy-scope classification,429/503
responses and real reconciliation callback ordering. The existing slow-spawn
fixture now waits for an explicit spawn event and supplies native state; its
supervised-future and fresh-grant assertions remain. PostgreSQL16/17 jobs already
include the reopening file, and the native registry quota test asserts the typed
same-account rejection with real SQL.

Four runtime modules now differ: dashboard Hub, workspace Hub, workspace models
and workspace native store. This is a new controller candidate. Fresh CI and
an exact four-module GCP subject are required; earlier two-module results cannot
qualify it. The corrected controller has not executed on GCP and merge remains
on hold. A source manifest and reviewed archive bind all four modules and tests.

The completed retry consumes399 conservative seconds; aggregate use is4118 of
the approved4800 seconds. Cleanup verifies service unpublished, zero live sessions
and owned viewer/client resources, overlay/task images/directories removed, VM
TERMINATED and original1800s STOP scheduling restored. The USD2 incremental cap,
USD11 GCP cap, USD25 combined cap and USD5 cleanup reserve remain unchanged.
No further start or budget extension is granted by this correction. Private
backup contents, raw logs, live credentials and actual session IDs are excluded.

Native macOS Chrome's [local normal-TLS prerequisite](https://github.com/qtrpartners/jarvis/blob/69451041192c666c73355830921e41a874236bcb/docs/evidence/research/dash006-instrumented-gcp-2026-12-29/macos-chrome-normal-tls-control.json)
passes separately. Its complete private-GCP journey and native Firefox/Safari cells
remain open. Safari automation remains Disabled, Windows remains held, and full
owner acceptance has not been requested or granted.

[Controlled GCP trace, baseline/corrected controls, source bindings and cleanup](
evidence/research/dash006-native-admission-2026-12-29/README.md) retain exact evidence.
The [earlier reopening history](dashboard-viewer-reopening-diagnosis-2026-12-29.md)
is preserved; this finding explains the newly reproduced500 rather than erasing
any earlier failure or claiming all historical500s had the same cause.
