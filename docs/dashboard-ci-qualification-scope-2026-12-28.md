# Proposed dashboard CI qualification scope

Owner amendment — December 28: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
Their observation/review schedules and pilot-dependent handoff watcher are cancelled.
Technical gates, retention and normal owner acceptance remain. References below
to the frozen schedule/day count describe the historical checkpoint and are superseded.


Status: proposed release-check scope change requiring explicit human review before
integration or use to clear the pilot gate. No runtime/image, security policy,
query timeout, revocation bound or two-second capacity target changes.

Main `d109dbb` retains a real failed shared-runner load result: 2.543967 seconds
against two seconds, workflow 52322077847. The approved fixed GCP host has
16 vCPU/64 GiB and passes five native batches at 1.367–1.411 seconds and five
private-TLS batches at 1.349–1.384 seconds. These observations do not erase the
four-core CI failure or establish universal performance.

The proposal keeps all ten actual viewer logins, all five batches/50 queries,
authorization/audit timing correlation, eleventh-viewer denial, current-grant
revocation preserving nine/eight peers, active unpublish and zero cleanup in the
shared-runner job. It labels that job's artifact `scope: functional` and
`performance_qualified: false`, even when measured latency happens to pass. Actual
latencies remain in the original reports. This changes the interpretation of the
required CI check and therefore needs owner approval; a green functional check
must not be cited as capacity acceptance.

Native qualification defaults to `capacity`: at least 16 visible/affinity CPUs
and 60 GiB usable host memory, all five p95 batches at or below two seconds,
complete 50-query/timing evidence. Only then is `performance_qualified: true`.
The usable-memory floor allows OS overhead on the approved nominal 64 GiB host;
it does not approve another provider or deployment. Physical host identity,
registry custody, TLS, recovery and actual pilot observations remain separate
deployment gates. Every pilot window must still enforce the original two-second
capacity target directly on the approved host.

Validation: 16 focused tests pass, including a fast undersized host, slow fifth
batch, missing viewer/query/batch/proxy evidence, functional false claims and
unknown scope. Ruff passes. New native CI must pass on this exact PR head before
integration; the existing main failure remains recorded.

## Native notebook kernel handshake correction

Main's initial and one retry both fail before sending user code, at different
new-kernel startup points. The harness required shell and IOPub messages to carry
the same metadata-probe ID. The installed maintained `jupyter_client` instead
checks a kernel-info shell response and IOPub connectivity independently; startup
IOPub status may have no probe parent. This proposal follows that channel model
on the same authenticated, kernel-specific WebSocket: shell replies must match
one of this connection's safe metadata probes, and IOPub activity must actually
be received. Neither alone establishes readiness. The original 45-second budget,
single user-code submission, correlated result/completion checks and kernel
cleanup remain unchanged. Failure diagnostics add only probe count and two
channel flags. Nine channel-order/negative tests pass. Native CI is still needed
to establish whether this resolves the observed failures; no passing rerun or
root-cause packet capture is claimed in advance.
