# End-to-end staging GitHub OIDC sign-in

Use `staging OIDC sign-in` to accept the GitHub-to-GCP authentication path before
an application image, VM, database or batch job is available. This is separate
from the release-dependent [staging integration gate](staging-integration.md).

## Run

1. Merge the reviewed workflow and probe into `main`, with CI passing.
2. Dispatch `.github/workflows/staging-oidc.yml` with ref `main`.
3. The named reviewer approves the deployment to the protected `staging`
   environment. Do not bypass or remove that protection to run the test.
4. Inspect the workflow and its `staging-oidc-RUN-ATTEMPT` artifact.

The workflow uses the existing `GCP_STAGING_*` project, region, data bucket,
federation provider and integration service-account variables. It rejects other
repositories, refs, environments and service-account roles. It requests a
five-minute OAuth access token through the existing GitHub OIDC provider, without
a service-account key or generated credential file. The token exists only in the
probe step's environment; it is never a URL parameter, log value or artifact.

## Acceptance

The probe makes four read-only HTTPS requests with that token:

| Check | Expected result |
|---|---|
| Read the staging project | HTTP 200; project ID and number match the provider |
| Read its `research` Artifact Registry repository | HTTP 200 |
| Read a nonexistent synthetic object under `integration/staging_probe/` | HTTP 404 after authorization |
| Read a nonexistent synthetic object outside the permitted prefix | HTTP 403 |

There are no object writes, IAM changes, image publications or workload launches.
The expected 404 is deliberate: it distinguishes an authorized request for a
missing synthetic object from an authorization failure without creating a canary.
An unexpected success on the forbidden path fails acceptance.

`evidence/staging-oidc.json` must have `status: pass`, with every check passing,
and must identify the source commit, workflow run, actor, project, provider and
service account. HTTP response bodies and bearer tokens are not retained.
Evidence artifacts are retained for 90 days. Auth-action failures may occur
before a probe report exists; the workflow must still fail rather than claiming
acceptance from missing evidence.

A failed exchange should be investigated against the exact repository/owner IDs,
`main` ref, staging environment, provider mapping and service-account federation
binding. A failed API read requires checking its scoped IAM grant. Do not broaden
permissions, weaken the provider condition, or substitute local user credentials
to turn the acceptance result green.

This test qualifies sign-in and the stated read boundaries. Application-image
publication, scheduled jobs, recovery drills and host/database operations retain
their own acceptance gates.
