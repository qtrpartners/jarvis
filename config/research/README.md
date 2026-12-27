# Research governance configuration

Examples are not deployment approval. Source/security owners must review the exact
per-user views, classifications, column grants, source/credential references,
licensing restrictions, destinations and bulk thresholds. Operations reviews price
cards, collector coverage, backup and restore. No real-source approval is inferred.

The packaged owner bootstrap is
[`governance-schema.sql`](../../jobs/common/research/governance-schema.sql).
The optional own-charge projection is
[`admission-view.sql`](../../jobs/common/research/admission-view.sql).
See the [operating contract](../../docs/research-governance.md).

`observability.example.json` is the complete optional view configuration for
`RP_RESEARCH_OBSERVABILITY_CONFIG`. It uses a dedicated SELECT-only per-user
admission view identity, never the worker admission writer.

`gcp-rate-card.example.json` illustrates the us-central1 non-redundant L4/Cloud Run
on-demand schedule checked on 2026-12-27. It must be reviewed and published by the
operations observation identity, with an explicit expiration. It is not an invoice,
a guaranteed current quote, or authorization to deploy an accelerator. Confirm
[Cloud Run pricing](https://cloud.google.com/run/pricing) before using it. Other
regions/providers require their own reviewed card; no conversion is inferred.
