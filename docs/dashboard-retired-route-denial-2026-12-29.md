# Retired dashboard routes deny before Hub canonicalization

Status: implemented and locally verified; fresh candidate CI and exact-candidate
provider qualification remain required. This is a follow-up to PR #160 at
`dc6188a9fab4e2c865299c7326d9213b2dfba563`, not a qualification pass or merge.

The [fresh observed failure](https://github.com/qtrpartners/jarvis/blob/be38ca8cfac7b902c449664b681b0846f2f492b1/docs/evidence/research/dash006-redirect-destination-2026-12-29/REVIEW.md)
captures four canonical-Hub 302 destinations for Alice's old health route after
native authorization already returns 403. The destination matches JupyterHub's
outside-prefix fallback. The exact proxy/row removal instant was not measured;
the partial diagnostic timeout and earlier complete five-second failure remain.

## Corrected behavior

`WorkspaceHub.init_handlers` inserts a dashboard-only handler immediately before
JupyterHub's outside-prefix `PrefixRedirectHandler`, when dashboards are enabled.
An extra handler under `/hub` would run after the first redirect and cannot fix
this boundary. Only `/user/<account>/dashboard` and its descendants are intercepted;
other workspace/service routes keep their existing dispatch.

A fresh native lookup recognizes the persistent dashboard-viewer binding for the
current Hub, independently of live grants, publication, enabled state or session
rows. A recognized dashboard request reaching this fallback returns **503 with
no Location header and Cache-Control: no-store**, before browser login/cookies or
XSRF handling. The response only denies access; it cannot start, authenticate or
authorize a viewer. GET, HEAD, mutations, assets and websocket handshakes all deny.
Live backend proxy routes do not traverse this Hub fallback and retain their
fresh authorization checks, including native 403.

Native reads run off the Hub loop and have a one-second response deadline. A
lookup timeout or authority failure returns 503. The read-only worker can finish
later under the existing database limits; the response deadline does not cancel
a database thread. During an authority outage an unclassified dashboard-shaped
route also receives 503. When native classification succeeds for an ordinary
workspace account, the actual inherited canonical redirect remains unchanged.
No session ID, viewer identity, cookie or authority detail is returned.

The new SQL query uses parameterized account and Hub bindings and no live-session
or current-grant filter, so recognition survives retirement, unpublication and
revocation. No schema, quota, cleanup ordering, native authorization or readiness
deadline changes. The original exact 403/503 five-second denial predicate remains;
302 is explicitly covered as failure in its regression matrix.

## Verification

The local dashboard/workspace/collaboration suite passes **228 tests, 70 skipped**.
Nine new cases cover real local HTTP dispatch, first-response denial without Hub
cookies, all relevant request methods, native errors, bounded slow lookup, a
request overlapping retirement, ordinary workspace redirects and scoped handler
registration with dashboards enabled/disabled. HTTP controls use the installed
JupyterHub 6.3.0 handler and production registration; unrelated identity/ORM
preparation and native membership are fixture-controlled.

With only the new registration disabled in a disposable process, the same
first-response regression fails as expected: **302 instead of 503**. Ruff over
the repository and `mypy jobs ctl` pass. The [verification record](
evidence/research/dash006-retired-route-fix-2026-12-29/local-verification.json)
binds the changed source, tests and workflow by SHA256.

The native SQL regression asserts recognition without a live session or grant,
after disabling the account, and with another Hub excluded. It is included with
the new HTTP file in the PostgreSQL 16/17 CI lanes and **skipped locally**, because
no test PostgreSQL port is supplied. Native Linux browser and other provider
fixtures also retain their existing CI/qualification gates.

## CI collection follow-up

Centralized dev+gcp validation does not install the workspace optional extra.
The direct WorkspaceHub test import failed collection there. The HTTP test module
now uses the existing explicit dockerspawner dependency gate before importing the
workspace Hub dynamically. Dedicated PostgreSQL 16/17 lanes install workspace and
execute all nine cases. With workspace installed, 21 fallback/denial cases pass;
a disposable missing-dependency control runs 12 strict-denial cases and skips only
the HTTP module. No runtime bytes or native test assertions change.

## Native foreign-Host assertion follow-up

Current-head native Firefox reaches the recognized-viewer Hub fallback with a
foreign Host and receives the intended503. Its old assertion allowed302/403/404
and rejected503. The test now requires explicit403/503 without Location; fallback
503 must be no-store. The direct backend Host check still requires403, including
spoofed X-Forwarded-Host. A local HTTP regression reproduces the foreign-Host
fallback. All229 local shared cases pass,70 native/provider fixtures skip; Ruff
and mypy146 source files pass. Runtime bytes and the original five-second gate
remain unchanged. This stronger assertion needs fresh current-head CI.

## Release boundary

This adds dashboard native store to the four runtime modules already changed by
PR #160: **five runtime modules differ from the frozen application**. All earlier
passing CI/Linux GCP evidence applies to its original exact source. Fresh CI and
review must bind this new candidate; any later GCP run must include all five
modules in its prepared manifest, overlay installation and loaded-module proofs.
The prior four-module runner is insufficient without that update.

No VM/browser start, deployment, merge, time/cost increase or owner acceptance is
performed by this fix. The last independently verified VM state is TERMINATED
with original 1800-second STOP scheduling, no task-owned residue. Usage remains
**7,167/7,400 seconds**, all nine starts consumed, USD 2.10 incremental cap unchanged.
Safari automation stays Disabled and Windows remains held. Full client cells,
exact-candidate GCP evidence and explicit full owner acceptance remain open.
