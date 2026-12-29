# Prepared Chrome-only GCP retry: one new start requires approval

Completed outcome: the one approved start is consumed. Chrome bootstrap/TLS/
publication pass, then initial viewers fail with a Bob-context500 observed before
timeout. The server cause is unconfirmed; full qualification fails. Cleanup is
independently verified and usage8071/9000s. See the [completed result](
../dash006-chrome-gcp-result-2026-12-29/REVIEW.md). No approved start remains.
The preparation/approval recording below is historical.

Owner update: the owner explicitly approved this exact one-start plan. The
manifest-bound receipt is recorded; caps remain9000s/USD2.35. Execution still
requires the frozen exact-head CI/source/VM preflight. No automatic retry or
merge is authorized. The preparation status below records the pre-approval state.

Status: **ready for review; no receipt, claim, run or start exists**.
Subject PR160 `4e099c1d1b7a6d2f06b686be180afa36b0a27664` remains draft/open/unmerged and all50
exact-head checks pass. The [preceding result](../dash006-five-module-gcp-result-2026-12-29/REVIEW.md)
qualifies native default Firefox on all five exact runtime modules; Chrome stops
before launch at a confirmed task HOME creation collision. That start is consumed.

## Fixed and verified prerequisite

The corrected [helper](mac_profile_trust.py) accepts the coordinator-created HOME
only when lstat confirms a current-user directory with mode0700. Symlink/file/
foreign-owner/public-mode cases reject before launch; a pre-existing profile still
rejects. Original helper:1 pass/5 failures; corrected helper:6 passes. CA pin,
normal TLS, sandbox and original complete browser journey remain unchanged.

The [actual native Chrome control](LOCAL-CHROME-CONTROL.json) calls the corrected
production helper with the HOME already present and a local fixture CA substituted
only in memory. Normal TLS200 passes on all three origins in two independent
contexts; cookies remain separate. A fresh profile rejects the CA; a separate
same-CA leaf outside the approved DNS suffix rejects. Browsers/listeners and all
temporary keys/CA/config/HOME/profiles are removed. The original failed controls
are retained: DNS constraints apply to suffix descendants; a leaf mixing an
outside SAN is rejected even when visiting an allowed hostname. The final separate
SNI leaves isolate the negative case. The GCP CONNECT relay still permits exactly
three configured origins. Local controls supply prerequisite evidence, not a GCP
Chrome qualification or a change to the production CA pin.

The [complete harness suite](harness-test-result.txt) passes267 tests and2 subtests
in9.36s, with changed helpers/tests Ruff passing. Both synthetic browser journeys
exercise real persistent observer subprocesses and stop at the first failed gate.
The BrowserProbe bytes remain unchanged. The retained Firefox execution/report/
loaded-module proof and cleanup are hash-bound and fail closed under source, PID,
module, hash, timing, observer, path and cleanup corruption. All five runtime
module bytes are identical to the complete Firefox run and PR160.

## Requested lease, unchanged time and money caps

| Bound | Concrete request |
|---|---|
| Additional starts |**One**, Chrome only; ten previously consumed, eleven maximum total|
| Provider hard stop |**1000 seconds**, same retained VM, provider STOP|
| Test stop / independent stop-readback reserve |880 /120 seconds|
| Complete Chrome window |400-second child;420-second command;120-second post-case reserve|
| Launch guards |At least720s before case preparation and540s before browser launch; no clipping|
| Prior usage / worst reservation |7676 +1000 +120 = **8796 seconds**|
| Aggregate ceiling / spare headroom |**9000 seconds unchanged**;204 seconds remain unreserved|
| Total incremental client-plan cap |**USD2.35 unchanged**; no cap increase|
| Retained quote model |USD2.31300124000 at full ceiling; model, not an invoice|

The [lease details](resource-lease-review.json) retain the previously checked
Compute/IPv4 rates and conservative fixed/contingency allowances. OriginalUSD11
GCP/USD25 combined/USD5 cleanup allocations remain. No new VM/disk/IAM/firewall,
GCP billing upgrade, Team setting or paid CI rerun is included. The earlier
one-start authorization cannot authorize this additional start. Approval must be
recorded against this exact frozen manifest before any claim or cloud mutation.

## Execution and stop conditions

Recheck all50 exact-head CI, source bytes, all frozen files, stopped VM identity
and last-start/last-stop timestamps, retained Firefox pass/cleanup and available
budget. Run native actual Chrome159.0.8154.113 on macOS15.1 ARM64, normal private
TLS over the existing authenticated IAP loopback relay, full original login/
publication/viewer/widget/reconnect/update/rollback/denial/group/source observer/
unpublish/idempotence journey. Prove all five loaded module hashes and the same
live controller PID before and after. Stop on the first required failure; no
partial-window qualification, automatic retry or original assertion relaxation.

Cleanup closes browsers/observer/relay/socket, removes task HOME/profile/CA/config,
owned resources/override/operation directory, unpublishes and verifies zero live
sessions, stops/independently reads back the VM and restores1800s STOP/no automatic
restart. No private backup contents are read. Safari automation stays Disabled;
Windows held. Full matrix, merge review and explicit owner acceptance remain open.
**No automatic retry, merge, rollout, waiver or full owner acceptance is included.**

Manifest SHA256: **`1fe4f498c6cf234aa331c1c705a08f5b882476f9b369e58cdd544143d067569c`** ([manifest](candidate-manifest.json)).
Archive SHA256: **`775c700afb3e2f9a632c091704ac78610efb332a403535f224e95bb5a20cdebb`** ([source](prepared-qualification-source.tar.gz)).
The archive contains55 frozen files plus manifest, with no owner receipt, claim,
execution/profile/config, raw private log, credentials or backup. See
[verification](VERIFICATION.md), [freeze](freeze.json) and [review fields](REVIEW.json).
