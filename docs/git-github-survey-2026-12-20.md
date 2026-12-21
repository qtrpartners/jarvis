# Git and GitHub functionality in Jarvis

Historical survey, 2026-12-20. Subsequent project-plan updates govern delivery.
Credential placement is now the selected external broker in
[ADR 0003](adr/0003-external-research-github-broker.md) and the
[broker delivery plan](git-github-broker-plan.md); alternative recommendations
below remain survey history, not the current selected design.

Surveyed 2026-12-20. Recommendation: build on existing Git and GitHub automation,
add a small researcher-facing Git/GitHub workflow, and offer JupyterLab Git as
an optional UI. Keep research source control separate from deployment authority.

## Existing implementation and gaps

Inspected Jarvis cached upstream `f60a51221a88234d0a863cd54c97006ab8a6430c`
and the local `docs/mos-notebook-integration` planning worktree. This survey
did not fetch remote branches, inspect live GitHub account configuration, install
extensions, run authenticated API calls, or change project plans.

Already present:

- `docker/Dockerfile` installs Git. The image runs as UID 50000 in `/app`;
  research files are mounted separately at `/data/notebooks`.
- `docs/notebooks.md` recommends a private `research-notebooks` repository,
  individual authentication, explicit pull/push and retained commit identities.
  It prohibits credentials in the image, configuration or notebook volume.
- `ctl/commands/_util.py` derives Git SHAs and checks dirty source for image
  identity. `ctl shell notebook` opens a container shell; it is not a research
  repository workflow and should not imply the correct Git working directory.
- GitHub Actions handle CI, staging publication, image/provenance verification,
  desired-state PRs, production promotion and rollback. `scripts/gcp_promotion.py`
  implements a concrete GitHub API proposal/review flow.
- `config/github-apps.toml` separates the CI reader (`jarvis`, read) from the
  release bot (`jarvis-live`, contents/PR write). The boundary auditor and its
  tests reject additional repositories/permissions.

Missing from the inspected manifest/CLI: a researcher-facing Git command group,
GitHub CLI installation in the shared image, JupyterLab Git, Jupytext and nbdime.
Marimo and its Mos authoring integration remain planned in the prior plan update.
Live GitHub rulesets and actual App installations were not audited here.

## Options and fit

| Option | Functionality | Jarvis integration | Assessment |
|---|---|---|---|
| Git CLI + GitHub CLI (`gh`) | Local branches, status, diff, commit, fetch/push; GitHub PRs, reviews, issues and check status | Use the research checkout through a human host session; install a pinned `gh` in operator tooling, or explicitly qualify an interactive container setup | Best foundation; serves Jupyter and marimo equally |
| JupyterLab Git | Browser Git panel for staging, history, commits and remote operations | Lock `jupyterlab-git`, validate server/frontend extensions and credential delivery inside the Jupyter container | Best optional browser experience; does not provide a complete GitHub PR workflow |
| Thin `ctl research git` / `ctl research github` commands | Consistent project selection, status, notebook checks, branch/push and PR/check workflows | Add Typer commands wrapping installed Git/`gh` with explicit arguments and bounded output | Best Jarvis-specific addition once the basic session/auth path works; proposed, not implemented |
| VS Code Remote SSH | Existing editor Git UI and GitHub extensions next to remote source | Connect through existing SSH/IAP access, open the real host checkout and qualify UID permissions | Useful optional power-user path; extra client/server tooling, no new browser service required |
| GitHub Actions + narrowly scoped GitHub Apps | Noninteractive PR creation, validation and promotion | Extend the existing architecture; use a separate research bot if research automation is required | Best automation path; do not expand/reuse the production release bot for notebooks |
| GitHub MCP for Mos/agents | Agent access to GitHub repository, issue, PR and Actions APIs | Host-owned adapter with explicit repository/tool selection and bounded operations | Later optional integration; does not replace local Git or Mos's trusted integration broker |
| nbgitpuller | One-way distribution of templates/example notebooks | Separate teaching/example workspace if needed | Poor fit for an actively authored two-way research repo; not the primary sync mechanism |

JupyterLab Git currently targets JupyterLab 4+ and Git 2+, nominally matching
Jarvis's JupyterLab requirement; frozen compatibility still needs testing. Its
backend executes in the server environment, so host authentication does not
automatically authenticate the container. Its documentation describes HTTPS
credential caching and separately configured SSH. See the
[project documentation](https://github.com/jupyterlab/jupyterlab-git).

GitHub CLI provides [PR creation](https://cli.github.com/manual/gh_pr_create)
and [check status](https://cli.github.com/manual/gh_pr_checks). These complement
local Git. For [Remote SSH](https://code.visualstudio.com/docs/remote/ssh), account
for server installation and shared-file permissions; opening a remote checkout
does not synchronize an independent local checkout.

GitHub's [MCP server](https://github.com/github/github-mcp-server) supports tool
selection and read-only configuration. Use actual repository/token permissions
as the access boundary as well; hiding tools does not narrow a credential's
permissions. A later Mos adapter must preserve existing provider, execution,
spending and no-replay controls. It has not been qualified for Jarvis here.

[nbgitpuller](https://nbgitpuller.readthedocs.io/en/latest/) is explicitly intended
for pulling/distributing content and advises against mixing its behavior with
ordinary push-based Git authoring.

## Notebook source and review

- **Marimo:** track native `.py` source and the research package. Text diffs are
  natural, but a successful merge still needs cell/dataflow checks and clean
  execution. Keep cache/state/output outside the clean candidate checkout used
  by Mos. See [marimo's Git/file-format guidance](https://docs.marimo.io/faq/).
- **Jupyter:** use Jupytext text pairing where appropriate, output/metadata hygiene,
  and nbdime when reviewing/merging `.ipynb`. Pairing needs an explicit save/sync
  policy when both representations change. See [Jupytext FAQ](https://jupytext.readthedocs.io/en/latest/faq.html)
  and [nbdime](https://nbdime.readthedocs.io/en/stable/).
- Keep datasets, generated reports and large artifacts in Jarvis object storage;
  record immutable references/checksums in research manifests. Git holds source
  and small synthetic fixtures. This preserves the existing storage model.
- Configure human diff/merge tools in their intended research environment.
  Mos's restricted Git broker rejects attributes/external diff behavior; do not
  assume a Jupyter/nbdime repository configuration can be inherited by that broker.
  Keep clean staging and the reviewed publication boundary explicit.
- Source control is not notebook-volume backup. Preserve persistent-disk/EFS
  recovery and Git recovery as separate checks.

## Credential placement is the main design decision

**Recommended first slice:** run Git/`gh` in a human OS session against the
research checkout on the notebook host. The browser container sees the files,
but no new credential mount is needed. Qualify group ownership/ACLs for UID 50000
without broad recursive permission changes. Host image/tool installation and
secure session storage must be made explicit; they are not established by the
current container image.

Use an existing secure OS credential facility or an explicitly scoped temporary
session mechanism. Do not assume a Linux VM/container has a usable keychain:
[`gh auth login`](https://cli.github.com/manual/gh_auth_login) can fall back to
plaintext storage. Ordinary CLI login is not automatically restricted to a single
research repo; inspect actual account/token permissions. Never copy the whole
host `.ssh` or GitHub config directory into the notebook volume.

If browser push/pull is required, qualify a deliberate per-session credential
helper or agent socket accessible to the Jupyter process, with cleanup at session
end. A mounted SSH-agent socket avoids copying a private key but grants signing
use to processes that can reach it. Notebook code sharing that identity can use
the same access; the UI does not provide per-notebook authorization. Keep the
initial single-user model and choose a credential/identity with the intended
repository scope. Do not forward a broad personal agent by default.

For automated writes, use a separate selected-repository research GitHub App and
mint a token outside notebooks, limited to the operation's required contents/PR
permissions. Keep the App key with existing protected automation custody. GitHub
documents repository/permission narrowing and one-hour installation-token expiry
in its [installation-token guide](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app).
Production schedulers/feed/jobs continue consuming reviewed artifacts and image
digests without GitHub credentials or runtime `git pull`.

## Suggested delivery sequence

1. **One private project, human session.** Qualify Git/`gh`, authenticated access,
   explicit project directory, UID ownership and remote allowlist. Demonstrate
   branch → inspect exact changes → explicit-file staging → commit → push → draft
   PR → CI checks. Use the real mounted research source and a synthetic fixture.
2. **Notebook-aware review.** Lock and qualify Jupytext/nbdime for Jupyter; use
   native format checks for marimo. Validate selected staged content and reject
   unwanted outputs/secrets. Do not rely solely on optional local hooks: add CI.
3. **Thin Jarvis integration.** Add project-scoped status/diff first, then explicit
   branch/commit/push/PR commands. Return repo/root, branch, HEAD, dirty/conflict
   state, upstream and PR/check references. Preserve exit codes; handle `gh`'s
   pending-check state explicitly. Use shell-free argument arrays and input limits.
4. **Optional Jupyter panel.** Add JupyterLab Git only after session credential
   access works. Test staging/diff/commit/push in-browser, conflict handling,
   restart/logout and no credential persistence to the data volume.
5. **Mos integration and automation.** Reuse MJI/JPR notebook publication contracts;
   add independently scoped GitHub PR/status operations if requested. Qualify
   explicit GitHub tools or MCP later. Retain existing deployment promotion gates.

Commands such as `ctl research git status` and `ctl research github pr create`
are design proposals, not available CLI commands. A thin wrapper is preferable
to maintaining a new Git implementation or building a full GitHub web application.
For a small command surface, invoke established Git/`gh`; consider a Python Git or
GitHub library only when the required integration has a concrete benefit.

## Acceptance and failure cases

The minimum usable slice should prove:

- A user can create a branch, inspect changes, commit only selected source,
  push and open a draft PR from the mounted research repo.
- Jupyter and marimo source checks execute against the exact PR revision and
  do not require production datasets or credentials.
- Wrong repository/remotes, expired credentials, detached HEAD, dirty/concurrent
  source, conflicts and rejected/non-fast-forward pushes produce clear errors
  without force pushing, resets or silent merges.
- An offline user can still inspect local history and commit; remote actions
  report connectivity failure without discarding local work.
- A browser save or Mos publication cannot silently race a branch switch/pull.
  Serialize operations and stop on changed expected source/revision.
- After a lost PR-create response, inspect the known repo/head/base before trying
  again. Do not automatically duplicate an uncertain remote write.
- Notebook/container restart preserves source and Git history. Host replacement
  restores the volume without resurrecting a persisted GitHub credential.
- Research access cannot open production promotion paths; the existing reader and
  release-bot repository scopes stay unchanged.

No package/version compatibility, end-to-end browser flow, credentials, GitHub
ruleset, or cloud deployment was tested in this survey. The next smallest useful
change is the human-session Git/`gh` fixture workflow, followed by notebook diff
support and a small Jarvis command layer.
