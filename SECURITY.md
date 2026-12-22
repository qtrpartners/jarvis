# Security policy

## Reporting a vulnerability

Do not open a public issue for a suspected vulnerability, credential exposure,
customer data, infrastructure identifiers, or exploit details.

Use GitHub's private vulnerability reporting feature on the repository's
**Security** tab. If it is unavailable, contact the repository owner through
their GitHub profile and request a private communication channel. Include the
affected revision, impact, reproduction steps, and suggested mitigation when
possible.

Internal response and remediation deadlines begin when Jarvis receives an alert
or the maintainer receives a credible report; they do not imply continuous
monitoring of external submissions. Critical findings require assessment within
4 hours, containment within 24 hours, and verified remediation within 72 hours.
Active exploitation and credential exposure use the same urgency; exposed
credentials must be revoked/rotated immediately. High findings require remediation
within 7 calendar days, medium within 30, and low within 90. The
[release policy](docs/release-policy.md#vulnerability-response-deadlines) defines
clock rules, escalation, service withdrawal, and restricted exceptions.

## Supported versions

Jarvis is pre-1.0 and supports only the latest revision of `main`. Older commits
and downstream forks do not receive security updates.

## Repository and secret handling

- Never commit `.env`, Terraform variables or state, private keys, cloud
  credentials, database dumps, or sensitive notebook outputs.
- Use attached workload identity and the provider's secret store in production.
- Keep Terraform state encrypted, versioned, locked, access-logged, and private.
- Clear sensitive notebook outputs and metadata before publication.
- If a secret reaches Git history, revoke or rotate it first. A later deletion
  does not remove the exposure.

## Dependency and image updates

Updates must pass lint, type checks, tests, Terraform validation, and all three
provider image builds. Production deploys resolve source SHA tags to immutable
image digests and promote the staging-accepted digest without rebuilding;
`latest` is only a build-cache hint.

Pull requests scan locked dependencies, repository secrets, infrastructure
configuration, and every provider image. Fixed high or critical findings block
merging. Each image build also emits an SPDX JSON SBOM retained with CI evidence.
Pull-request workflows have read-only repository access and cannot request OIDC,
enter a deployment environment, authenticate to a cloud, or publish an image.
Registry publication is isolated in the protected release workflow and uses only
short-lived federated identities.

A vulnerability exception requires a private security issue containing the
affected component and version, exploitability assessment, compensating control,
named owner, review date, and expiry no later than 30 days. The exception must be
approved by a code owner and referenced from the workflow or scanner ignore file.
Expired exceptions must block release and be removed from scanner ignores;
operators must verify the scanner actually enforces the recorded expiry. This
policy does not introduce an automated exception register. Scanner exceptions do
not extend remediation deadlines. Critical findings, active exploitation, and
credential exposure cannot receive deadline extensions; follow the release
policy's containment and service-withdrawal rules. Detected credentials and
private keys are never eligible for an exception; rotate or revoke them and
remove them from history.

## Deployment boundary

Jarvis does not provide multi-user authorization, public ingress, or a hardened
network perimeter. Airflow and Jupyter bind to loopback and are intended to be
reached through an authenticated tunnel. Operators own cloud IAM, network
policy, database security, backups, monitoring, and incident response.

Routine updates follow the monthly review cadence and emergency updates follow
the expedited procedure in [release-policy.md](docs/release-policy.md).
