# Exact desired-state head: owner decision required

Replacement proposal [run53155125431](https://github.com/qtrpartners/jarvis/actions/runs/53155125431)
passed on attempt1 at the approved publisher main
`3e26d6b8e77abf7ffded6d59c04c6fe9a3177580`. The actual publisher validator
confirmed all50 canonical CI jobs and12 first-attempt push workflows before the
single dispatch. The proposal is consumed; no replay is permitted.

The generated private [PR8](https://github.com/qtrpartners/jarvis-live/pull/8)
has exact head `ecdf991032cc8fc1b88455fa9b8ed6f997b15bf3`.
Its only changed file is `environments/prod/release.json`. Relative to the old
merged maintenance proposal, only `created_at`, `reason` and `execution_lease`
change. The new lease references the owner's approved
[frozen amendment](https://github.com/qtrpartners/jarvis/blob/211e67a6d99e0fe5ab14a2a94711518b66fec582/docs/evidence/research/pyarrow-publication-retry-2027-01-01/REVIEW.md).
All other manifest fields remain identical. The actual manifest validator
passes; the exact Git blob matches the verified proposal artifact; the head has
one parent equal to current private main and no concurrent base change.

Proposal artifact18407828347 is1,463,825 bytes, archive SHA-256
`cf40892ccbf4a6cdaef56e6d3e07f558e1b6d26bffc7519e29ad376ea1fedafe`.
Its retained upstream verification passes. The subject stays sourceb36741c,
Airflow3.3.2/PyArrow26.0.1/ArrowC++26.0.1, manifestF460 and configA928.
Integration52905697927, physical restore52973016601 and qualification
commit930e523 remain unchanged. These are the previously accepted maintenance
subjects; this proposal is not a new image build or original-host activation.

The [release policy](https://github.com/qtrpartners/jarvis/blob/3e26d6b8e77abf7ffded6d59c04c6fe9a3177580/docs/release-policy.md)
requires explicit exact-change/run owner delegation and a separate protected
production decision. The broad lease approval does not replace the private
exact-head review. The owner may approve this exact head and instruct Codex to
record the named owner's decision and merge through the authenticated terminal.
The review comment must transparently attribute the owner's explicit decision;
it is not independent agent self-review. Verify the actual approved review's
owner/head before merging, then verify the merged current live blob.

After that decision, the one still-unused publisher dispatch must explicitly
select `phase=publish`, PR8 and the approved amendment lease, before15:30Z.
Its concrete protected run needs another explicit owner decision. No new
publisher dispatch, registry image copy, GCP phase or original-host deployment
has occurred at this review. The old failed publisher and original unused GCP
phase retain their recorded states.
