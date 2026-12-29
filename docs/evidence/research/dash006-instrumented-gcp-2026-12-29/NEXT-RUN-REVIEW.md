# Prepared denial/authorization correction: one additional start required

The owner-approved1,200-second instrumented attempt has finished. It uses325
conservative seconds and stops after update commits, when an old-route denial
request times out before reopening. Chrome, rollback and revocation are not reached.
No POST500 occurs because the run never reaches that POST. The earlier500 remains
unresolved. All cleanup/stop/original-scheduling receipts pass. Aggregate use is
3719 of the owner-approved4800 seconds, leaving1081. The previous one-start
approval has been consumed; this next run is not authorized merely by time remaining.

Confirmed harness corrections: a single three-second request timeout must not
abort the original five-second observation early, and403 arriving after the
absolute deadline cannot pass. The new helper retries only request timeouts
within that same budget, records statuses/timings/timeouts, and propagates TLS
errors. The GCP update/rollback check now matches the maintained CI contract:
the same current sessions must be nativeHTTP200 before activation and exact403
afterward; only then may403/503 establish old-route unavailability. A503 never
substitutes for authorization denial. One five-second deadline covers both
viewers' native denial and old routes after activation. Group/source revocation
still requires exact403 plus actual native session removal within five seconds.

A bounded read-only provider control returns only the two validated current
synthetic session IDs into Linux client memory through the existing provider-local
socket. Native200-before proves the correct sessions/identities are being tested.
No arbitrary account, SQL or session selector is accepted. IDs, authorization
bodies, credentials and cookies are never copied into evidence; only actor labels,
HTTP statuses, timing and counts are retained. Controller/runtime bytes are unchanged.

Proposed: one further start of the same VM, provider STOP at900 seconds, tests
stop at800 seconds. Firefox first, Chrome only if350 test seconds remain. Including
120 seconds reserved for stop/readback gives3719+900+120=4739 seconds, below4800.
No time or cost ceiling increase is requested. USD2 remains the entire incremental
allocation, not an additional allowance. The previously reviewed full4800-second
cost model remains USD1.6186006613 using the retained quote, not a fresh price or
invoice. USD11 GCP, USD25 combined and USD5 cleanup reserve stay unchanged.

All59 local focused checks and two subtests pass; Ruff passes. Missing, mismatched
or declined additional-start approval stops preflight before CI/cloud access or
a start reservation. Preflight still requires the exact candidate controller
`7bdae9e3ac9db59d4cd74c66d4d04287ed3b73da`, all50 PR checks, stopped VM/original
disk/scheduling, previous verified cleanup, source/manifest hashes and one start.
The manifest is archived with reviewed sources. The earlier41-test preparation is
retained under preexecution-v1 and never executes on GCP. No new start is reserved.

The executable bundle is
`/Users/josh/jarvis-dash006-client-qualification-2026-12-28/denial-deadline-correction`.
Its owner-additional-start receipt is absent. It retains the exception observer
and original failures, stops on any unresolved failure, and always cleans up.
This does not fix or clear the prior intermittentHTTP500, approve merging,
qualify macOS/private-GCP browsers, change Windows' hold, enable Safari automation,
or grant full owner acceptance.
