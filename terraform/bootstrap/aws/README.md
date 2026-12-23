# AWS account bootstrap

This is the first P7.2 apply boundary. It provisions an environment-specific
versioned/encrypted state bucket and key, immutable ECR repository, an account cost
monitor, a repository/environment-scoped GitHub publisher and an SSM-only host
builder instance profile. It creates no instances, databases, networks or Batch
jobs. It sends no notifications and creates no budget actions.

Use a named, browser-authenticated operator profile and a reviewed private input
file. `allowed_account_ids` rejects credentials for another account. A dedicated
GitHub environment must be restricted to main and the accepted reviewer before
the OIDC role is created. Reuse the account's existing GitHub OIDC provider for
additional environments rather than attempting to create duplicate providers.

Before planning, read the repository's current subject configuration with
`gh api repos/OWNER/REPO/actions/oidc/customization/sub` and record its exact
`sub_claim_prefix` as `github_oidc_subject_prefix` in the private input file.
GitHub.com can emit an immutable prefix such as
`repo:OWNER@123/REPO@456`; a name-only trust will reject that token. The module
accepts only an exact prefix matching `github_repository`, then adds its fixed
environment context. It retains the STS audience and one-hour session boundary.
Null preserves legacy name-only behavior for existing configurations; do not
assume a repository uses that format. Keep immutable subjects enabled and match
the observed IDs. See [GitHub's OIDC reference](https://docs.github.com/en/actions/reference/security/oidc).

```sh
AWS_PROFILE=jarvis-stage terraform init
AWS_PROFILE=jarvis-stage terraform plan -var-file=/private/path/bootstrap-inputs.json -out=/private/path/bootstrap.tfplan
```

Initial state must use an explicit local backend in a private directory outside
Git. Generate an ignored `backend_override.tf` containing:

```hcl
terraform {
  backend "local" {
    path = "/private/operator/path/bootstrap.tfstate"
  }
}
```

Only apply an approved saved plan from the exact reviewed source/configuration.
After bootstrap, replace that override with `terraform { backend "s3" {} }` and
use `terraform init -migrate-state` with the emitted backend configuration,
changing its key to `jarvis/<env>/bootstrap.tfstate`. Preserve the platform key
`jarvis/<env>/platform.tfstate` for the separate live root. Confirm remote state
versioning, encryption, lock cleanup and an idempotent plan before considering
bootstrap complete. Never delete the only local recovery state during migration.

State/ECR/key destruction is protected. A later cleanup requires a separate
review; cancellation of a workload test does not authorize deleting state or
backups. The enabled key rotation and retained images/state incur ongoing costs.
AWS Budgets is an account-wide visibility threshold, including pre-existing
resources, and is not a hard spending cap. Supply a priced estimate and explicit
cost/retention approval before apply.

Use [the AWS live roots](../../live/aws/README.md) for platform deployment.
The bootstrap root deliberately manages no application credentials, secret
versions, administrator-user grants or production service promotion.
