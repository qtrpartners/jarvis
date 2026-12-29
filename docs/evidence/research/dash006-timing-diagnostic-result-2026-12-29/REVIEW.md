# DASH-006 server cleanup and control latency: measured diagnostic

Status: **approved one-start diagnostic completed; cleanup verified**. Reviewed
2026-12-29T14:31:02.707397+00:00. Implementation/review: Codex. Accountable research/security/data/operations
owner: Joshua Myers. PR160 remains draft/unmerged at `dc6188a`; all 50 current-head
checks pass. Full native Firefox qualification and owner acceptance remain open.

## Measured result

The [frozen preparation](../dash006-timing-diagnostic-2026-12-29/REVIEW.md) received
explicit owner approval for one 500-second diagnostic start. Operation `f0033350cf434065bf0d5935e33bd152`
completed that single start. Native macOS 15.1 arm64 Firefox 146.0.1 uses normal
private TLS/CSP and a task-only CA/profile, without a network.notify.changed
override. Two independently authenticated viewers have independent widget state
and native authorization 200 before the single original group-revoke action.

| Component | Measured interval |
|---|---|
| Observer import, before timed dispatch | 0.724031s server elapsed |
| Observer readiness, before timed dispatch | 1.000415s client elapsed |
| First post-transaction-context commit acknowledgement | 0.047135s from server request receipt |
| Original mutation control return | 0.048200s from server request receipt |
| Commit frame received | 0.077877s from client dispatch |
| First zero-Bob / one-Alice query | Server query brackets 1.419542–1.490337s from server request receipt |
| First zero-Bob query completed after commit acknowledgement | 1.443202s |
| Expected native peer-state frame received | 1.519529s from client dispatch |
| Denied revoked route received | HTTP 403 at 0.243298s from client dispatch |
| Additional native authorization check | HTTP 403 at 0.230338s from client dispatch |

The route and exact Alice1/Bob0/total1 native-state receipt both meet the unchanged
five-second diagnostic observation gate. The allowed peer remains present. Nine
bounded native count samples are retained, with no post-deadline frame used.
See [complete structured frames](diagnostic-run/diagnostic-controlled-result.json)
and [component analysis](component-timing-analysis.json).

The server acknowledgement follows the original owner transaction context exit;
it is an upper bound on commit, not the exact database commit instant. Count-query
timestamps bracket a snapshot, not the instant of process exit or row deletion.
Server/client intervals have separate monotonic origins; no absolute clock values
are subtracted and no clock synchronization is assumed. The first clean frame's
client/server elapsed-interval difference is 0.029192s; commit receipt minus server
control-return interval is 0.029677s. These include transport, dispatch and client
scheduling/measurement effects and are not pure network latency.

## What this establishes

This fresh window separates pre-clock interpreter/import setup, server mutation,
native count-query observations and client delivery. It observes normal cleanup
well inside five seconds. Import alone costs 0.724s; each persistent in-process
count query takes approximately 66–79ms. The prior per-command control path took
about 1.1s per call and could not deliver its next retained observation by the
five-second deadline. Moving setup outside the mutation clock and keeping one
bounded observer makes that overhead separately visible.

The [historical failed run](../dash006-native-result-2026-12-29/REVIEW.md) remains
failed. Its actual server cleanup instant is still unknown. Added observation load,
different warm control timing and run variability mean this diagnostic cannot
prove the earlier timeout was exclusively control overhead, exclude an intermittent
server delay or supply a full-journey pass. No production cleanup defect or need
for a product timing/authority/quota change is established by this measurement.

**This is a diagnostic pass, not a full Firefox qualification pass.** It exercises
initial TLS/login/publication/independent viewers and group revocation only. It
does not rerun update, rollback, source revocation, recovery or the complete owner
unpublish journey. Prior reopening and complete Linux evidence remain separate.
The runner records qualified_phase=false and full_client_qualified=false.

## Identity, controls and cleanup

The [manifest](diagnostic-run/candidate-manifest.json) SHA256 remains
`a49405647eddd472c04b6b55d53c3a9f957b02b6d6617cd156616176be580a65`.
The original prepared archive and 111 passing tests plus two subtests are retained
in the preparation packet. Every frozen source file still matches its manifest.
No qualification BrowserProbe, application or controller source changes. Initial,
before- and after-diagnostic proofs show identical four-module hashes and MainPID
2122 at controller `dc6188a9fab4e2c865299c7326d9213b2dfba563`; app source/image are
the retained `d50690b` immutable subject. The [result review](result-review.json)
hashes every copied execution/approval/cleanup report.

The approved observer is limited to one original mutation, bounded aggregate
frames and at most eight seconds of observation; the unchanged client clock starts
before dispatch. No deadline reset or late-data pass is introduced. Session IDs
exist only in pipe memory for native checks. No raw private logs, profile/config,
credentials, row/widget payloads or private backup contents are included. Existing
server-side final backup routines ran without downloading or reading the backup.

Cleanup verifies the observer and Firefox closed; task stores, relay/control socket,
helper/override/operation directory and owned resources were removed. Owner cleanup
unpublishes separately and leaves zero native registry sessions, owned containers,
networks and home images. Final operator cleanup does not establish an earlier
deadline result. An [independent VM readback](independent-final-stopped-vm.json)
confirms TERMINATED with original 1800-second STOP scheduling restored. An
[independent local readback](independent-local-cleanup.json) finds no task-scoped
browser/observer/relay/SSH process or control socket.

The conservative lease is **278 seconds**, bringing usage to **6,212 / 6,600
seconds**, leaving **388 seconds**. Six plan starts are consumed. The USD 2
incremental, USD 11 GCP, USD 25 combined and USD 5 cleanup allocations remain
unchanged. The retained quote calculation at the full 6,600-second ceiling is
USD 1.9162, not an invoice or current-price guarantee. No automatic retry or
additional provider start is authorized. A previous 500-second run plus its
120-second cleanup reservation would no longer fit the remaining allowance.

## Next review boundary

Prepare the complete qualification observation path around a bounded persistent
helper, preserving the client clock before the original mutation dispatch and
requiring timely route denial plus exact native-state receipt within five seconds.
Test delay, malformed-frame, stale/wrong operation, peer-loss and cleanup controls;
retain the historical failure. Freeze and review that complete journey and its
resource lease before any further qualification start. The current one-start
approval is consumed; this packet authorizes no rerun or ceiling increase.

Both complete private-GCP Linux journeys remain passing. Native Firefox's previous
full journey remains unqualified despite successful update/rollback reopens and
this new group diagnostic. Actual macOS Chrome's full journey is unattempted;
Safari's strict certificate/editor gate and macOS Intel browser cells remain open.
Safari automation stays Disabled and Windows stays owner-held without a billing
upgrade. No merge, full DASH-006 acceptance, client waiver or JPR-030 editor
acceptance is supplied by this result.
