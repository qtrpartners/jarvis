# TEAM-003: approved durable-run submission

Implementation brief, 2027-01-02. Owner: Codex for Josh; platform/security/data
and operations retain independent source and deployed acceptance. Staging access
remains pending. Reference: existing versioned ResearchRequest and GCP Cloud Run
Jobs backend, with an explicitly configured synthetic job/profile. This first
broker does not infer credentials, cloud targets or multi-provider parity.

Status: implemented and locally verified; current hosted CI, review and live
operating qualification remain. Source precedes the scoped repository broker.

Invariant: retain a complete exact owner-allowlisted research request and selected
backend profile hash before separate human approval. Current native project,
grant, identity, input/disclosure and immutable profile permissions are rechecked
before one claimed submission. Pin job template/image/resource/service identity;
use explicit private credentials and disable SDK mutation retries. No live cloud,
model or real research is used during development. Runtime parameters/environment
and native execution IDs cannot be chosen outside the protected policy.

A successful action means submission was confirmed, not that computation
succeeded. Keep exact run/request/execution references. An unknown submission
never retries or cancels durable work. Human-only readback may attach one exact
provider execution after checking target, run ID, image, arguments/environment
and request digest. Otherwise leave the action/hold unresolved. Workspace stop or
agent expiry must not implicitly stop a durable run. Real result/report retrieval
continues through existing governed publication interfaces.

Rubric: exact approval and request/profile matching; wrong identity/inputs/job
template; native revocation and concurrent claims; typed frozen provider requests
with retry disabled; lost reply and human-only readback without replay; retained
receipts/holds; private configuration and no credential/source/output logging;
CLI/MCP/API/package compatibility. Use the existing two synthetic databases and
bounded fixtures; provider transport is synthetic only, with no paid resources.
Reassess after three evidence-changing passes. Stop on unscoped provider writes,
credential fallback, guessed outcomes, unbounded polling or destructive recovery.

## Local evidence

The native/project/client suites passed **126 tests on each PostgreSQL 16 and
17**, with 18 explicit Linux/Docker cases skipped. The final credential-failure
privacy and query-permission checks were included in the final PostgreSQL 17
package run and separately rechecked on PostgreSQL 16. Existing editing and
kernel fixtures are not counted as new provider qualification.

Ten focused run/HTTP cases cover exact requests and human approval, changed
profiles/job templates, current grant and input/disclosure rights, submission
claimed once, unique run-ID reservation, durable receipt after workspace stop,
lost response with retained uncertainty, exact human-only execution readback,
wrong principal/scope/XSRF/digest, and explicit private credential/API endpoint
construction without ambient ADC. Real Hub HTTP and CLI/MCP use typed synthetic
GCP transport. No live cloud execution, provider result verification or provider
credentials are represented by those fixtures. SDK mutations explicitly use
`retry=None` and no submit/cancel replay occurs during reconciliation.

Ruff, mypy over **202 source files**, generated API **1.10.0**, adapter **1.3.0**
and the offline built wheel passed. Existing policy wire shapes remain compatible.
The reassessment retained existing provider request construction and native
disclosure/retention, with a private pinned profile and explicit credential
factory. No new local containers or paid resources were added for run tests.

TEAM-001/002 source merged in PR #203 at `99504e8`; inspection PR #205 needs its
protected-main checks at the updated head. Editing/kernel delivery remains gated
by current PR checks. Matching deployed artifacts, staging login/proxy/client,
revocation and full environment backup/restore still await staging access.
