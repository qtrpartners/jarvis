# Owner-approved amendment: source integrated, publication gated

On January 1 the named owner explicitly approved the
[frozen amendment](https://github.com/qtrpartners/jarvis/blob/211e67a6d99e0fe5ab14a2a94711518b66fec582/docs/evidence/research/pyarrow-publication-retry-2027-01-01/REVIEW.md),
plan SHA-256 `84b5bc84b77903c665da35af6a19289cecc6968c926bdd29621f9a83657d2ab4`:
source-only merge of PR179, one replacement proposal/publish-only cycle,
USD1 additional/USD27 cumulative, and carry only the unused original GCP phase
after successful publication. Exact new private-head and protected-run decisions
remain separate. No original-host deployment is included.

[PR179](https://github.com/qtrpartners/jarvis/pull/179) merged as
`3e26d6b8e77abf7ffded6d59c04c6fe9a3177580`.
Readback proves exactly the approved parents
`293f4e32e8e0bc782242dea6d1f0a530bc8e41be` and
`dedb76d15c72055e890dbaae0527689daf6a4a8c`, with unchanged reviewed tree
`51ffd1c70b1cc8b88f24bacf7638bb5188f1bad3`.
No admin override, squash/rebase, other source integration or runtime image
change occurred. All12 actual merged-main push workflows have started;
publication requires their canonical first-attempt success/all50 jobs.

No replacement registry dispatch or GCP phase has started. The earlier publisher
failure remains failed; both first-attempt Firefox CI failure and successful
retry evidence remain retained. Source CI is not patched-image provider
qualification. The proposal cutoff is15:15Z/publisher15:30Z; original GCP
start-before17:00Z and cleanup-before19:00Z remain. No automatic retry or window
extension is granted.
