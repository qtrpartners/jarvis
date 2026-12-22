# GCP identity and GitHub federation

Jarvis uses eight user-managed service accounts in every GCP environment, with a
separate application promoter in production. Compute
Engine and Cloud Run workloads never use a Google-managed default service
account, and no service-account key is created.

| Identity | Purpose | Effective access |
|---|---|---|
| `research-ENV-deployer` | Terraform plans and applies | Reviewed infrastructure-admin roles; may attach the four runtime identities |
| `research-ENV-ci` | GitHub Actions image publishing | Artifact Registry writer on the `research` repository only |
| `research-ENV-recovery` | Non-production recovery drills | Staging/dev recovery permissions; no production trust or grants |
| `research-ENV-integration` | Staging success/failure validation | Staging-only ephemeral batch jobs, probe output, and integration logs |
| `research-prod-promoter` | Protected production application releases | Managed VM login/power, runtime actAs, one image repository, and the existing batch job; no infrastructure administration |
| `research-ENV-control` | Airflow scheduler and API | Execute the one Cloud Run job with per-task overrides, Cloud SQL client, log-object administration, its database secret, image pull |
| `research-ENV-job` | Cloud Run batch execution | Data and scratch object administration; image pull |
| `research-ENV-feed` | Append-only feed ingestion | Object creation and image pull; no read, overwrite, or delete |
| `research-ENV-notebook` | Interactive research | Data-object read, scratch-object administration, and image pull |
| Named operator users/groups | Human VM operations | OS Admin Login, IAP tunnels restricted to port 22, instance start/stop, and actAs only on the three VM identities |

Terraform's native policy tests assert the exact account set, workload
attachments, project and resource roles, GitHub trust condition, and forbidden
broad roles. They run in CI without cloud credentials.

## Production application promotion

The promoter is separate from the Terraform deployer, image-build CI, and runtime
identities. Its OIDC binding uses the production pool's exact repository ID,
owner ID, `production` environment, and main ref. The protected production job
must receive approval before exchanging that credential.

The promoter can read instance/operation metadata, use IAP on port 22, log in with
sudo and start/stop the three managed VMs, act as the four application identities,
write the production image repository, and update/execute the existing batch job.
It cannot create/delete jobs, administer Cloud SQL, change IAM, enable services,
modify networks, or apply Terraform. Host sudo is application deployment
authority and belongs behind the production approval gate.

Staging can explicitly grant a production promoter `roles/artifactregistry.reader`
on its image repository using `artifact_promotion_readers`. This grants no staging
data, scratch, logs, secrets, VM access, or runtime impersonation. Keep the list
empty until the exact production identity exists and its principal is reviewed.
The production state bucket needs a separate read-only grant for configuration
rendering; never add the promoter to state writers or Terraform-deployer
impersonators. These permissions do not approve an application release.

## Initial identity handoff

The deployer account cannot create itself. Perform this one-time sequence with a
named bootstrap administrator:

1. Copy the appropriate `.env.live.example`, fill every placeholder, and keep
   both impersonation variables commented out.
2. Obtain immutable GitHub IDs without storing a token in the env file:

   ```bash
   gh api repos/OWNER/REPOSITORY \
     --jq '{repository_id: (.id|tostring), owner_id: (.owner.id|tostring)}'
   ```

3. Set `TF_VAR_deployer_principals` and `TF_VAR_operator_principals` to named IAM
   members. Prefer managed groups, for example `['group:platform@example.com']`;
   never use `allUsers` or `allAuthenticatedUsers`. Operator users must belong
   to the same Google organization unless an organization administrator also
   grants `roles/compute.osLoginExternalUser`.
4. Run `scripts/gcp-live.sh ENV plan` and `apply` as the bootstrap administrator.
5. Add `serviceAccount:research-ENV-deployer@PROJECT_ID.iam.gserviceaccount.com`
   to the state bootstrap stack's `state_writer_principals`, review, and apply that
   change.
6. Set `TF_VAR_deployer_service_account` and
   `GOOGLE_BACKEND_IMPERSONATE_SERVICE_ACCOUNT` in `.env.live`. Routine
   infrastructure operations use short-lived deployer credentials. Do not set
   `GOOGLE_IMPERSONATE_SERVICE_ACCOUNT` globally: the separate billing provider
   retains the named billing administrator's ADC for budget operations.

The deployer is privileged by design. Grant impersonation only to a named group
or emergency automation principal, review the membership independently, and do
not grant it to GitHub CI.

Operator access is deliberately separate. Operators receive no Compute Admin
role: a small project custom role permits only instance start/stop, while OS
Admin Login and a port-22 IAM condition constrain SSH through IAP. Host-level
administration is explicit because deploying or operating Docker is already
root-equivalent; ordinary OS Login would make the supported systemd workflow
inoperable without meaningfully reducing that authority. Because an SSH
session can use the VM's metadata-server identity, OS Login also requires
`roles/iam.serviceAccountUser` on the attached control, feed, and notebook
accounts. Jarvis grants that role on those three accounts only. Google documents
these requirements in its [OS Login setup guide](https://cloud.google.com/compute/docs/oslogin/set-up-oslogin).

## GitHub Actions trust boundary

Each environment owns a separate Workload Identity Pool and provider. Admission
requires all of the following claims to match:

- the exact `owner/repository` name;
- the immutable numeric repository and owner IDs;
- the GitHub environment (`development`, `staging`, or `production`); and
- `refs/heads/main`.

The service-account binding additionally selects the immutable repository ID.
Using numeric IDs prevents a deleted or renamed account from being impersonated
by someone who later claims the old name. Google also requires a provider
attribute condition for shared issuers such as GitHub. See Google's
[deployment-pipeline federation guide](https://cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
and GitHub's [OIDC claim reference](https://docs.github.com/en/actions/reference/security/oidc).

Create the `production` GitHub environment before enabling publishing. Restrict
it to `main`, require reviewers, prevent self-review, and define these environment
variables from the production Terraform outputs:

| GitHub environment variable | Value |
|---|---|
| `GCP_PROJECT_ID` | Production project ID |
| `GCP_IMAGE` | `REGION-docker.pkg.dev/PROJECT_ID/research/base` |
| `GCP_WIF_PROVIDER` | `github_oidc.workload_identity_provider` |
| `GCP_CI_SERVICE_ACCOUNT` | `github_oidc.ci_service_account` |

These are identifiers, not credentials, so repository/environment variables are
appropriate. The dedicated release workflow requests `id-token: write` only after
read-only CI succeeds on `main`, then exchanges the GitHub OIDC token for
short-lived Google credentials inside the protected `production` environment. Do
not create a JSON key or store one as a GitHub secret. See the
[CI and release trust-boundary runbook](release-automation.md); add dedicated
protected jobs before using the dev or staging providers.

After apply, verify the configured values with:

```bash
scripts/gcp-live.sh prod output
terraform -chdir=terraform/gcp test
```

## Managed log-view policy changes

The deployer uses Logs Configuration Writer for descriptors and log-view
configuration. Google documents `logging.views.setIamPolicy` separately from
that role in the [Logging permission catalog](https://docs.cloud.google.com/iam/docs/roles-permissions/logging).
Jarvis adds a custom role containing only that mutation permission, conditioned
to the exact `jarvis-canary` and `jarvis-research` views in its project. Runtime
workloads keep view-scoped read grants; no general Logging Admin role is added.
The canary runtime account separately grants serviceAccountUser only to the
platform deployer so it can create/update the dedicated job definition.
