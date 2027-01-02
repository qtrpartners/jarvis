# Project discovery and exact native references: TEAM-001

Optional [versioned research records](research-records.md) extend this hub with
the `study` kind and guarded create/revise/history/sharing pages. Enabling them
requires separate owner provisioning and `research_records: true`; ordinary
project discovery keeps its read-only API contract. Record mutations use the
explicit records endpoints and current native permissions.

This opt-in Hub feature lists the current user's registered project, searches
authorized dataset, personal workspace/checkpoint, dashboard, shared notebook,
retained source commit and reviewed run/report references,
and opens exact metadata versions and immutable report HTML/PDF. It uses the
existing individually authenticated Hub and
governed PostgreSQL authority. No separate service or search index is needed.
The first implementation serves the Hub's existing project/environment scope;
deployed qualification remains pending. Completed-run history also supports
explicitly retained complete manifests without a published report. The installed
CLI also supports approved setup context and bounded cross-Hub discovery.

## Researcher use

Once an operator enables the feature, sign in to the existing Hub and open
`/hub/projects`. Select a project, search its available references and select a
reference to see its identity, exact version and state. Search a completed run ID
or report title, open the run and follow its related exact report. The report page
provides **Open HTML report** and **Open PDF report** links.
Search `workspace` to find your managed workspace. Its detail page shows the
recorded running/stopped or transitional state, last session/deadline, and the
latest checkpoint's availability. **Open notebook** performs a fresh guarded
handoff to the existing owned notebook entrypoint.
Select the dashboard kind to find currently authorized active releases. Details
show the exact release ID/digest, deployment generation, recorded viewer state
and approved data disclosure. **Open exact dashboard** rechecks current access
and opens the existing viewer; its explicit POST retains native startup controls.
Choose **document** to find the latest recorded shared-notebook source snapshot.
Details show the exact snapshot/digest, restore epoch and current view/edit mode.
**Open exact source snapshot** opens inert notebook JSON text with outputs removed;
it needs only current view rights and starts no editor or kernel. A notebook
without a snapshot is absent from this slice. The recorded snapshot remains
discoverable after its payload is purged, but inspection/open returns unavailable.
Choose **repository** to find retained research source commits. Inspection verifies
the retained report/source closure and shows its exact commit/tree hash plus the
matching run/report references. The approved project repository name is metadata;
this slice makes no external Git request and grants no Git hosting access.
Use the existing governed data client or workspace recovery workflow to read
datasets or recover source. A project grant supplies no dataset, peer checkpoint
or publication access.

Run discovery includes completed runs represented by retained published reports
and explicitly registered complete manifests. It excludes unregistered storage
runs, report drafts, caches and arbitrary manifest URLs supplied to the Hub.
Search/open uses the individual's existing native publication read rights. Native
`read_published`/operator capabilities retain their approved disclosure semantics;
project membership does not replace them or grant raw dataset access.

The portable installed CLI exposes the same read-only contract. Import your
operator's approved targets with `jarvis setup` and sign in using the existing
`jarvis login` workflow. Project commands reuse the selected remote target and its
project/environment/Hub/origin-bound private saved login. They check the current
native Hub context (including profile/image) before reading project metadata.
They never start, attach or restore a workspace. Use `--env stage` or
`--env prod` before the subcommand to choose an environment; default is development.
Use `--project NAME` before `list` to override the installed/repository default.

Existing explicit `RP_WORKSPACE_URL` and private `RP_WORKSPACE_TOKEN_FILE`
settings remain supported using the [workspace client instructions](research-tenancy.md).
An explicit legacy origin remains the default when present; `--installed`,
`--env` or `--project` selects installed context instead. Failure never falls
back to another origin, environment or credential. Local runtime targets have no
Hub; project discovery selects an approved remote target even if a local target
is the default for startup. No approved remote target produces an explicit error.
The token needs the
existing `read:users!user=YOUR_USERNAME` scope. Notebook server tokens and scopes
for another user do not qualify. Browser links use the selected fixed origin
and guarded project route; the browser independently signs in and rechecks access.

```bash
ctl projects list
ctl projects --installed --env stage list
ctl projects --project example_research --env stage list
ctl projects show example_research
ctl projects search example_research prices --limit 20
ctl projects inspect example_research dataset prices EXACT_VERSION_FROM_SEARCH
ctl projects open example_research --no-browser
ctl projects search example_research workspace
ctl projects inspect example_research workspace YOUR_USERNAME APPROVED_BINDING_VERSION
ctl projects open-workspace example_research YOUR_USERNAME APPROVED_BINDING_VERSION --no-browser
ctl projects search example_research demo --kind dashboard
ctl projects inspect example_research dashboard RELEASE_ID EXACT_REFERENCE_VERSION
ctl projects open-dashboard example_research RELEASE_ID EXACT_REFERENCE_VERSION --no-browser
ctl projects search example_research study --kind document
ctl projects inspect example_research document SNAPSHOT_ID EXACT_REFERENCE_VERSION
ctl projects open-document example_research SNAPSHOT_ID EXACT_REFERENCE_VERSION --no-browser
ctl projects search example_research COMMIT --kind repository
ctl projects inspect example_research repository PUBLICATION_ID EXACT_BUNDLE_VERSION
ctl projects search-hubs example_research prices --kind dataset --limit 20
ctl projects --env stage search-hubs example_research demo --kind dashboard
ctl research record-run VERIFIED_RUN_MANIFEST_URI --policy APPROVED_ACTIVE_POLICY
ctl projects search example_research COMPLETED_RUN_ID
ctl projects inspect example_research run COMPLETED_RUN_ID EXACT_BUNDLE_VERSION
ctl projects inspect example_research report PUBLICATION_ID EXACT_BUNDLE_VERSION
ctl projects open-report example_research PUBLICATION_ID EXACT_BUNDLE_VERSION --format html
ctl projects open-report example_research PUBLICATION_ID EXACT_BUNDLE_VERSION --format pdf --no-browser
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
| Exact verified report bytes | `GET /hub/api/projects/{project}/reports/{identifier}/{format}?version=DIGEST`, format `html` or `pdf` |
| Guarded owned notebook handoff | `GET /hub/api/projects/{project}/workspaces/{username}/open?version=DIGEST` |
| Guarded exact dashboard handoff | `GET /hub/api/projects/{project}/dashboards/{release}/open?version=DIGEST` |
| Exact inert shared notebook source | `GET /hub/api/projects/{project}/documents/{snapshot}/source?version=DIGEST` |

The contract revision is 1.5.0; kinds are `dataset`, `checkpoint`, `workspace`,
`run`, `report`, `dashboard`, `document` and `repository`. Object responses include
current authorized `related` references and optional `workspace`, `dashboard`,
`document`, `repository` or retained-manifest `run` metadata. Use a
matching Jarvis client/schema for these additions. Browser report URLs use the
same path under `/hub/projects` and authenticate through the existing Hub session.
`open-report` authorizes the exact reference before printing/opening its
credential-free URL; the browser request rechecks access independently.
`open-workspace` validates the authorized handoff response, then opens/prints the
guarded project URL. The browser independently rechecks native workspace/project
access and redirects to `/hub/user/YOUR_USERNAME/lab`. API handoff responses return
that fixed relative native entrypoint, with no bearer capability or arbitrary
origin. Query parameters cannot select a peer, context, client path or redirect.

`search-hubs` is an installed-client operation over the selected project's approved
remote targets. Without an environment filter it queries all of that project's
installed remote environments; it does not query local runtimes or arbitrary URLs.
Each target checks its own saved credential and current native context before its
project search. At most four targets run concurrently, with bounded native transport
timeouts and 1–100 objects per Hub. Installed target uniqueness permits one remote
Hub per project/environment. Separate projects retain separate target selection.
The version-one JSON response has `complete` and ordered `results`; each result
includes project/environment/Hub/origin, the authorized actor where available,
`state` (`available`, `denied`, `unavailable`), a typed native `page`, exact guarded
`links` and a safe `error` code. Failed targets supply no page/object metadata.
Any incomplete result exits nonzero while still returning available Hub results;
callers must not interpret partial discovery as complete. There is no aggregate
permission cache. Opening a result rechecks its own Hub's native permissions.

Search uses a literal case-insensitive substring, at most 200 characters and
1–100 results. A truncated response asks the user to refine the search; no total
count of hidden objects is returned. Discovery supports at most 256 configured
datasets and scans at most 101 matching personal checkpoint references and 101
authorized report publications. Each publication supplies its report and the run
represented by that exact bundle; duplicate identical run references are combined.
Report search matches title or completed run ID. Exact checkpoint/run/report lookup
filters by identifier and requested version before its result window. Invalid requests
return 400, scope denial 403, absent/denied/changed references 404, worker
overload 429 and unavailable authority 503. No stale permission fallback is used.
The optional `kind` filter reads only the selected authority family; dashboard
discovery does not depend on an unrelated publication credential. The all-kind
view returns 503 if an enabled authority is unavailable. Dashboard discovery is
bounded to 101 matching authorized active releases and searches app ID/disclosure.

Dashboard versions bind the release ID, retained payload digest and deployment
generation. Re-activating even the same release invalidates older references.
Inspection verifies the exact native release payload and source closure. Discovery,
handoff, native viewer GET/POST and startup recheck current native user/group,
reviewer and approved underlying data/disclosure authority. Membership in the
project supplies no viewer or data grant. Disabled dashboard support exposes no
dashboard references; an enabled missing authority fails closed.
The handoff pins release/digest/generation on the native viewer URL. Its runtime
redirect uses a session-specific prefix for HTML/assets/API/WebSocket requests;
a replaced session cannot serve the old viewer's paths. Session IDs are context,
not bearer capabilities, and are omitted from project discovery. Existing per-request
and socket authorization remains required. Viewer state is recorded native state,
not a readiness probe; project reads start no backend. Delivered copies cannot be recalled.

Document discovery requires enabled native collaboration support, current native
actor/owner/grants, a ready document and the current restore epoch. Versions bind
the native document/policy, snapshot identity and source digest. Exact older
snapshots are looked up directly, independently of the recent search window.
Restoring disables discovery/opening; a completed restore changes the epoch and
invalidates previous context links. The current native grant is rechecked after
source integrity/canonicalization and before response. Missing/corrupt source has
no newer-snapshot fallback. Preview uses private plain text, `nosniff` and a sandbox
policy; scripts, outputs and metadata do not execute. `open-document` validates
the exact metadata response and opens the guarded project source URL, where the
browser authenticates and rechecks current rights.

Repository reference IDs are retained report publication IDs and their versions
are exact bundle digests. The individually authorized publication metadata supplies
commit/tree identities; opening verifies them against the complete retained source
closure and manifest. There is no source archive download or external repository
opening in this slice. Publication/source-disclosure revoke, expiry or purge hides
these references and denies old links. Search scans at most 101 matching retained
commits and 101 authorized latest notebook snapshots; native view authority supplies
no right to read another user's private notebook home or execution outputs.

Workspace references cover the current user's single private managed workspace
in this Hub/project. Project membership, operator status and shared-source grants
do not expose peer homes/kernels. Search adds at most one own-workspace reference.
Its version binds the exact approved workspace identity/binding and immutable
policy; session transitions and checkpoint updates refresh independently of that
version. A changed approved binding/policy invalidates an older link.

The `workspace` response includes the profile/resource, newest active session or
most recent terminal session and the latest checkpoint's availability. It omits
container/attempt IDs, local paths, credential references/material and source bytes.
The latest checkpoint is the newest native record: if its payload is unavailable,
`checkpoint_state` is `unavailable` and no older checkpoint is presented as latest.
Its `latest_checkpoint` reference is populated only when currently retained and
authorized; `none` means no checkpoint is recorded.

These are recorded native lifecycle facts, not a live process/readiness probe.
Terminal session reasons map to `stopped`; native starting/running/stopping states
remain visible. An expired active session, or one still using an older policy, is
`unavailable`, with handoff returning 409 until native reconciliation.
Production workspace metadata remains inspectable
but the new editor handoff returns 403 and the page omits its launch link.
Browsing, inspection and API handoff allocate no compute, write no lifecycle state
and restore no files. An explicit browser open follows the existing notebook
workflow, which retains authentication, admission, readiness and recovery controls
and may start an authorized stopped workspace through that workflow.

Dataset reference versions bind the registered mapping hash and the current
native governance Rule digest, including owner approval revision and grants.
Full-mapping query metadata rights and valid classification/purpose are required.
A changed mapping, approval or grant can invalidate an old link. Checkpoint
versions are the retained immutable payload SHA-256. Run and report versions are
the native publication bundle SHA-256: the run reference identifies the completed
manifest inside that specific reviewed report. Multiple reports for one run have
distinct bundle versions; old links never select a newer report.

Standalone completed-run registration is explicit and uses the research CLI's
existing individual configuration. `record-run` verifies the native `_SUCCESS`
marker, immutable run prefix, request/artifact inventory and bounded output sizes/
digests before retaining a full validated manifest. The individual needs current
report-disclosure permissions for every input and an owner-approved active
retention policy. The Hub reads the native record through that individual's
publication role and never scans cloud/local storage. Other project members and
`read_published` holders gain no standalone run access; native operator capabilities
retain their existing scope.

The reference ID is the logical run UUID; its version is the exact canonical
manifest digest. This differs from a report-backed run's bundle version. Both can
coexist without substitution. Inspection verifies payload/manifest/index scope and
shows completion times, commit/tree and runtime hash, omitting metrics, parameters,
source paths, output URIs and source bytes. It links at most four currently
authorized reports verified to contain that exact complete manifest. No report
is invented when none is retained. Search scans at most 101 matching authorized
manifests; exact lookup filters ID/version before its result window.

Registration is idempotent for the same individual/run/manifest/policy. A different
manifest or policy cannot replace it; expiry or purge does not permit resurrecting
the same run ID. Current native identity/data-disclosure/project revoke denies
discovery and opening. History records the producer's completion protocol; opening
does not probe mutable output storage or independently attest research methodology.
Native retention/holds/recovery apply. Future runs need explicit registration or
an approved pipeline step invoking it; no automatic historical bucket scan is added.

Discovery returns metadata without metrics, source archives or report bytes.
Report opening verifies the bundle/artifact digests, complete manifest, source
closure and native scope, and rechecks project/publication access before returning
only the selected HTML/PDF. It uses neither report-supplied URLs nor filesystem
paths. Expired or purged report payloads are unavailable. Native publication and
source-disclosure revocation takes effect on the next request; delivered browser
copies cannot be recalled.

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

The run/report extension requires the existing individual publication SELECT and
function grants and the registered governance-authority secret reference in each
`WorkspaceUser`. It opens PublicationStore as that individual and uses its existing
native row security. Resolve only that approved authority secret through the
configured provider; source/audit/controller credentials and ambient password
overrides are not projected into this connection. The Hub already uses these
individual secret references for workspace provisioning. Keep the same approved
authority endpoint, TLS and secret-store access boundaries.

This extension adds no database migration, controller privilege or native
publication-policy change. A missing/revoked credential or unavailable authority
returns 503 rather than a partial or cached discovery response. Existing dataset
and checkpoint exact-reference operations remain independent of publication
credential resolution.
Workspace inspection and handoff also remain independent of publication credential
resolution. The workspace adapter needs only existing native controller reads and
checkpoint-reference functions; it adds no schema or controller grants.
The dashboard extension also adds no migration/grant. It requires enabled native
dashboard authority and **matched Hub and dashboard runtime artifacts** containing
the session-prefix routing changes. Roll them out together under the existing
dashboard qualification procedure; do not mix an updated Hub with an older runtime.
Shared notebook references use existing collaboration controller reads/functions
and forced row security; retained commits reuse the individual publication role.
These adapters add no migrations or grants. Document-only queries remain independent
of publication credentials and do not require collaboration edit permission.

Standalone completed runs need an **explicit additive owner migration** after the
publication bootstrap, using its existing protected owner profile in
`RP_RESEARCH_PUBLICATION_OWNER_CONFIG`:

```bash
python -m jobs.common.research.publication_admin install-runs --login EXISTING_INDIVIDUAL_AUTHORITY_LOGIN
python -m jobs.common.research.publication_admin run-writer EXISTING_INDIVIDUAL_AUTHORITY_LOGIN
python -m jobs.common.research.publication_admin run-writer EXISTING_INDIVIDUAL_AUTHORITY_LOGIN --revoke
```

This extends the native publication kind constraint, adds an immutable run identity
index and a protected registration function. Grant execute only to approved existing
individual publication roles; grant no table-write/owner privilege to researchers
or the Hub. Operations-only identities cannot register runs even with execute.
Base bootstrap/report discovery remain compatible without the migration;
registration then fails safely. Restore destinations containing run records need
the same additive migration. Roll back artifacts or revoke registration execute
while retaining schema/records; do not drop a kind constraint containing live rows.

After provisioning, set `"project_hub": true` in the existing approved `HubConfig`
and restart the Hub through its normal rollout procedure. The flag defaults to
false and adds no routes when false. A true flag without the migration/controller
grant fails closed with 503. The Hub currently requires a root-mounted public
origin; this feature follows its existing `/hub` route contract.

## Verification, rollback and recovery

The [foundation verification record](team001-project-hub-verification.md) and
[run/report verification record](team001-run-report-verification.md)
and [workspace verification record](team001-workspace-verification.md)
and [dashboard verification record](team001-dashboard-verification.md)
and [document/source verification record](team001-document-source-verification.md)
and [installed-context verification record](team001-context-verification.md)
and [completed-run verification record](team001-run-history-verification.md)
state the tested scope and remaining qualification. Local HTTP tests inject a
synthetic authentication result into the actual Hub handlers; deployed login,
proxy routing and client/platform acceptance still require their release gates.
Database calls run outside the Hub event loop with eight worker admissions,
bounded statements and no permission cache. Cancelling a request retains its
admission until its actual database worker exits. Pages escape metadata and use
a nonce-based stylesheet policy; API/pages and error responses use `no-store`.
Report bytes use a separate sandboxed response with scripts, same-origin
authority, forms, remote resources and framing blocked; inline report styles are
allowed. Content hashes and exact bundle versions accompany the response.
An opt-in Chromium replay verifies static HTML rendering and sandbox behavior;
see the extension record for its command. Supported deployed browsers, PDF clients
and native provider login/proxy behavior retain their qualification gates.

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
The [existing staging Hub qualification runbook](team001-staging-qualification.md)
records the selected path, pending target/access information and concrete checks.
