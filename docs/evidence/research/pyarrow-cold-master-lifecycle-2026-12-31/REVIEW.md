# SSH master/proxy lifecycle correction — December31 UTC

**Local defect reproduced and exact candidate validated; no new GCP lease/start.**
The [approved GCP attempt](../pyarrow-cold-root-layout-retry-2026-12-31/ACTUAL-RESULT.md)
completed the corrected root probe and all three reviewed read-only inventories,
then stopped before its first copy-write command because its owned socket was gone.
That failure, consumed start and independent cleanup remain unchanged.

## Measured mechanism

The existing launcher runs SSH with `-f`, allowing the master to background after
authentication. Its proxy is created before that fork and inherits the launcher's
process session. A detached master alone therefore does not ensure its proxy
survives the tool-parent boundary.

A real loopback OpenSSH server/proxy comparison crossed that actual boundary:

| Launcher | Before tool parent exits | After tool parent exits |
| --- | --- | --- |
| Frozen inherited-session launcher | Authenticated; command passes | Socket absent; log ends remote-host close / Broken pipe |
| Candidate isolated launch session | Authenticated; command passes | Socket present; second command passes over the same connection |

The fixture records two connections/authenticated sessions total, one per case,
and no new authentication after the boundary. Closing the candidate removes its
socket; a later command refuses fallback. [Exact proof and launcher hashes](LOCAL-PROXY-LIFECYCLE-PROOF.json).
The final tested candidate is byte-identical to the published file.

The local mechanism reproduces the earlier GCP signature. It does **not** prove
the historical GCP proxy/server exit cause: that exit was not directly observed.
SSH's remote-close wording alone does not distinguish an upstream close from a
terminated local proxy. No historical diagnostic is reconstructed.

## Scoped correction and validation

[Candidate launcher](candidate_native_entry.py) adds `start_new_session=True` to
the initial SSH Popen. A timed-out launch kills that positively owned process
group, then waits and retains its failed one-use receipt. Strict explicit-key
pinning, OS Login policy, no SDK SSH mutation, exact one-authentication intent,
readiness/identity checks, native mux-only commands and fallback refusal remain.
No keepalive or provider lifetime is extended.

[122 controls/tests and Ruff pass](VALIDATION.json), including an owned-group
launch-timeout check and duplicate-execution refusal. The exact final candidate
passes the actual tool-boundary SSH comparison. These are local/operator results;
PR173 source and its50-check-passing head remain unchanged. The earlier frozen
lease assets and SHA256SUMS are unchanged. Initial local setup/channel fixture
failures are retained privately and are not counted as passing evidence.

The [fixture source](ssh_lifecycle_fixture.py) runs only loopback SSH plus `nc`,
using ephemeral fixture keys, with a120-second server bound and no host SSH setting
changes. It was executed in private working copies alongside the preceding frozen
support modules and original native_entry.py; setup derives the candidate, and a
separate check crosses the real tool boundary. The changed test file similarly
imports the staged candidate as native_entry. This package is review evidence,
not an authorized execution plan. Raw paths, keys and logs remain private. All
fixture listeners, masters and task control directories are cleaned.

## Next gated work

Prepare a fresh exact-bound resource/cost lease with this corrected launcher,
full client-command/stop margins, current quote/quota/source checks and fresh
unregistered task identities. The prior start is consumed; USD8 remains the
approved cumulative cap, withUSD7.9511392850 worst cases retained. No additional
start, cap increase or replacement authority is inferred.

A later approved phase still must repeat fresh all-role inventory review and run
native mask/apply, systemd readback, exact inert restore/preimage comparison and
final inhibition. The real forward-only cloud adapter/independent supervisor,
original offline repair/activation review and protected production approval remain
separate. Production stays stopped, the security finding OPEN, and the original
2027-01-02T01:19:15Z deadline is unchanged. No merge, deployment, production or
full DASH-006 acceptance is requested. Use the existing production-template
[verification boundaries](../pyarrow-cold-root-layout-retry-2026-12-31/VERIFICATION.md).
