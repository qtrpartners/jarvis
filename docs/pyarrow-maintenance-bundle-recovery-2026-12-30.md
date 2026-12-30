# Retained-bundle correction and bounded evidence recovery

The approved publication run52795592386 used builder7e861cb and frozen legacy
sourceb36741c. Its actual image is
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
Build,8GiB size gate, immutable-digest role/Arrow tests, SBOM, HIGH/CRITICAL scan
and image-signature verification passed. Installed PyArrow/Arrow C++ are26.0.1;
Airflow remains3.3.2. The run failed at registry attestation lookup and produced
no passing maintenance release record. Its one approved invocation is consumed.

## Confirmed cause and correction

Cosign3.0.6's default signing-config path writes `--bundle` to its local file and
returns before registry upload. See the [pinned implementation](https://github.com/sigstore/cosign/blob/v3.0.6/cmd/cosign/cli/signcommon/common.go#L506).
The subsequent registry verifier therefore found only the image signing statement,
not the requested SLSA statement. The retained local bundle contains the correct
SLSA subject/source/builder and verifies with the pinned CLI.

The producer now verifies that retained bundle using `verify-blob-attestation`
with exact SHA256 digest, SLSA type, workflow signer and GitHub issuer, preserving
normal certificate/transparency checks. After CLI success, the existing policy
requires exactly the expected image name, one subject and full source/builder/run
predicate. Only then is the verified envelope written for the existing manifest
path. The bundle and verification receipt are retained as the provenance evidence;
SLSA registry discovery is not claimed. Future maintenance consumers must consume
the retained, hashed bundle rather than substitute the image-signing statement.

The existing Ubuntu CLI job runs real pinned-Cosign positive and digest/type/
identity/issuer rejection controls against the public retained fixture. Actionlint
validates both manual workflows. Existing main publication/promotion contracts and
all security/approval gates remain unchanged.

Local validation:89 focused maintenance/bundle/recovery/release/promotion tests
pass, including the real pinned-CLI positive and four reason-specific rejection
controls. The original archive and all10 file hashes match; retained runtime,
scan, SBOM and signature metadata pass the new guards. Ruff, actionlint, pinned
action checks and embedded shell syntax pass. Real verification requires access
to Sigstore's public trusted-root metadata; no verification bypass is used.
Fresh exact-head CI remains required before code integration or execution.

## One proposed metadata-only recovery

The separate manual `maintenance-recovery.yml` is limited to the one original
producer/run, builder, image digest, artifact18260458255, its SHA256 archive hash
and all10 file hashes. It rejects another producer, fork, retry, changed/expired
archive, unsafe/extra ZIP member, earlier failed gate or missing staging approval.
It requires its own actual owner-approved staging invocation on current main and
successful exact-dispatcher CI. It checks the actual GitHub run and owner approval,
rather than trusting environment variables alone. A local diagnostic file is not
a trusted workflow artifact; consumers must require the successful protected
recovery run and its exact artifact identity.

The workflow has only contents/actions/deployments read permission, no OIDC
permission, and no cloud authentication, Docker/image access, rebuild, push,
signing or deployment command. It revalidates original runtime/scan/SBOM/source
evidence, then performs fresh pinned-CLI verification of the retained SLSA bundle
and exact-source policy. A distinct schema3 `maintenance-recovery.json` preserves
the original failed producer and identifies the new verifier commit/run separately.
It is not an ordinary release or a retroactive successful producer. Normal
promotion rejects it. The separate [maintenance staging/promotion support](
pyarrow-maintenance-staging-promotion-2026-12-30.md) consumes the actual verified
run/artifact, preserves that failure and retains exact-image qualification and
private/production approval boundaries. Source integration grants no execution.

Proposed execution: one protected10-minute invocation, no automatic retry. It
downloads approximately1.4MB of metadata, with a4MB archive/20MB extraction guard,
and retains bounded evidence for90 days. Standard hosted compute in this public
repository is covered by the existing public-runner pricing; no GCP operation or
new image storage is added. The already-approved USD8 initial/USD1 monthly
allowances do not increase. The existing candidate's logical storage upper
estimate is approximatelyUSD0.124 for a31-day month; all14 prior registry references
are unchanged. Billing totals are not inferred from these storage estimates.

This preparation grants no merge or execution. Required next decisions are exact
code integration and a single recovery invocation after merged-main CI passes,
then the actual protected staging review. The original publication is not retried.
Production still references the vulnerable old digest. Maintenance staging/
promotion consumers, production desired-state/protected approval and deployed
health/readback remain required before deployed remediation; no critical waiver,
client start or full DASH-006 acceptance is included. Private backups are unread.
