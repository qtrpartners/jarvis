# Explicit AWS environments

Deploy only through `dev`, `stage` or `prod`. Each fixes its environment and S3
state key; the provider rejects other accounts. Bootstrap state/identity/ECR first
with [the standalone root](../../bootstrap/aws/README.md). The reusable
`terraform/aws` child module no longer owns a provider or backend configuration.
AWS remains experimental; these roots and their mock tests do not qualify native
execution or production operation.

Deploy the separate `network` root before building hosts: it takes only network,
account, environment and future bucket names, with state key
`jarvis/<env>/network.tfstate`. Its non-secret `network_contract` output becomes
`configuration.network` in the application root. This breaks the dependency
between building qualified private host images and deploying instances that
require those images. Application roots never create or silently duplicate that
network, and reject a handoff for another environment/account/region.

An optional `data_access_profile` carries the same generic cloud/local database
plugin contract into controller rendering and normal workers. Explicit
`data_access_secret_arns_by_role` grants only the named job/feed/notebook/research
readers access to approved AWS database secrets; there are no grants by default.
Cross-account resource policy, customer-key access and private source connectivity
remain explicit owner responsibilities. Control's new data access is limited to
synthetic `integration/` outputs for the contract verifier, not market-data input.

The private `configuration` input is a typed object validated by
`terraform/aws/environment`. It requires account/region, two AZs, a reviewed private
VPC CIDR, four distinct `jarvis-<env>-` buckets, exact account-owned host AMIs,
an ECR image digest, PostgreSQL minor/CA pins and an immutable-image CA path.
Defaults select x86_64 hosts to match the current image build architecture.
Production also requires durable EFS notebooks; stage/dev may leave EFS disabled.
No image or host reference defaults to latest.

```sh
AWS_PROFILE=jarvis-stage terraform -chdir=terraform/live/aws/stage init -backend-config=/private/path/stage-backend.hcl
AWS_PROFILE=jarvis-stage terraform -chdir=terraform/live/aws/stage plan -var-file=/private/path/stage-inputs.json -out=/private/path/stage.tfplan
```

The network has two private /24 subnets, no internet/NAT default route and private
Batch, ECR, logs/metrics, secrets, SSM and STS endpoints. S3 gateway policy allows
the owned storage boundaries plus the explicit AWS ECR layer bucket. Workload
security groups include the S3 gateway prefix list; notebook data IAM still denies
market-file reads. Review CIDR overlap and endpoint costs before provisioning.

Metadata and admission use separate protected, encrypted RDS instances with
managed owner credentials. The admission writer secret initially has no value.
Application roles receive only their exact runtime secrets; no deployed role
receives the database owner's secret. Airflow config secrets are named beneath
the environment-specific prefix emitted to `ctl config render`.

Use `python -m ctl.aws_sql --kind admission|metadata --account-id <id>
--contract <private-json> --profile <operator-profile> --receipt <new-private-path>`
from an approved operator connection to private SQL. The contract is the matching
Terraform initialization output. The initializer checks STS and native RDS
identity/encryption/private access, uses verify-full TLS, initializes schema and
grants the runtime role. Secrets are staged before SQL changes and promoted only
after commit; retries reuse pending/current values. The admission role cannot
create schema, delete attempts or change CPU/memory charge columns. Metadata gets
the DDL permission required by the separate Airflow migrator. Owner initialization
does not itself authorize a migration, notification or business schedule.

Credentials never enter Terraform variables/state, CLI arguments or receipts.
Keep database/server audit output private: standard password verifiers and owner
operations are sensitive. Before qualification, exercise role permissions and
TLS hostname/CA failures from actual worker identities. The bundled AWS RDS
us-east-1 public CA is pinned in `config/trust`; other regions require a reviewed
bundle and image path before deployment.

Build compatible immutable hosts with [the pinned offline recipe](../../../packer/aws/host/host.pkr.hcl).
Its exact Amazon Linux 2023 source AMI must already support SSM; all RPM
dependencies, Compose and AWS CLI artifacts must be supplied in a reviewed bundle
with exact hashes/versions. The recipe has no network package fallback. A recipe
syntax check is not a qualified AMI. Capture the manifest and perform a real
replacement/boot/image-pull/control-health check before native acceptance.

Run [the native contract cases](../../../docs/aws-staging-contracts.md) only in a
fresh approved window. Keep regular business schedules paused. Provider-native
promotion, continuous observability and recovery acceptance remain P7.3.

## Existing AWS state migration

Existing deployments must not reinitialize/apply the old root blindly. Pin the
current image, host AMIs, PostgreSQL minor/CA and resource-admission configuration.
Move/review existing state into the chosen live module addresses before applying;
changing the module path without state migration would propose duplicate assets
or replacement. ECR resource count addresses have explicit moved blocks, but
transferring repository ownership to bootstrap also requires reviewed state moves.
Never let two states manage the same repository.

For existing managed EFS, import the primary NFS ingress rule into
`aws_vpc_security_group_ingress_rule.notebook_efs_primary[0]` before applying the
move from inline ingress. The notebook now has explicit NFS egress to that mount
security group; review the planned rules and preserve existing clients.

The old random database password and password-only secret layout are replaced by
managed owner credentials and separately initialized runtime secrets. That is an
explicit credential/schema migration for an existing environment. Preserve the
old state, secret versions and recovery path until validated cutover; do not apply
these changes to the pre-existing unrelated RDS instance found during discovery.
