# Publication stopped before image copy

The owner approved the original two-phase lease. Its proposal
[run 53145153517](https://github.com/qtrpartners/jarvis/actions/runs/53145153517)
succeeded. The exact private desired-state head was reviewed through an explicit,
transparently recorded owner delegation and merged. The owner separately approved
the protected production environment in GitHub for publish-only
[run 53147022761](https://github.com/qtrpartners/jarvis/actions/runs/53147022761),
attempt 1, at `293f4e32e8e0bc782242dea6d1f0a530bc8e41be`.

That publisher **FAILED**. Upstream integration, physical recovery and fresh
source provenance checks passed; the source registry signature check also passed.
The next shell command tried to copy the fresh provenance receipt from
`maintenance-reverification/subject/reverified/bundle-verification.json`.
The actual CLI output and retained failed artifact put it at
`maintenance-reverification/verified/subject/reverified/bundle-verification.json`.
The missing `verified/` directory caused the failure.

Image copying, destination signing and deployment were skipped. Credential
post-cleanup passed. Read-only post-failure checks found the production fixed
manifest absent, all three original VMs stopped/protected/unchanged, the fourth
source data disk unchanged and batch idle. No GCP rehearsal phase, new test
resource, key registration, original boot/write or production database access
occurred. The failed result remains failed; both original registry dispatches
are consumed. No automatic retry is authorized.

Retained artifact archive digests were verified before inspection:

| Artifact | SHA-256 |
|---|---|
| Proposal, artifact 18403574145 | `6888b53c83e73b5c66556f86d70bb54ea634618626e7f4712021d62300cbf29e` |
| Publisher request, artifact 18404586851 | `51bdc34570a180299c04d91913acf7fd829b4fa762008bb3a2221b96e4a43544` |
| Failed final publisher evidence, artifact 18403888649 | `dac4794e0b405e35a27e7671d8a67e5d3b00168c5928b9bceeb28c03c0a7a81a` |

Raw logs, infrastructure identities, restricted manifests and task SSH material
stay private. These observations establish the failure stage and containment;
they establish neither repaired publication nor copied-host activation.
