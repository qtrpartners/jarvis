# PyArrow patched runtime baseline

Critical Dependabot alert245 (GHSA-9v8h-qqgm-4m35/CVE-2026-111497) affects the
bundled Brotli decoder in PyArrow wheels before26.0.1. The project minimum is now
26.0.1 and the frozen lock selects26.0.1. No other resolved package changes.
[Apache's release notice](https://arrow.apache.org/blog/2026/11/03/26.0.1-release/)
confirms the bundled-library repair.

The image smoke test now checks the installed wheel and exercises normal
synthetic Brotli-compressed Parquet with nullable string, decimal and timestamp
columns through Arrow, pandas and Polars. It rejects the cached25.0.1 image.
Every provider/profile CI build retains image ID/architecture, checkout commit/
tree, immutable runtime inventory and compatibility output. Existing central
HIGH/CRITICAL scans, SBOM generation and security/signature/provenance policy
remain unchanged. There is no exploit or malformed-input test.

This focused change is based on main and contains no DASH-006 reopening or
retired-route handler changes. PR160 carries the same dependency/image-check
patch for its separate dashboard candidate. Passing either candidate's image
checks does not automatically qualify the other candidate or a deployed digest.

Read-only inventory confirms production research-job references digest
2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3; the retained
release manifest binds that image digest to an SBOM containing PyArrow25.0.1.
The production control/feed VMs are running; their active container image
identities remain unverified. The qualification VM is stopped. No production
execution, configuration change, VM start or alert dismissal is part of this PR.

The finding remains open. Follow [release policy](release-policy.md): verify
exact replacement-image scan/SBOM/signature/provenance, inventory affected deployed
artifacts, approve and execute staged repair/removal or demonstrated containment,
and verify deployed digest/configuration and health/synthetic checks. A changed
lock, passing CI or merged PR alone is not completed remediation. Release-manager
review and protected production approval remain required. Critical findings are
not eligible for a deadline-extending exception.

Known Jarvis alert timestamp:2026-12-30T01:19:15Z. The24-hour containment/risk
reduction deadline is2026-12-31T01:19:15Z; the72-hour verified-remediation deadline
is2027-01-02T01:19:15Z. Earlier credible receipt moves deadlines earlier. Named
release manager:joshuamyers22. No final release or full DASH-006 acceptance is
claimed by preparing this patch.
