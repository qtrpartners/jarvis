# Project discovery: TEAM-001 first slice

This opt-in Hub feature lists the current user's registered project, searches
authorized dataset and personal source-checkpoint references, and opens their
exact metadata versions. It uses the existing individually authenticated Hub and
governed PostgreSQL authority. No separate service or search index is needed.
The first implementation serves the Hub's existing project/environment scope;
cross-Hub aggregation and run/report/dashboard/document adapters remain planned.

## Researcher use

Once an operator enables the feature, sign in to the existing Hub and open
`/hub/projects`. Select a project, search its available references and select a
reference to see its identity, exact version and retained/registered state.
This page inspects metadata; use the existing governed data client or workspace
recovery workflow to read data or recover source. A project grant does not grant
access to another user's checkpoints or to datasets.

The portable installed CLI exposes the same read-only contract. Configure its
existing explicit `RP_WORKSPACE_URL` origin and private
`RP_WORKSPACE_TOKEN_FILE` credential file using the
[workspace client instructions](research-tenancy.md). The token needs the
existing `read:users!user=YOUR_USERNAME` scope. Notebook server tokens and scopes
for another user do not qualify. These commands currently use the explicit
workspace environment settings; installed `jarvis setup` context integration is
still planned.

```bash
ctl projects list
ctl projects show example_research
ctl projects search example_research prices --limit 20
ctl projects inspect example_research dataset prices EXACT_VERSION_FROM_SEARCH
ctl projects open example_research --no-browser
ctl projects schema
```

`open` first authorizes the project through the API and then opens a
credential-free internal URL. It does not start a workspace. API clients use the
published [OpenAPI 3.1 contract](../config/projects/api.v1.json):

| Read | Endpoint |
|---|---|
| Current project's visible metadata | `GET /hub/api/projects` |
| Project and bounded reference search | `GET /hub/api/projects/{project}?q=QUERY&limit=50` |
| Exact authorized reference | `GET /hub/api/projects/{project}/objects/{kind}/{identifier}?version=DIGEST` |

Search uses a literal case-insensitive substring, at most 200 characters and
1–100 results. A truncated response asks the user to refine the search; no total
count of hidden objects is returned. Discovery supports at most 256 configured
datasets and scans at most 101 matching personal checkpoint references. Exact
checkpoint lookup filters by identifier before this window. Invalid requests
return 400, scope denial 403, absent/denied/changed references 404, worker
overload 429 and unavailable authority 503. No stale permission fallback is used.

Dataset reference versions bind the registered mapping hash and the current
native governance Rule digest, including owner approval revision and grants.
Full-mapping query metadata rights and valid classification/purpose are required.
A changed mapping, approval or grant can invalidate an old link. Checkpoint
versions are the retained immutable payload SHA-256. Checkpoint payloads, dataset
rows, credentials and source endpoints are never returned by these endpoints.

## Owner provisioning and enablement

This is an additive, one-time owner migration after existing governance,
publication and workspace migrations. Use the dedicated authority database's
existing owner profile in `RP_WORKSPACE_OWNER_CONFIG`; credentials continue to
come through its protected credential reference. Never give that profile to the
runtime Hub, researchers or notebooks. Installation fails if applied twice.

Create a definition using
[project.v1.example.json](../config/projects/project.v1.example.json), replacing
the example's IDs with existing approved bindings. Project and environment must
exactly match the registered native Hub. Owner/backup owner must be enabled
workspace/research users. A repository field records a reviewed `organization/repo`
name; it confers no GitHub access and creates no external link or API call.

```bash
python -m jobs.common.projects.admin install
python -m jobs.common.projects.admin controller EXISTING_CONTROLLER_LOGIN
python -m jobs.common.projects.admin define approved-project.json --expected-version 0
python -m jobs.common.projects.admin grant HUB_ID PROJECT_ID USERNAME --expected-version 1
```

The owner and optional backup owner can view their project. Other users need an
explicit project grant in addition to their native object permissions. Mutations
are owner CLI operations only: each metadata/grant change checks the expected
registry version, increments it and writes an audit event in the same transaction.
The owner-only event retains the metadata revision or membership target/state;
researchers and the runtime controller cannot read the audit table.
Two edits against the same version cannot both succeed. Inspect the current
project version before retrying a conflict or changing metadata. Revoke a member
with `grant ... --revoke --expected-version CURRENT_VERSION`; project ownership
continues to authorize the owner, so transfer ownership first when offboarding.

Only four scoped read functions are granted to the existing controller. Project
tables force row-level security and permit owner maintenance; runtime table
mutation, column mutation and owner-role membership make the service unavailable.
The existing trusted controller can act for users within its Hub, just as the
workspace broker can. Native identity, schema owner and Hub host remain trusted
boundaries. No new authentication system is introduced.

After provisioning, set `"project_hub": true` in the existing approved `HubConfig`
and restart the Hub through its normal rollout procedure. The flag defaults to
false and adds no routes when false. A true flag without the migration/controller
grant fails closed with 503. The Hub currently requires a root-mounted public
origin; this feature follows its existing `/hub` route contract.

## Verification, rollback and recovery

The [template-guided verification record](team001-project-hub-verification.md)
states the tested scope and remaining qualification. Local HTTP tests inject a
synthetic authentication result into the actual Hub handlers; deployed login,
proxy routing and client/platform acceptance still require their release gates.
Database calls run outside the Hub event loop with eight worker admissions,
bounded statements and no permission cache. Cancelling a request retains its
admission until its actual database worker exits. Pages escape metadata and use
a nonce-based stylesheet policy; API/pages and error responses use `no-store`.

Rollback by setting the flag false, restarting the Hub and restoring the prior
qualified runtime artifact. Keep the additive registry, grants and audit events
for forward recovery; no native authority table needs to be removed. Revoke the
four new function grants if retiring the feature.

Back up the dedicated authority database, including these three tables, their
row-security policies/functions and controller grants, under the existing
restricted backup policy. Restore the complete authority together with its
workspace/research/publication bindings into an isolated environment. Reconcile
restored membership against current approved grants before serving users: an old
backup must not reinstate a revoked grant. Re-run distinct-user discovery,
revocation and exact-version checks before enabling the flag. Search needs no
index rebuild; it reads authorized native records afresh. Actual operational
backup/restore qualification remains required before production enablement.
