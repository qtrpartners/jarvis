# Repaired artifact publication: PASS; originals remain contained

[Run53155920976](https://github.com/qtrpartners/jarvis/actions/runs/53155920976)
passed on attempt1 at approved main
`3e26d6b8e77abf7ffded6d59c04c6fe9a3177580`, after all50 canonical push CI
jobs and12 first-attempt workflows passed. This was explicitly `phase=publish`.
Resolver and promote jobs pass; original-host migration/deployment, notebook
activation and production-key steps are skipped. Credential post-cleanup passes.

The owner separately approved private PR8 head
`ecdf991032cc8fc1b88455fa9b8ed6f997b15bf3` and its merge. The actual
[named owner review](https://github.com/qtrpartners/jarvis-live/pull/8#pullrequestreview-6584094208)
records that explicit decision with transparent terminal delegation. The real
resolver predicate validates the merged exact head, named review and current
live manifest blob. The owner then explicitly approved this concrete protected
production run; the actual GitHub approval is retained. Neither record claims
independent agent approval.

The corrected pre-credential verification step succeeds, including copying the
fresh receipt from `maintenance-reverification/verified/subject/reverified`.
The retained `source-provenance.json` records real Cosign blob-attestation
verification, checked claims, the expected GitHub issuer/source identity and no
trust/transparency bypass. The later actual source registry signature check also
passes. The original failed run53147022761 remains failed.

The protected copy step copies the exact subject, compares destination digest,
signs it and successfully runs Cosign verification with the exact promotion
workflow identity and GitHub issuer. Both returned signed payloads identify the
full expected source/destination `repository@sha256` subject and F460 digest.
Local checks inspect those actual protected-job results; local Cosign is absent,
so no independent local cryptographic verification is claimed. An additional
read-only production registry GET confirms the exact F460 manifest exists.

The application stays sourceb36741c, Airflow3.3.2/PyArrow26.0.1/ArrowC++26.0.1,
manifest `sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`
and immutable config identity
`sha256:a9282aaf8bf4b268e732eba573e703f4ec5fadfe0b59b14f687e3b047aae5415`.
No rebuild or application upgrade occurred.

| Retained artifact | Archive SHA-256 |
|---|---|
| Proposal18407828347 | `cf40892ccbf4a6cdaef56e6d3e07f558e1b6d26bffc7519e29ad376ea1fedafe` |
| Resolved request18408271441 | `f4d6c47a1c43f1e82a1376deda851efa77a9c6e35fa806c2d8fa69fd3349d2fe` |
| Final publication18408726124 | `3284bdbdc0fb9f751aab44618bd9df39c8bf64ef24ccad6f28ba4444c639d2a9` |

Both replacement registry dispatches are now consumed. The USD1 additional /
USD27 cumulative allowance and all prior maximum reservations stay in force;
cleanup does not refund a reservation. Keep the published fixed image/signature
as repair artifacts under release retention, not disposable test cleanup.

At this checkpoint the original GCP phase is still unused, the task key remains
unregistered and no copied-host resource or original-host change has occurred.
The owner-approved amendment permits only the one unused disposable-copy phase,
after fresh source/asset/budget/time/namespace/original-state admission, start
before17:00Z and complete cleanup before19:00Z. Original resource counts and the
full120-minute window remain unchanged. There is no automatic replacement run.

Publication does not qualify copied-host boot/application activation, repair
the stopped original hosts, close the critical finding, qualify client cells
or grant DASH-006 acceptance. The critical deadline remains
`2027-01-02T01:19:15Z`; a separate production repair review/approval follows
passing copied-host evidence and fresh production prerequisites.
