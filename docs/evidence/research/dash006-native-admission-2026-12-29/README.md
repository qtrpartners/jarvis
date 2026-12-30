# Captured native-admission HTTP500 and correction

The owner-approved900-second run at7bdae9e uses399s and reaches rollback.
Update reopens both viewers29.809/31.667s. Before/after native authorization and
old-route denial pass for both update and rollback. Alice's rollback OpenPOST
returns500 in1.389s; the observer preserves exception type and source locations.
The trace ends at native Registry.claim's concurrency predicate, which raises an
uncaught WorkspaceError. Its exact store bytes match both frozen application and
old candidate. The trace does not distinguish same-account from global capacity.

A separate controlled reconciliation test proves an earlier native snapshot can
stop a new viewer admitted while another cleanup yields. Four baseline tests fail,
a revoked-viewer control passes, and the identical standalone control changes
from reproducing the race to preserving the new viewer after correction. This
separate race is not asserted to be the direct cause of the captured500.

The correction preserves native admission predicates and quotas. It waits for a
stale same-account native claim within the original cold deadline, rejects a
current/foreign replacement, revalidates local spawner generations after native
reads, retries same-account admission races within that deadline and returns429
for global quota rejection. Other native startup failures return503. Reconciliation
only stops the spawner/session generation captured with its native snapshot.
Changed generations are checked on the next tick; current authority is never
relaxed. All216 local shared tests pass;70 SQL/native fixtures skip on this Mac.
The44 focused reopening cases, Ruff and146-source-file type checks pass. The
first broader pass's two old slow-spawn fixtures are corrected to await an
explicit spawn event and supply native state; supervised-future and fresh-grant
assertions remain. PostgreSQL16/17 lanes already include these regression files.

Four controller source modules now differ. Fresh CI and an exact four-module
GCP subject are required; old two-module qualification cannot qualify this new
controller. No corrected-controller GCP run, merge or owner acceptance is claimed.
The completed run cleans up every owned resource, stops the VM and restores
original scheduling. Aggregate use is4118/4800s; USD2 remains unchanged. Chrome,
live revocation and completed rollback qualification are not reached. Private
backups, raw logs, actual session IDs, credentials, browser profiles and query
rows are excluded. Source archives and provenance bind reviewed bytes only.
