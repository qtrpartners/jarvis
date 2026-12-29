# Native CI assertion correction

The first candidate and workflow are bound in `ci-first-candidate-result.json`.
Chrome and Chromium pass all three native tests. Firefox passes both updated
viewer reopens, load, release transaction and cleanup, then fails the rollback
old-route assertion: expected403, observed503. Original artifacts remain in
GitHub and in private local custody with their verified archive SHA-256 values.
The prior failure is not counted as a pass or overwritten.

The revised test first proves each exact session is currently authorized200.
After the owner deploys an update or rollback, the same session must return403
from native authority. Independently, its old route must be unavailable403/503.
A503 cannot satisfy the native denial assertion. Both checks retain a single
five-second deadline, and new viewer readiness retains120 seconds. Nine unit
cases exercise every combination of native200/403/503 and route200/403/503.
Only native403 plus an unavailable route passes. Serving200 always fails.

This is a test correction; the product controller SHA-256 remains
`591127205a4b5ee967b4143081183204ab731ca0e1778d466f7a3bf6a532a483`.
Fresh candidate CI is required. No GCP qualification is rerun and no provider or
owner acceptance is inferred. `provenance-v2.json` adds only this correction's
files and binds the original provenance without changing it.
