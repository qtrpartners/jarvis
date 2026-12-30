# Minimal PyArrow production-source backport

Emergency dependency candidate based on the actual deployed source
`dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b`, not current main. Production
research-job references image digest2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3.
Its retained release manifest binds the digest to an SBOM containing PyArrow25.0.1.

Require PyArrow>=26.0.1 and lock26.0.1. Every other resolved package is unchanged,
including Airflow3.3.2. Preserve the original Docker base/toolchain, application
source, migration/configuration, infrastructure and operational contracts. Image
smoke adds the installed-wheel floor and normal synthetic Brotli Parquet check
through Arrow, pandas and Polars; no malformed streams or user data are used.

Local frozen GCP environment: Arrow/C++26.0.1 compatibility passes;98 existing
jobs/operator tests pass; shell syntax and whitespace checks pass. Exact candidate
provider-image build/security scan/SBOM checks remain pending. Local tests and
current-main/PR160 image evidence do not qualify this legacy-source image.

This maintenance branch is a review target, not a production deployment branch.
Current main's protected publication accepts exact main source and its current
profile recipe; it does not automatically authorize this maintenance candidate.
Prepare and review the protected maintenance publication/attestation route or an
explicit broader migration plan before publishing or applying anything. Preserve
current release-policy security, signature, provenance, protected approvals,
backup/recovery and deployed-digest verification gates. Do not weaken main-source
checks, bypass them manually or label a rebuilt digest as the old accepted one.

Named release manager:joshuamyers22. Critical alert245 remains open until verified
repair/removal or demonstrated disabled exposure. Production control/feed active
container identities are still unverified. No new cloud resources, VM start,
production SSH, job execution, configuration change, merge or publication occurs
in this preparation. Current-main support for new builds is handled separately
by PR163; DASH-006 feature acceptance remains PR160's separate gate.
