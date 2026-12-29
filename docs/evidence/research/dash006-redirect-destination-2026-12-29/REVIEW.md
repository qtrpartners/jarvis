# Alice's observed redirect destination and routing diagnosis

Status: **fresh302 destination captured; overall diagnostic incomplete due client
timeout; cleanup independently verified**. Reviewed 2026-12-29T16:25:42.003464+00:00. Implementation/review:
Codex. Owner: Joshua Myers. No qualification pass, production fix or merge is supplied.

## Direct observation

The approved one400s attempt `ed68f27601214aa1b8e4de32182361f5` on native macOS15.1 arm64 Firefox146.0.1
captures Alice's old-health response Location categorically before its overall
client budget expires. All four302 responses have HTTPS, configured canonical Hub
origin, path class hub_user_health and an exact canonical-Hub-prefix path match.
The destination template is **`/hub/user/<viewer-account>/dashboard/health` on the
canonical Hub**. The account component is intentionally redacted; no full private
URL, query, cookie value or raw session ID is stored.

| Observation since accepted update receipt | Saved result |
|---|---|
| Alice old native authorization |403 at0.162534s |
| Bob old native authorization |403 at0.161654s |
| Bob old health route |403 at0.313522s |
| Alice first health request |One request timeout |
| Alice later old-health replies |Four302 responses,3.291742–3.777853s; every destination matches canonical Hub `/hub/user/.../dashboard/health` |
| Alice combined denial check at cancellation |3.874540s; incomplete |
| Overall diagnostic |TimeoutError; diagnostic_completed=false |

Before update both health URLs return200, both exact native sessions return200,
captured/current/expected actor routes match, no query/fragment is present and
original health construction equals canonical. Viewer-cookie presence is true
before update, with no visible expiry; post-update cookie flags are not reached
and cookie validity is not proved. Both old rows are present in the pre-update
native snapshot. No post-update row/proxy-table snapshot or exact retirement time
is captured. No document navigation is recorded in the partial window.

See [controlled response metadata](diagnostic-run/diagnostic-controlled-result.json)
and [structured diagnosis/hash bindings](destination-and-state-analysis.json).
This fresh reproduction identifies the same failure class's actual destination;
it does not reconstruct the unsaved header from the first historical failure.

## Mechanism and fix boundary

The observed destination/path relation is exactly the installed JupyterHub6.3.0
PrefixRedirectHandler response reproduced by the [local actual-handler control](
../dash006-redirect-diagnostic-2026-12-29/local-route-analysis.json). That handler
canonicalizes user requests handled by the Hub into its `/hub/user/...` scope.
The production [viewer cleanup](
https://github.com/qtrpartners/jarvis/blob/dc6188a9fab4e2c865299c7326d9213b2dfba563/jobs/common/workspaces/hub.py#L513)
removes a user's proxy route before awaiting stop. This explains the lifecycle
contract gap: a request reaching the dashboard backend can get fresh native403;
once handled by Hub fallback it instead gets302 canonicalization. Bob's fast403
and Alice's delayed matching302 fit that transition in the same accepted update.

The redirect response/path is directly observed. The proxy table itself was not
queried, so no exact route-deletion/row-removal instant or atomic state at3.292s
is claimed. The source-supported teardown fallback is the concrete code path to
address. This fresh trace shows no query/fragment target error; the synthetic
construction edge case remains separate. Cookie presence alone supplies no cookie
validity conclusion, and the observed destination supplies no OAuth/login redirect.

**Next fix:** give recognized retired/unavailable dashboard viewer routes an
explicit403/503 before the Hub prefix handler emits the first redirect, scoped so ordinary workspace redirects
retain their behavior. Preserve fresh native403 and the original5s exact old-route
predicate. Add regressions for backend-retained403 and removed-route explicit
denial, including delayed requests during update/reconciliation. Do not turn302
into an accepted status or force browser reauthentication to conceal the boundary.
This packet diagnoses the response path; it does not implement/deploy that fix.

## Timeout and evidence limit

The overall client wall interval is137.441264s. The coordinator dynamically clips
the client limit to remaining VM test time minus25s. Its overall TimeoutError
interrupts Alice's original five-second check at3.874540s after several valid
redirect headers are already captured. Therefore **this run does not finish its
five-second verdict or enter the20s retirement tail**. No after-client loaded/PID
proof is reached. The original [complete5s failure](
../dash006-persistent-qualification-result-2026-12-29/REVIEW.md) remains failed.
The [earlier early403 diagnostic](../dash006-redirect-result-2026-12-29/REVIEW.md)
remains separate. Partial response observations identify the destination but are
not promoted into diagnostic completion, full qualification or acceptance.

Future runner preparation must reserve a complete measured client window and
record its exact limit/expiry before another start. No timer, product120s cold/
30s query/5s denial bound, scope or cleanup assertion is relaxed here. Local149
tests/two subtests remain passing; no frozen source changes during execution.

## Subject, cleanup and handoff

Manifest SHA256 remains `b96cf4dcfd8a1b0cf585c97d2ab6222fc8d97e33e4b5a7f1effb5a8e78cc16b0`;
all43 files match. Initial and before-client four-module hashes match candidate
`dc6188a9fab4e2c865299c7326d9213b2dfba563` and live PID2134. Frozen app d50690b,
immutable image/profile lock, default Firefox networking and normal TLS/CSP remain
bound; source/application changes are not made. Update receipt passes in19.333s;
reopening, rollback, group/source revocation and Chrome are not attempted.

Cleanup closes Firefox/helpers and removes task profile/CA/config/HOME, relay/
socket, override/operation directory and owned resources. Operator unpublication
is separate from the failed client journey; final native sessions/owned containers,
networks/home images are zero and state is unpublished. Existing server-side
snapshot routines run without private backup download/read/parse; no raw private
log/configuration or backup content is included. [Independent VM readback](
independent-final-stopped-vm.json) verifies TERMINATED and original1800s STOP restored;
[local readback](independent-local-cleanup.json) finds no operation-scoped browser/
helper/relay/SSH process or socket.

The conservative lease is332s. Usage is **7167/7400s**, leaving233; **USD2.10 total
incremental client-plan cap** is unchanged. All nine plan starts are consumed;
no further start, automatic retry, time/cost extension or merge is authorized.
PR160 remains draft with all50 checks passing. Both full Linux journeys stay
separate; full native/client qualification and explicit owner acceptance remain
open. Safari automation remains Disabled; Windows remains owner-held.
