# Public maintenance verification regression fixture

`evidence.zip` is the exact public GitHub Actions artifact 18269616400 from
owner-approved verification run 52819616152, attempt 1, at commit
3de573c729be59abd2415a752c8fb89b599c8c8a. SHA256:
00a83f0db55f55946316a38eff608113bbe7d7987c4ef84e6a14688a2574bb80.

The archive contains only retained build/provenance/runtime/SBOM/scan metadata.
It contains no private keys, credentials, database contents or image layers.
The adjacent JSON files retain only required public run/artifact/approval fields.
They are regression inputs, not approval authority. Runtime consumers always
read actual GitHub records and independently verify the retained bundle with
standard pinned Cosign; no fixture can authorize a workflow or deployment.
