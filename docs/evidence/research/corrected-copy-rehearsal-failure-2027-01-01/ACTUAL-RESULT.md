# Corrected compact-create phase: failed helper prerequisite

The owner approved frozen plan
`b3bee8ed2fa0241d9ca91659d243d7840fb324b33e2121a5a4ce93cf09f4d688`.
Its one phase began January 1 at 19:44:26 UTC. The phase is consumed; forward work
stopped and no retry or new resource start is authorized by that approval.

Both compact VM creates succeeded with HTTP 200 and exact acknowledged provider
operations, followed by RUNNING/private/clean-boot readbacks. The helper request
was 107,210 bytes and returned after 80.9924 seconds. This is successful native
evidence for those two compact creates, not a measured payload-size threshold or
a discovered resolution of the earlier provider RPC deadline.

The helper then failed before readiness: the pinned Docker CE 29.10.2 package
declared `nftables` as a dependency, but the prerequisite installation omitted it.
The guest's `dpkg -i` exited 1, and no helper readiness was published. Serial
evidence established the actual dependency failure. No copied disks, SSH key
registration, native authentication, control/feed/notebook activation or probe
execution occurred. The independent watcher booted but was never given a scope;
its existence is not a successful containment qualification.

Both new VMs and their auto-delete boots were removed. Exact delete operations
completed DONE/error-free. All five added grants were removed before deleting
the three keyless accounts. The unused job and empty state bucket were deleted;
the five custom roles remain inactive in provider retention. A watcher-account
delete initially had a stale readback; subsequent GETs reconciled absence without
replaying DELETE. The task key was never registered; its local private/public
files were removed. Existing accounts, grants, keys and repair artifacts remain.

Cleanup review also found a defect in the frozen audit wrapper: it required the
temporary public-key asset after mandatory key removal. The failure was actually
reproduced and retained. The frozen wrapper remains unqualified. Supplemental
read-only observations used the unchanged frozen `observe` function and exact
operation reader, with all inputs verified before key removal and the retained
public-key identity/required absence checked separately. Ten complete samples,
at least 60 seconds apart, verified scope-specific absence and all four exact
Compute operations DONE/error-free through 20:14:21 UTC, before the original
21:44:26 cleanup deadline. The supplemental monitor stopped. No gap occurred.

The [result](ACTUAL-RESULT.json) and [sample hashes](CLEANUP-SAMPLE-HASHES.json)
bind the safe aggregates. Raw serial logs, IAM, private configuration and provider
captures remain in the private local evidence directory. Supplemental cleanup
does not qualify the failed wrapper or the application rehearsal. Two earlier
unacknowledged request outcomes remain unresolved; no complete estate-wide
cleanup certainty is claimed.

All 50 source checks passed before admission, with one retained collaboration
snapshot HTTP 409 failure followed by one successful unchanged-code replay. Its
cause remains unresolved. The code and tests for that journey were unchanged.

The USD 5 phase reservation remains retained: prior worst reservations plus this
phase are USD 31.7938798050 under the approved USD 32 ceiling. This is not an
actual bill or reclaimed-credit calculation. Original production hosts remain
stopped/protected/unchanged with idle batch. The critical finding, original-host
repair/application qualification, production approval, patched client matrix and
DASH-006 acceptance remain open.

The [follow-up prerequisite and audit correction](../../../rehearsal-prerequisites-2027-01-01.md)
is prepared separately. It cannot reuse this consumed phase.
