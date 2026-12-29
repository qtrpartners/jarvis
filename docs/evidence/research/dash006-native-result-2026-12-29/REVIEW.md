# DASH-006 final bounded native run and owner handoff

Status: **run completed; macOS qualification failed; reassessment required before
another cloud run**. Reviewed 2026-12-29T13:16:24.927899+00:00. Implementation/review: Codex. Accountable
research/security/data/operations owner: Joshua Myers. No merge or full owner
acceptance is supplied. PR160 remains draft/unmerged.

## Exact subject and retained successes

Controller `dc6188a9fab4e2c865299c7326d9213b2dfba563` retains50 passing current-head CI checks
and nine native Linux cases. Frozen application d50690b, retained immutable GCP
image/profile/lock and all four controller hashes remain bound in the [approved
manifest](macos-run/candidate-manifest.json). Initial/before-Firefox proofs verify
loaded modules and MainPID2102; an after-client proof is not reached because the
required case fails. No controller, BrowserProbe, remote payload, authority,
quota or numeric gate is changed for this run.

[Both complete Linux journeys remain qualified](../dash006-qualified-clients-2026-12-29/REVIEW.md):
default-profile Firefox146.0.1 and actual Chrome159.0.8154.112. The captured rollback
POST500 does not recur in those complete journeys. No capacity/performance or new
physical recovery claim follows from these functional client tests.

Native macOS15.1 arm64 Firefox146.0.1 now passes normal TLS/login/publication,
independent actual widgets, third/copied-route denial, reconnect, both update
reopens and both rollback reopens. Exact native200-before/403-after and independent
old-route denial pass for both actors after update and rollback. The [controlled
run review](result-review.json) binds every retained report and source/profile check.

| Native Firefox observation | Result |
|---|---|
| Update reopen pair |33.170 /33.360 seconds; both pass120s |
| Rollback reopen pair |32.974 /34.684 seconds; both pass120s |
| Group route denial |403 observed within1.321 seconds; passes5s |
| Native-session cleanup observation |**Not established within5s** |
| Combined group-revocation gate |**Timeout at5.002788 seconds; fail** |
| Source revocation / owner unpublish journey |Not reached; final operator cleanup unpublishes separately |
| Native actual Chrome |Not started because the prior required gate fails |

The earlier application500 does not recur in the completed native update/rollback
reopens. This is not a full native Firefox pass: the required combined revocation
and cleanup gate remains failed. No elapsed value is rounded down to create a pass.

## Reassessment of the failed gate

All six [bounded control calls](macos-run/control-transport-progress.json) succeed
through the already-authenticated SSH master. Session lookup/control/summary
latencies are approximately1.06–1.17s each, with no gcloud account in the browser
HOME, no new-connection fallback and no IDs/raw output in diagnostic records.
The prior cache and control-context defects are cleared for this attempt.

| Client observation since revocation began | Native counts received |
|---|---|
|1.321s |Revoked route denied403 |
|2.480s |2 live /Alice1 /Bob1 |
|3.815s |2 live /Alice1 /Bob1 |
|5.003s |Global observation deadline expires before another usable count reply |

After the3.815s sample, the unchanged0.1s polling sleep plus the next measured
1.154s adapter call gives a next-response lower bound of **5.068239s**, already
outside the5s deadline. The third summary succeeds at the transport/schema level,
but its aggregate counts are not retained by the cancelled browser wait. These
records cannot distinguish cleanup occurring before5s from cleanup occurring
after5s. They establish an observation gap and a failed gate, not a confirmed
server cleanup root cause or an inferred resource leak. See [timing analysis](revocation-observation-analysis.json).

Two [local simulated boundary controls](local-boundary-replay/validation.json)
verify the unchanged harness accepts an otherwise-valid clean count returned at
4.8s and rejects one returned at5.05s. They infer no actual GCP cleanup time.
No deadline reset, threshold relaxation, warm-up exclusion or provider pass is
introduced. The five-second timer still starts before the revocation control.

The reassessed correction slice ends here, as declared in the [approved review](../dash006-native-control-2026-12-29/PENDING-MACOS-REVIEW.md).
Before rerunning qualification, obtain bounded server-side monotonic grant-commit/
cleanup count timestamps or a persistent observer to distinguish actual cleanup
latency from per-command observation latency while preserving the same parent5s
gate. Do not perform another unchanged retry or request full acceptance on these
partial results. No new diagnostic/provider start is authorized by this packet.

## Cleanup, limits and owner decisions

The459-second conservative lease ends with Firefox closed and task profile,
HOME/CA/config, relay/control socket, controller override, operation directory and
owned client resources removed. Final cleanup verifies unpublished state, zero
live registry sessions and zero owned containers/networks/home images. Final
operator cleanup does not retroactively establish cleanup before the failed5s
boundary. The VM is **TERMINATED** with original1800s STOP scheduling restored;
[independent readback](independent-final-stopped-vm.json).

Aggregate usage is **5,934 of6,600 conservative seconds**, leaving666. All five
explicitly approved plan starts are consumed. USD2 incremental, USD11 GCP,
USD25 combined and USD5 cleanup allocations remain unchanged. Retained quote
arithmetic at the full6600s ceiling is USD1.9162; this is not invoice reconciliation.
No further start, time extension, billing/IAM/firewall change or private-backup
access is authorized. No global trust/DNS/proxy or Safari automation setting changes.

| Handoff dimension | Current state |
|---|---|
| PR160 source/CI |dc6188a;50 passing checks/nine native cases; draft/unmerged |
| Linux actual Chrome/default Firefox |Full private-GCP functional journeys and cleanup pass |
| macOS15.1 arm64 Firefox |Update/rollback/denial pass; full journey fails native cleanup observation |
| macOS15.1 arm64 actual Chrome |Prerequisites pass separately; full GCP journey unattempted |
| Safari18.1 |Strict-certificate/current editor prerequisite open; automation Disabled |
| macOS Intel browser cells |Untested; native host CLI CI is narrower |
| Windows browsers |Held by owner; no billing upgrade |
| Full research/security/data/operations acceptance |**Pending and blocked by required missing/failed cells** |

Retain the original failures, measured timings, exact source/image/client versions
and cleanup evidence for ordinary merge review. A narrower engineering decision
cannot waive the failed gate or close full DASH006/P10, AWS/Azure qualification
or independent JPR-030 editor acceptance. No mandatory pilot duration is reintroduced.
