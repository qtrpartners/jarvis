# Pending PR source integration — 2027-01-01

The owner requested merging the open PRs. This rollup preserves all 13 original
head commits and validates their combined tree through the protected main branch.
Source integration is separate from production release and cloud qualification.

## Included revisions

| PR | Original head | Scope |
|---|---|---|
| #173 | `0e8fc2465affde94d82cd5f361db3395182e11b6` | Block unsafe cold maintenance and prepare inert repair rehearsal |
| #174 | `b8f264ec0cc80ebcc4b18b50e6ffdc9024e83aa5` | Implement real GCP repair adapter and independent supervisor |
| #177 | `715ea4a78c2cfab0b4c5fe1713c609dd07f0896e` | Prepare disposable original-host repair and activation rehearsal |
| #180 | `5cc39d4cb49c0c907d791be07669c11afbff0314` | Fix UX-007 shell/log status and UX-008 onboarding consistency |
| #181 | `0f3a217c15f8fd9a6272d3a5c5b97269a04596c1` | Prepare corrected disposable-copy recovery qualification |
| #182 | `9a84b23d239603b247492930514b631a13e10027` | build(deps): bump actions/create-github-app-token from 3.3.0 to 3.5.0 |
| #183 | `6a0ae6a424dde43434240cfaa9bf97f1e4a7f820` | build(deps): bump anchore/sbom-action from 0.24.3 to 0.24.4 |
| #184 | `b54021d6c05279556cda4e11957b36b86536875a` | Add packaged Jarvis startup with safe context and diagnostics |
| #185 | `2a34f6c00926cf4bf10b7a7c2f4bb309395ff882` | Fix helper prerequisites and final cleanup asset checks |
| #186 | `de07931220634893224fffcb8072646b8f0292ed` | fix: wait for acknowledged disposable account visibility |
| #189 | `d2c880107d3580c6b3a0ba84eb0a538063d0b87f` | UX-003: open managed JupyterLab and Marimo from installed startup |
| #190 | `7752da27580f6f7ddbc7eb7e06af762ed9da3193` | Qualify Docker29 image-store and bounded guest-readiness recovery |
| #191 | `73421ebd26c1b5f90eb4e55fde07b757867db309` | Plan local/shared-file and Excel data ingestion |

## Review and conflict resolution

The existing source review of recovery #173/#174 remains applicable to its
original scope. Later recovery source retains exact task/resource identities,
one-use packets, bounded read-only visibility waits, independent containment,
closed production gates and explicit failed/unknown historical outcomes. Their
expired packets are evidence, not authorization to execute them.

The startup stack retains read-only production inspection, owned local lifecycle,
private credentials, current-authority checks and credential-free browser handoff.
The file-ingestion change is a plan and enables no adapter. Dependency updates
retain immutable pins and existing permissions; both action release pins were
resolved through the upstream GitHub tag objects during integration.

The only merge conflict was `.github/workflows/host-cli.yml`. Resolution keeps
all maintenance provenance, cloud/copy/readiness tests, the full native host suite,
Windows timing diagnostics, and the real installed-startup check. No check was
removed. The GitHub App policy test now checks the reviewed v3.5.0 immutable SHA;
its separate credential/permission/protected-environment assertions remain intact.
This fixes the deterministic failure on #182. Its separate collaboration 409
failure remains historical pending combined-tree native validation.

## Validation and remaining gates

The combined tree must pass all 50 protected main checks and the additional
Docker29 strict image-store recovery job before merge. Local results and the
integration PR retain current evidence. Existing per-PR green checks do not
substitute for combined-tree checks.

Maintenance copy/application recovery remains unqualified. This merge does not
start a paid phase, original host, cloud job, migration, registry publication or
production rollout, and it does not close the critical finding or DASH-006.
Production activation still requires its separate frozen review and approval.
