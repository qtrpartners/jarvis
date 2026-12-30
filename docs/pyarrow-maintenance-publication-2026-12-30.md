# Protected publication for the deployed-source PyArrow backport

Prepared at the owner's direction. This publishes a staging candidate only; it
creates no VM or Cloud Run execution and does not deploy or promote production.
No dispatch, publication or new resource start is approved by preparing this code.

## Exact reviewed subject and protection

The source is exclusively PR164 head
b36741c9100ec5fb2f7cc23d29caa75add1e18da, tree55a9961ae1444d92b07d6fc8c0d3227e64458ae8,
based on deployed sourcedfdfd15aeae0051a100572bd87f5fec6b5ecdb1b. The helper rejects
another source, dirty tree, extra changed path or any unrelated lock change.
Only PyArrow25.0.1→26.0.1 changes resolved version; Airflow remains3.3.2.

The workflow can be dispatched only from qtrpartners/jarvis main. It uses the
existing staging environment, which currently requires joshuamyers22 review and
disables administrator bypass. The actual WIF provider requires this repository/
owner identity, staging environment and refs/heads/main. No IAM change is needed.
Before cloud authentication, the helper requires the exact PR164 to be merged by
the named owner, its eight successful checks, the frozen source/lock/tree and a
successful ci.yml run for the exact trusted main builder. Another pull request,
fork, pending/failed check or unprotected environment fails closed.

## Artifact and evidence

Build the frozen legacy source once, load it locally, enforce an8GiB raw-image
ceiling, then push a unique maintenance-source/run/attempt tag to the existing
staging registry. Existing tags and accepted digests are not overwritten. All
further checks use the actual immutable registry digest: legacy role smoke,
normal Brotli Parquet/Arrow/pandas/Polars round trip, installed26.0.1/3.3.2
inventory, SPDX SBOM and the unchanged HIGH/CRITICAL vulnerability policy.

The pinned cosign client signs/verifies the image and signs/verifies explicit
SLSA provenance containing both the legacy application source and trusted main
builder, source tree/base/lock and exact run/attempt. The application source is
not falsely labelled as main's application tree. Local parsing consumes the
successful CLI verifier output; it does not implement cryptographic verification.

The resulting maintenance-release.json is a separate schema2 contract with
hashed source, scan, SBOM, signature, provenance and smoke evidence. The ordinary
schema1 main publisher and promotion resolver remain unchanged and reject this
maintenance subject. Metadata artifacts retain90 days; the workflow's hard stop
is90 minutes. It does not trigger ordinary staging integration automatically.

The legacy production contract has one Jupyter editor and no declared Marimo
role. This candidate does not fabricate a dual-editor or new dashboard/browser
pass. Its compatibility claim is limited to the preserved deployed contract.

## Validation and required approvals

45 local maintenance/release/promotion tests pass, including rejection of foreign
sources/builders, unmerged source, failed/pending/missing checks, missing owner
review, administrator bypass and relabelled image/source/provenance. Existing
main release evidence and promotion tests pass unchanged. The real frozen source
check matches the expected tree, recipe and lock. YAML, pinned-action and shell
syntax checks pass. Fresh exact-head CI remains required for this publisher.
The real protected OIDC/registry/signature path has not run; its first execution
must retain evidence or fail without a passing release record.

Required next approvals are code integration of the publisher and PR164 at their
exact reviewed heads, followed by a separately bounded publication invocation
and actual staging-environment review. Preparation is not any of these approvals.
A deployment is a later exact-digest decision: reviewed maintenance integration/
recovery applicability, current deployed image inventory, backup metadata,
protected jarvis-live desired-state approval and production approval remain.
The existing ordinary promotion resolver cannot consume this new contract;
maintenance staging/promotion consumers require their own reviewed implementation.

The critical deployed finding remains open. A source fix, scan, signature,
publication or merged PR alone does not close it. Production still references
an SBOM with25.0.1 until verified repair/removal or demonstrably disabled exposure.
A failure plan must not automatically restore an affected25.0.1 image as a safe
rollback; containment/withdrawal and a validated fixed recovery candidate must
be reviewed under current release policy. No private backup contents are read.
