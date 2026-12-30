# Dashboard client matrix and proposed support policy

Owner policy approved by Joshua Myers on December30,2026.
[Scoped approval receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/owner-document-decisions.json).
Technical qualification, merge/release and full acceptance remain pending.
Joshua Myers is the named research/security/data/operations owner. This document records measured compatibility separately from maintained
production support. It changes no required cell and grants no waiver or resource start.

## Current evidence and required cells

| Required client path | Measured evidence | Remaining gate |
|---|---|---|
| macOS 15.1 ARM64 / Firefox 146.0.1, normal network preference | Full exact-candidate private-GCP journey PASS at46add40 | Applicable patched-image requalification, maintained-version/support decision and owner acceptance |
| macOS 15.1 ARM64 / signed Chrome 159.0.8154.113 | Full exact-candidate private-GCP journey PASS at46add40 | Applicable patched-image requalification, maintained-version/support decision and owner acceptance |
| macOS ARM64 / Safari 18.1 | Native strict TLS/editor controls and token-authenticated independent-widget component PASS on two cached Linux Marimo0.26.1 backends | Legacy cached image is not current GCP runtime; full Hub/private-GCP certificate, routing and release journey still required |
| macOS Intel / declared Chrome, Firefox, Safari | Native host CLI CI passes; browser evidence unavailable | Native client/runner and browser journey; CLI is not browser acceptance |
| Linux x86_64 / Chromium, Chrome, Firefox | Current-tree native functional/release/registry CI passes; full private-GCP Chrome/Firefox retain earlier dc6188a | Exact-source integration disposition or applicable fresh native evidence |
| Linux ARM64 / declared browsers | Native host CLI CI passes | Native browser client/runner and applicable browser evidence |
| Windows 11 x86_64 / PowerShell, WSL2 and declared desktop/browser paths | Windows Server2025 host CLI CI passes, narrower than required desktop/WSL2 paths | **Owner-held**, no billing upgrade, VM create or other Windows action |

The [completed GCP bundle](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md)
and [Safari prerequisite result](evidence/research/dash006-safari-prerequisite-result-2026-12-30/REVIEW.md)
retain exact source/version/architecture and failure boundaries. This matrix does
not claim broader P10 local Docker/WSL lifecycle, other-cloud acceptance or all
required client cells complete. Holding Windows does not silently waive it.

## Proposed version decisions for owner review

1. Keep the measured versions above as dated engineering snapshots. Do not publish
   an evergreen range or call an older measured snapshot vendor-current.
2. Use vendor-security-maintained OS/browser baselines for a production support
   claim. Pin the actual OS build, browser patch, architecture, shell/runtime and
   source/image/lock identities before each qualification. A baseline change marks
   the relevant cell for requalification; there is no automatic transfer of a pass.
3. Prepare macOS Intel/Apple Silicon, Linux x86_64/ARM64 and Windows x86_64/WSL2
   paths under the existing P10 contract. Ubuntu24.04 LTS remains the initial Linux/
   WSL target; the broader P10 minimum/current-release and lifecycle gates remain
   separate. Windows stays held. Missing native clients remain owned blockers.
4. For the next maintained browser qualification, target the current Stable tracks
   and freeze the platform-specific patches when preparing the run. Official
   metadata read December30 reports Chrome macOS ARM64 **160.0.8195.45**, Firefox
   Stable **162.0.2**, and ESR **153.9.0esr**. Stable is the proposed Firefox default;
   ESR would be a separate explicit supported track. None is newly qualified here.

Sources: [Google version history](https://versionhistory.googleapis.com/v1/chrome/platforms/mac_arm64/channels/stable/versions?pageSize=1),
[Mozilla release metadata](https://product-details.mozilla.org/1.0/firefox_versions.json).
[Apple Safari27.3 security release](https://support.apple.com/en-us/150149) is
available for Sequoia/Tahoe; the existing Safari18.1 component is not a claim that
this old browser/OS patch is the maintained baseline.
[Canonical's Ubuntu24.04 index](https://releases.ubuntu.com/24.04/) lists current
24.04.5 server/WSL and24.04.5.1 desktop media; select and pin the actual per-architecture
image before testing. No OS/browser updates or installer downloads occur here.

The selected Parallels plan uses host-matching macOS15.1 as a compatibility
bootstrap only. Maintained guest security/browser versions must be separately
established and pinned before a production-support claim. The operator Mac is not
upgraded or reconfigured by that plan.

## Acceptance boundary

Approve the policy and evidence accounting separately from production support.
The operations guide and load/recovery boundaries still need owner review. The
new critical PyArrow baseline finding in the [merge review](dashboard-pr160-merge-review-2026-12-30.md)
also blocks a full release recommendation pending remediation/security disposition.
No full DASH-006 acceptance request is made while required cells/security gates
remain open.

The [local guest result](evidence/research/dash006-isolated-macos-local-result-2026-12-30/REVIEW.md)
adds installation/isolation and host-fixture evidence only. It creates no new
native browser pass or maintained-version support claim. The guest is stopped,
unregistered and retained on detached bounded storage; host automation Disabled
is confirmed. Another local/GCP start requires its own applicable resource grant.

The [direct local Safari result](evidence/research/dash006-safari-direct-local-result-2026-12-30/REVIEW.md)
adds a measured native component pass and independently verified cleanup without
a VM/GCP start or host trust/proxy/DNS change. Host automation is owner-confirmed Disabled after this latest run; local cleanup
is complete.
No full Hub or GCP cell closes.

The [patched-baseline review](evidence/research/dash006-pyarrow-progress-2026-12-30/REVIEW.md)
keeps all older browser results on their original image. PyArrow26.0.1 image
checks do not transfer a browser pass. The critical deployed finding remains open.
