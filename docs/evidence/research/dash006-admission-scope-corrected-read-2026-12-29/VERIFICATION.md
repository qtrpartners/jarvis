# Corrected native admission scope

The first metadata run incorrectly used stage from the deployment's GCP name.
The existing task runtime configuration uses HubConfig.environment=dev, and native
workspace Registry.user requires policy.environment to match this exact config.
The new reader passes actual HubConfig.environment to every ledger query and
asserts dev before connecting. It rejects any unregistered scope instead of
reporting zero usage. It also reads the registered managed-policy digest, because
managed admission is enabled. No allocation, schema/policy initialization, finish,
reset, publication, browser, fixture, dump, backup or deletion runs.

Eighteen tests pass. Regression controls explicitly prove native config wins over
an external stage label, reject unexpected scope before connection, reject absent
scope registration, and verify query isolation. Real SQLite hash stays unchanged;
mode=ro/query_only and PostgreSQL initialize=False/READ ONLY/5s statement limits
remain. PostgreSQL integral Decimal sums and missing/wrong approval gates pass.
The original-run session census exports only actor/status/count/attempt-presence;
no account names, identifiers, labels, source/query rows or raw messages escape.

One250-second provider STOP, same retained VM. Work launches by100 seconds with
45-second SSH timeout. Separate120-second stop/readback reserve gives8475+250+120
=8845/9000 seconds, USD2.35 unchanged. Preflight binds prior read execution/hash,
8475s, safe stop/original scheduling, stopped VM timestamps,50 exact-head CI checks
and all frozen files. A distinct owner receipt and single exclusive claim prevent
reuse of the consumed first metadata approval. Finally restore original1800s STOP/
no restart and independently verify. No receipt, claim or run exists at freeze.
This is metadata diagnosis only; original HTTP500 stack/URL cannot be recovered.
