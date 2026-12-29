# Corrected post-denial retirement observation: one bounded follow-up

Historical preparation: the owner subsequently approves and consumes this single
400s start. Fresh canonical Hub302 destinations are captured before overall client
timeout; the retirement tail is not entered. Cleanup is verified. See the
[observed destination and limits](../dash006-redirect-destination-2026-12-29/REVIEW.md).
The original prepared proposal below is retained.

Status: **locally verified and frozen; no start/receipt/reservation; fresh owner
start approval required**. Prepared 2026-12-29T15:56:31.078112+00:00. Owner: Joshua Myers. Implementation
and local verification: Codex. No full qualification rerun, cap increase or merge.

## Why this new slice is needed

The [completed500s diagnostic](../dash006-redirect-result-2026-12-29/REVIEW.md)
observes early native/route403, correct URLs and viewer-cookie presence. At1.337s,
both old native rows remain; it then stops route polling. **That missed retirement
transition is a diagnostic design gap.** It cannot establish the historical302
destination. The installed JupyterHub canonical-Hub prefix302 is locally reproduced,
but must not be selected as the GCP cause without the destination observation.

The corrected local replay explicitly transitions retained-row403 to retired-row302
and checks both initially passing and initially failing five-second verdicts stay
unchanged. **149 tests and two subtests pass**, including timeout/error and task
closure controls; helper/support Ruff passes. The [verification rubric](VERIFICATION.md)
retains the gap and correction. Production controller/BrowserProbe/shared payload,
TLS/CSP, grants/quotas and browser defaults are unchanged.

## Exact observation change

The same initial/update diagnostic and original five-second native403 plus exact
route403/503 checks run first. **Freeze that verdict.** The prior categorical
URL/Location, cookie flags and read-only native presence helpers remain intact.
Then continue old-health requests and native-row snapshots in parallel, every
0.25s between completed observations, until both old rows are gone and each old
route redirects afterward, or **20s from the original update receipt**. No URL is
followed (max_redirects=0), body read, new viewer opened or grant mutated by the tail.

Store only the existing bounded destination categories, canonical Hub-prefix
comparison, counts/presence flags and client times. Maximum96 route records per
actor and82 native samples; each helper stays4s remote/1s kill grace,5.5s local with
4096-byte output bound. Helper failure or unexpected new native generation is an
error; it cannot masquerade as a normal window expiry. Native helpers and peer
tasks are stopped on every exit. A true20s expiry retains non-reproduction rather
than inventing a destination. In-flight close/kill cleanup can complete afterward;
it admits no late qualification evidence.

All tail data are diagnostic-only even when collected before5s. They cannot modify
the already-frozen original verdict, turn302 into a pass, prove exact deletion time,
or recover the historical missing header. The first post-gate snapshot remains
separate from later samples. No cookie value/name/domain/path, full URL/query,
raw session ID, private config/log/data body or backup content is retained. Every
successful state sample must prove its helper exited, and callbacks/browser/stores
and relay/socket are closed. No rollback, group/source revoke or Chrome runs.

## One400s lease within existing limits

Current usage is **6835/7400 seconds**, leaving565; all eight prior starts are
consumed. Request exactly **one new400s provider hard-stop start**, test stop280s
and120s conservative stop/readback reservation: **6835+400+120=7355**, leaving45s.
The **USD2.10 total incremental client-plan cap is unchanged**, as are USD11 GCP,
USD25 combined and USD5 cleanup allocations. Retained full7400s quote model is
USD2.048468, not invoice reconciliation. No new resources,
Windows billing upgrade, IAM/firewall or global trust/DNS/proxy changes.

This is the same private VM dash005-20261228, ID6192284370663884062. Current
[readback](stopped-vm-readback.json) confirms TERMINATED and original1800s STOP
scheduling. The runtime helper version/signature/cache checks and all50 CI gates
are repeated before execution. The new receipt must bind this manifest and exact
one-start scope; the earlier500s start approval is consumed and cannot be reused.
Prepared last-start/last-stop timestamps and hashed6835s execution/cleanup ledger
reject intervening starts or stale accounting. No automatic retry or full client
qualification follows. If setup/runtime is too slow for this tighter lease, stop
and retain an incomplete diagnostic rather than extending it.

[Manifest](candidate-manifest.json) SHA256 `b96cf4dcfd8a1b0cf585c97d2ab6222fc8d97e33e4b5a7f1effb5a8e78cc16b0`.
[Prepared source](prepared-retirement-source.tar.gz) SHA256 `1362927180b0b338f74da2787625dd3dd14ab040098fd728fc8015b26e3e1798`.
The archive includes source/tests/rubric, with no owner receipt, start claim, run,
profile/configuration or credential. All file/payload/controller bindings are
checked before activation. Afterward unpublish/verify zero native sessions and
owned resources, close task browser/helpers, remove task stores/relay/socket and
override/operation directory, stop/independently verify VM TERMINATED and restore
original1800s STOP scheduling. Existing server-side snapshot routines may run;
no private backup is read/downloaded/parsed. Preserve retention and unrelated state.

The actual GCP302 destination remains unresolved. No production fix, gate waiver,
merge or full owner acceptance is supplied. PR160 stays draft; both complete Linux
journeys and all50 checks remain separate. Safari Disabled, Windows held and all
missing native/client cells stay open.
