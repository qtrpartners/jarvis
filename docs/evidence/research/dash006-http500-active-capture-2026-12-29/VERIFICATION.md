# Initial-viewer HTTP500 diagnostic verification

Objective: determine the observed500's request route/method/actor and sanitized
server exception class/frames using verified active capture, before proposing a
confirmed application fix. PR160 stays draft/on hold. No qualified Chrome, merge,
waiver or owner acceptance is inferred. Owner: Joshua Myers; verifier: Codex.
Current runtime head4e099c1, all50 exact-head CI checks pass. Five candidate runtime
modules and both original/integrated BrowserProbe sources stay byte-identical.

## Blocking rubric

| Dimension | Required proof / local disposition |
|---|---|
| Capture activation | Missing/false/malformed manifest activation blocks server main. Fresh-process loader verifies source hashes/PID and installed hook before main. |
| Actual Hub error dispatch | JupyterHub overrides write_error but inherits send_error. Capture instruments the inherited dispatch, checks that inheritance, and records bounded class/source/method/route metadata without changing HTTP responses. Actual local GET/POST500 controls with an overridden renderer pass;503 stays503. |
| Live capture before browser | A diagnostic-only exact private Hub route produces one synthetic CaptureCanaryError500, then503. Its record, source SHA, live controller PID and ready contract must match before Chrome launch. A missing canary, wrong PID/source, private frame or extra field rejects. This route is removed with the task override/process and has no app/data action. |
| Browser observation | Separate adapter records bounded route kind, origin role, actor label, HTTP method/status/navigation flag and phase; no full URL/query/headers/content. First observed500 cancels work and preserves cleanup; an initial pair with no500 stops before widgets. Original errors propagate. All outcomes force qualified_client_slice=false. |
| Actual native integration | Chrome159.0.8154.113→local Tornado custom-renderer500→strict collector passes, after the live canary and before cleanup. Browser, listener and temporary HOME/profile/capture are removed. This local control uses HTTP and supplies no TLS/GCP qualification. Prior normal TLS/helper proof retains its own scope. |
| Evidence survives cleanup | Actual diagnostic coordinator tests require active capture before launch, collect after failure before relay/store/app cleanup, and verify adapter/source/TLS/sandbox identities. Main cleanup makes one final capture collection before Hub/operation removal. Collection failure prevents diagnostic success and is retained. |
| Bounded authority | New manifest-bound one-start receipt required before CI/cloud/output reservation.8071+800+120=8991 within unchanged9000s/USD2.35; no automatic retry. Diagnostic240s/260s command is separate from full400s qualification, which is not attempted. |
| Regression | Full package289 tests and2 subtests pass in10.18s. Changed helpers/tests Ruff passes, inherited long lines excluded. BrowserProbe AST comparison and existing full-journey gate tests remain passing. |

## Stop and disposition

Stop on first observed500/required failure, missing live capture, wrong source/PID,
insufficient diagnostic window or cleanup uncertainty. Case requires480s and
launch380s; setup cannot clip the240s diagnostic. An initial pair with no500 ends
the diagnostic without qualifying Chrome or closing the original failure.
If a500 cannot be correlated with the collected server data, retain that gap;
do not guess an application cause, open private backups or retry automatically.
Fix only a cause confirmed by the captured request/stack, then separately review
fresh CI/full exact-candidate qualification. No provider start/claim/owner receipt
exists for this preparation. Existing Windows hold and Safari Disabled remain.
