# Redirect diagnostic result: immediate denial observed, retirement missed

Status: **approved diagnostic completed; cleanup verified;302 not reproduced**.
Reviewed 2026-12-29T15:56:31.078112+00:00. Owner: Joshua Myers. Implementation/review: Codex. No full client
qualification, production fix, merge or full owner acceptance follows.

The one approved500s [diagnostic](../dash006-redirect-diagnostic-2026-12-29/REVIEW.md)
runs operation `4621acfccca846259dabaaf37e75ef18` on the exact dc6188a four-module controller, normal private
TLS/CSP and native macOS15.1 arm64 Firefox146.0.1 without a network preference override.
All41 frozen files match; initial/before/after loaded proofs agree with live PID2133.
The original setup prefix, independent widgets and update receipt pass. Updated
viewer reopening, rollback, group/source revocation and Chrome are not attempted.

| Observation | Fresh measured result |
|---|---|
| Captured viewer and health targets |Expected actor origins; no query/fragment; original health target equals canonical |
| Pre-update health |200 for both |
| Viewer cookies |Present before/after; no visible expired cookie; validity not proven by presence |
| Old native authority |200 before update;403 after update for both |
| Old route response |Alice403 received at0.311172s; Bob403 at0.311032s |
| Original5s diagnostic denial gate |Passes for both; no redirect in these observations |
| Post-gate native snapshot |At1.337001s, two old rows still present, Alice1/Bob1; no new generation |
| Later retirement/proxy transition |**Not observed** |

The new data narrow this fresh window: there is no URL-construction/query problem,
document navigation or missing viewer-cookie flag in it. They do not recover the
earlier missing destination, prove cookie validity, or rule out an intermittent
issue. The [historical twelve302 failure](../dash006-persistent-qualification-result-2026-12-29/REVIEW.md)
remains failed. Native row presence is not proof that a backend process is still
running. The literal published/unpublished helper flags are bothfalse and therefore
unclassified, not evidence of unpublication.

**Measurement gap:** route polling stops once the original403 check passes. The
additional row snapshot is still before retirement; neither captures the subsequent
route-removal transition that the installed JupyterHub prefix handler can redirect.
The local component reproduction remains a possible path, not a confirmed GCP
destination. A corrected [read-only retirement follow-up](
../dash006-redirect-retirement-2026-12-29/REVIEW.md) continues after the frozen verdict.
The gap is in diagnostic coverage and justifies no relaxed predicate or production
authority/timing change.

The [structured report](diagnostic-run/diagnostic-controlled-result.json) and
[analysis/hash index](result-analysis.json) preserve categorical routes/cookies,
native row-presence observations and every retained execution/authority/cleanup
binding. No raw URL/query, cookie value, session ID, private log/configuration or
backup content is included. A private backup is not read/downloaded/parsed.

Cleanup closes Firefox/helpers, removes task stores/relay/socket/override/operation
directory and owned resources, unpublishes separately and verifies zero native
sessions/owned containers/networks/home images. [Independent VM readback](
independent-final-stopped-vm.json) confirms TERMINATED with original1800s STOP
scheduling restored; [local readback](independent-local-cleanup.json) finds no
operation-scoped browser/helper/relay/SSH process or socket.

The conservative lease is306s. Usage is **6835/7400s**, leaving565, with USD2.10
total incremental client-plan cap unchanged. All eight plan starts are consumed;
no automatic retry or further start is authorized. PR160 stays draft with all50
checks passing. Both full Linux journeys remain separate; native/full owner
acceptance, missing client cells, Safari's strict gate and Windows hold remain.
