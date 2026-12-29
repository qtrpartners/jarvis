# One bounded native macOS retry: browser-cache correction

Status: **prepared, unexecuted; one additional macOS start requires owner approval**.
Prepared 2026-12-29T12:28:09.833207+00:00. Resource and final research/security/data/operations owner: Joshua Myers.
Implementation: Codex. PR160 remains draft and unmerged.

The [completed phase review](REVIEW.md) retains full private-GCP Linux Firefox and
actual Chrome passes at controller candidate `dc6188a9fab4e2c865299c7326d9213b2dfba563`. The approved
macOS phase stops before browser navigation because its task HOME redirects the
unpinned Playwright cache to a nonexistent Firefox executable. Chrome is not started.
The original privacy-limited report records only Error at browser_launch; it does
not retain the exception message. The [local controls](local-native-launch-controls/result.json)
reproduce the missing-executable error with the same task-HOME launch arrangement,
then launch native Firefox146.0.1 successfully with the existing cache explicitly
selected. No remote navigation, provider start or global setting change occurs in
these controls, and all temporary profiles/homes are removed.

## Exact proposed correction

Retain temporary HOME, task-only CA/profile trust and normal browser security.
Explicitly pass the already-installed, validated
`/Users/josh/Library/Caches/ms-playwright` as `PLAYWRIGHT_BROWSERS_PATH` to native
client children. Preflight checks the expected Firefox146.0.1 executable, SHA256,
arm64 architecture and cache path, alongside actual Chrome159.0.8154.113's pinned
PKG, strict Google signature and Gatekeeper checks. No browser is downloaded or
installed, and no global browser setting changes. Each case's temporary HOME is
created before launch and removed after it.

All remote payload files, the complete BrowserProbe, its TLS/authority/deadline
logic and the four controller module hashes are **byte-identical to the qualified
Linux subject**. New guards verify the old manifest and every payload binding,
retain the original hashed Linux completion/cleanup ledger at its original source
root, verify the failed macOS attempt's cleanup and prohibit Linux as a CLI phase.
Earlier receipts/start reservations are preserved. A new strict receipt bound to
this exact amendment is required before CI/cloud checks or a start reservation.
The unchanged candidate must still have all50 current PR checks passing.

The [amended manifest](macos-retry-manifest.json), SHA256 `361294e55a5fd79bce89fb7708144e343540df229158cebec51adff634f9dd67`,
and [source archive](macos-retry-source.tar.gz), SHA256 `a0197ba6a8d985e0242c6f1a3f3883311e4ea4e9daf26272bca15f44cbfa330c`,
freeze the proposed execution. Source contains no owner receipt, start claim,
private config/profile/log or execution evidence. **110 tests and2 subtests pass;
Ruff and corrected native read-only preflight pass.** See [validation](macos-retry-validation.json).

## Authority, cost and stop rules

Three plan starts are consumed: installer failure124s, Linux pass777s and macOS
launch failure169s. Current aggregate is **5,188 of6,600 seconds**, leaving1,412.
Request exactly **one additional macOS start**, making at most four plan starts,
with the same **1,000-second provider hard stop**, test stop at880s and120s extra
conservative stop/readback reservation: `5188 + 1000 + 120 = 6308 ≤ 6600`.
**No time or cost ceiling increase** is requested. USD2 incremental, USD11 GCP,
USD25 combined and USD5 cleanup reserve stay unchanged. The retained full6600s
quote model is USD1.9162, not a current-price guarantee or invoice; USD2 is binding.

Run native Firefox first, then actual Chrome if time permits. Qualify real private
TLS/login/publication, independent direct/group viewers, paced widgets, third/copy
denial, reconnect, update/rollback and both reopen pairs, exact native200-before/
403-after plus old-route denial, group/source revocation and unpublish. Preserve
120s cold,30s query and5s denial gates; no TLS/CSP bypass or Firefox network override.
A skipped Chrome cell remains incomplete. Stop on the first failed required gate,
wrong source/version, insufficient budget or cleanup uncertainty; no automatic
retry follows. Verify all loaded hashes and MainPID before/after each client.

Afterward remove browser profiles/HOME/CA/config, relay/control socket, controller
override and owned remote resources; verify unpublished/zero live sessions, VM
TERMINATED and original1800s STOP scheduling. Do not access private backups or
change IAM/firewall/billing, global trust/DNS/proxy, Safari automation or Windows
hold. Current cleanup and [independent readback](independent-final-stopped-vm.json)
pass. Approval of this resource amendment supplies no merge or full owner acceptance.
