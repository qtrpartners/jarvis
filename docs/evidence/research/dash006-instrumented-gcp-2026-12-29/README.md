# Owner-approved instrumented run: qualification remains blocked

[Current results and next decision](../../../dashboard-candidate-qualification-2026-12-29.md)
separate this run from earlier reopening/HTTP500 evidence.

The owner explicitly approves one1200s instrumented attempt and aggregate ceiling
4800s, keeping USD2 unchanged. Its exact approval/manifest binding is retained.
The attempt uses325s. Firefox's update commits, then old-route denial requests
raise TimeoutError before any reopening; actual denial response status is not
recorded and remains unknown. Chrome is not attempted. The prior intermittent
POST500 is not reached or cleared. Cleanup and final stopped/original-schedule
readbacks pass; aggregate use is3719s. No complete GCP client is qualified.

A separate native macOS Chrome control proves normal certificate validation with
CA trust confined to a disposable profile: untrusted CA rejected, valid chain/
hostname accepted in two independent contexts, wrong hostname rejected, cookies
isolated, sandbox explicitly enabled; all private keys/profiles/listeners removed.
It is a local prerequisite, not private-GCP qualification. The first local control
and its source are retained separately; the sandbox-explicit control is primary.

`next-run-*` and `NEXT-RUN-REVIEW.md` bind the unexecuted correction and59 passing
checks/two subtests. It independently proves native200-before/403-after and then
old-route403/503 within one five-second deadline;503 never substitutes for native
denial. Per-request timeouts may use the remaining original budget, and late403
cannot pass. Synthetic session IDs stay in provider/client memory, never evidence.
No controller bytes, TLS/CSP or numeric gates change. The earlier41-test preparation
is retained as preexecution-v1 and never runs on GCP.

One proposed900s additional start plus120s reserve would total4739/4800s, with no
time or cost ceiling increase. Its distinct additional-start approval receipt is
absent; preflight blocks before CI/cloud operations or a start reservation. The
previous one-start approval is consumed. No merge or full owner acceptance is
requested. Windows remains held; Safari automation remains Disabled.

Only controlled outcomes, metadata and reviewed source are included. No actual
session IDs, credentials, profiles, private keys, SQL data, query rows, raw logs or
backup contents are copied here. `provenance.json` binds every retained file.
