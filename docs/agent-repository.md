# Approved synthetic repository and draft-PR broker

TEAM-003 adapter **1.4.0** adds an explicit GitHub App broker for exact retained
workspace source. The reference remains Codex CLI 0.180.0. Development uses
synthetic GitHub REST fixtures; no live broker repository writes or real App key
were used. Real research/model access remains disabled. This completes the
planned local capability sequence; live/deployed operating acceptance remains.

The owner pins one project repository, one GitHub identity, base branch/commit,
file blob revisions and source-path mapping. The human separately approves the
complete source-only export, observed digests, exact file set, title and PR body.
The broker creates immutable objects, a new `jarvis-agent/ACTION_ID` branch and
one draft PR. It checks the exact one-commit/file diff and current permissions;
it has no branch update, force-push, merge or deployment operation.

## Owner setup

Deploy matching schema/controller/client and runtime artifacts. Existing durable
run installations use the owner migration once:

```sh
python -m jobs.common.agents.admin repository
python -m jobs.common.agents.admin controller REGISTERED_CONTROLLER_LOGIN
```

Fresh installation includes the schema with effect capabilities off by default.
Existing inspection/editing/kernel/run policy shapes and hashes stay compatible.
The controller requires `RP_AGENT_REPOSITORY_PROFILES_FILE`: an owned private
regular JSON file in a private directory. Its `schema_version: 1` body contains
`profiles`, each with `classification: synthetic`, exact `repository`, numeric
repository/App/installation IDs, absolute private `private_key_file`, and fixed
`author_name`/`author_email`. The API origin is fixed to `https://api.github.com`;
REST version is 2026-03-10. Enterprise/custom API origins are not inferred.

The App must be installed on the approved repository. A token is minted for that
repository ID alone, with contents/pull-request write permissions and metadata
read only. Returned permissions and the complete token repository set are checked.
The broker also rechecks the bound GitHub user's current collaborator write
permission. Bind the Jarvis human to that GitHub login explicitly in the protected
owner policy. Keys and installation tokens stay on the controller; ambient Git
credentials, proxies and CA overrides are not fallback mechanisms. Token revocation
is attempted once after use; the receipt reports whether it was confirmed, and
native expiry bounds an unresolved revocation. No token reaches the harness.

Provision a new immutable policy with adapter 1.4.0, active project retention,
`repo.propose`, exact synthetic checkpoint/source paths and a `repository` scope:

- Repository, GitHub login, profile name and canonical complete profile SHA-256.
- Exact base branch and 40-character commit SHA.
- At most eight `paths`: target path, explicit existing `blob_sha` or null for a
  new file, and approved retained `source_path`. Only bounded regular source files
  are supported; dot/config/credential paths, links and executable modes are denied.
- Aggregate `max_bytes`, at most 100 KB. The complete retained proposal also has
  the existing 128 KB bound.

The repository must match the current native project definition. A changing
project/source/session invalidates the grant. Notebook exports reuse the existing
source-only view and remove outputs, attachments, arbitrary metadata and trust
flags. This exports the exact retained checkpoint, with no dirty-home inference.
Make source changes through the approved editing/checkpoint workflow first.

## Prepare and approve

Create a private metadata file containing `title`, optional `description` and the
explicit target `paths` list. The client fetches each currently authorized exact
source, writes a stable private intent and never contacts GitHub directly:

```sh
ctl projects agents prepare-repository CONNECTION /private/pr-metadata.json /private/repository-intent.json
ctl projects agents propose-repository CONNECTION /private/repository-intent.json
ctl projects agents review-action PROJECT ACTION_ID
ctl projects agents approve-action PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256
ctl projects agents perform-repository CONNECTION ACTION_ID
ctl projects agents action-receipt CONNECTION ACTION_ID
```

Review all retained contents and scope before approval. Reuse the intent/operation
ID. Current native identity/project/evidence/source, private profile, App/repository,
GitHub collaborator, observed blobs and base checks precede effects and publication.
An existing operation branch is never overwritten. Success retains the exact
base/commit/branch/draft number and a derived GitHub URL; it does not merge the PR.
Normal GitHub review, CI and protected-branch controls still govern any later merge.

## Unknown outcomes

Partial Git object, branch or draft responses remain uncertain with retained
references and a pending hold. Repeating the operation reads that receipt without
provider writes. There is no automatic retry, rollback, branch deletion or rebase.
The human can read back one existing exact draft using current rights:

```sh
ctl projects agents resolve-repository PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256 --pull-request PR_NUMBER
```

Readback uses scoped temporary authentication and checks the exact draft, base,
author, single commit, file set, contents and regular modes. It makes no repository
changes. Missing drafts, changed bases/diffs/permissions or partial unreferenced
objects remain unresolved for operator review; absence is never treated as proof
that a lost request had no effect. Later base movement still needs ordinary PR
review. The broker does not claim full recovery of every provider-side partial
state. See the [verification record](team003-repository-verification.md).

Matching staging artifacts, login/proxy/supported clients, revocation and full
environment backup/restore remain required once staging access is supplied.
