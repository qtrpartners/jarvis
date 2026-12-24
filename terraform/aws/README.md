# AWS runtime parity

AWS remains **experimental**. P7.1 validates the worker registration contract with
Terraform mocks and the installed AWS SDK/Airflow provider. No native AWS apply,
image execution or operational qualification is implied. See the
[capability matrix](../../docs/provider-capabilities.md) and
[Phase 7 plan](../../PRODUCTION_PLAN.md).

P7.2 adds [explicit bootstrap](../bootstrap/aws/README.md) and
[live environment roots](../live/aws/README.md). This directory is now their
reusable child module; its provider/backend configuration has moved to those
roots. Native acceptance remains open. Do not apply this child directory or
reuse legacy state without the migration review in the live-root guide.

## Required configuration

Use Terraform 1.13.x and a reviewed private variable file. In addition to the
existing bucket/network/notebook inputs, explicitly set `env`,
`application_image`, `resource_admission`, control/feed/notebook AMI IDs and
PostgreSQL minor/CA pins. The live roots supply these through one reviewed
configuration object. This profile example contains placeholders
and must not be applied:

```hcl
env = "stage"
application_image = "123456789012.dkr.ecr.us-east-1.amazonaws.com/research/base@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
application_cpu_architecture = "X86_64"
resource_admission = {
  host        = "admission.example.invalid"
  database    = "admission"
  user        = "jarvis_writer"
  secret_arn  = "arn:aws:secretsmanager:us-east-1:123456789012:secret:stage-admission-ABC123"
  sslrootcert = "/etc/jarvis/trust/aws-rds-us-east-1.crt"
  # secret_kms_key_arn = "arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111"
}
```

The image, secret and optional customer-managed key must belong to the selected
account/region. The image is pinned by digest. Architecture must match that image
and available Fargate capacity; no architecture detection or native qualification
is provided by this input.

The admission profile contains connection metadata and a secret reference. It
always requests PostgreSQL with `sslmode=verify-full` and `initialize=false`.
The secret contains the database credential in the format documented by
[data access](../../docs/data-access.md). The application image must already
contain the public CA bundle at `sslrootcert`; this module does not install it.
Review the bundle's provenance/expiry, image delivery, endpoint certificate hostname,
secret rotation and successful/denied TLS connections before native qualification.

The worker role can read the exact secret ARN. For an optional customer-managed
key, its decrypt permission is constrained to Secrets Manager in the region and
that secret's encryption context. The secret resource policy and KMS key policy
must also permit the intended role; IAM policy presence alone is insufficient.
See [AWS encryption context documentation](https://docs.aws.amazon.com/secretsmanager/latest/userguide/security-encryption.html).

Provision and initialize the ledger separately with a database owner, then grant
the runtime writer only the DML permissions in the
[resource-class guide](../../docs/resource-classes.md). Keep it separate from
Airflow metadata and market data. Private DNS, TCP access, secret endpoints and CA
delivery are reviewed environment prerequisites. Missing/unavailable admission
must fail closed; it must never fall back to process-local quota state.

`resource_admission_profile` is a non-secret Terraform output consumed by
`ctl config render`. Normal Batch definitions receive that same
`RP_RESOURCE_CONFIG`; the controller forwards it to small, medium and large-memory
dispatches. One Fargate definition supports all three through submit overrides.
The optional research-analysis target retains a separate reviewed profile and
research identity; provision its exact secret/data permissions separately.

## Existing environment migration and release ownership

The old AWS root used a mutable `latest` worker image and ignored the entire
`container_properties` JSON value. That also hid admission, role, network and
environment drift. This increment removes that ignore rule. Existing environments
must supply the reviewed current image digest and ledger inputs before planning.

Pause concurrent release/configuration writers, capture the current accepted
definition/revision and its image, then review the Terraform plan. Keep
`application_image` aligned with each accepted `ctl` promotion before subsequent
Terraform changes: otherwise a configuration apply can register a revision with
an older image pin. AWS registration creates immutable revisions; retain the prior
compatible definition/image/configuration for rollback and verify which revision
the scheduler actually submits. Do not apply a revision merely because the plan
is valid.

Legacy `ctl` deployment selects the latest active definition by name. Its new
registration helper preserves supported single-container Fargate settings, changes
only the image and rejects unknown/nonempty alternative-backend settings. It uses
a mode-0600 ephemeral request file rather than putting definition JSON on the
command line. [AWS's registration schema](https://docs.aws.amazon.com/batch/latest/APIReference/API_RegisterJobDefinition.html)
is validated by the installed SDK tests. Exact accepted-revision selection,
serialized promotion and native rollback are still P7.3 requirements.

## Validation and next native gate

```sh
terraform -chdir=terraform/aws init -backend=false
terraform -chdir=terraform/aws validate
terraform -chdir=terraform/aws test
uv sync --frozen --extra dev --extra aws
uv run --frozen pytest -q tests/test_ctl/test_aws_batch.py tests/test_dags/test_aws_batch_contract.py tests/test_dags/test_providers.py
```

These commands use mocks/fixtures and require no AWS account. Native P7.2 needs
an approved staging account/role/profile, budget and private environment inputs.
Exact account-owned host pins now replace dynamic host selection; the pinned
offline host recipe still needs a native build and qualification. Use the live
roots and [native cases](../../docs/aws-staging-contracts.md) to qualify restricted
dispatch/tagging, storage, secrets, private logging, all class envelopes, database
admission, image pulls and output verification from their real identities.

P7.3 operations, exact Batch revision ownership, scheduled canaries and isolated
recovery are described in [the AWS operating guide](../../docs/aws-operations.md).
Use the explicit environment operations root and a separately reviewed saved plan.
