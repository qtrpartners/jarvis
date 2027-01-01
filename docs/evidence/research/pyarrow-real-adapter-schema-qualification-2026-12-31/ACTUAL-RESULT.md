# Actual result: schema accepted; real job image unavailable

**Setup FAILED; adapter/supervisor runtime qualification NOT RUN; cleanup PASS.**
The owner-approved phase began 2026-12-31T23:58:13.897715Z at source
`9fa9d823fdcbf125386b1734e305a238676806d6`, frozen review `0f4f2e73`.
The new probe account existed and the exact request-bound validateOnly gate passed.
Actual CreateJob returned HTTP200 and persisted a same-UID unready job, but its
real operation completed with error code5: **declared production image not found**.
Schema acceptance did not establish registry availability. No VM or disk was
created/started, no task key registered, and no native authentication, execution,
worker, supervisor or fault exercise occurred. No forward mutation was retried.

Read-only diagnosis independently found both the declared production digest and
tag absent, while the identical fixed F460 digest exists in staging. The attempted
qualification mistakenly depended on the destination of a future protected
promotion. No image was copied, published or promoted to bypass that gate.
[Structured result and bounded receipt hashes](ACTUAL-RESULT.json).

An operator read initially imported the editable baseline scripts package instead
of the frozen candidate and raised ImportError. It dispatched no provider request
or qualification assertion. Explicitly inserting the candidate path corrected the
read; it exposed the already-failed operation. No creation or forward action was
repeated. This is retained as an operator setup error, not a successful wrapper run.

The26 mutation requests were HTTP-accepted; the required CreateJob operation still
FAILED. Cleanup revoked the four task grants, repository reader first, preserving
unrelated members. The positively matched failed job was deleted once with etag;
its delete operation completed error-free and direct GET returned404, with zero
executions. Empty bucket/three task accounts were deleted; four custom roles are
deleted/inactive in provider retention. Unregistered task key files and three empty
owned socket directories were removed; no task listener or master remains.

An independent GET-only process observed cleanup and original containment for
**215.690989 real seconds / ten samples**, finishing 2027-01-01T00:12:30.857348Z.
The three originals remain stopped/protected with unchanged identities,
attachments/network/tags/metadata and the same idle batch. No production writes,
boots or deployment occurred. Retention records are not called physically erased.

The single phase is consumed. Its USD1.50 phase cap / USD13 cumulative ceiling
does not authorize another phase. All prior and failed-phase worst cases remain
reserved at USD12.0652492250; no reserve is reclaimed and this is not a final bill.
The [separate staged-image proposal](../pyarrow-real-adapter-staged-qualification-2027-01-01/REVIEW.md)
requires a fresh resource/cost and staging-repository access decision.

Finding **OPEN**; original deadline **2027-01-02T01:19:15Z** unchanged. No source
merge, production repair or full DASH-006 acceptance. The full control/fault case,
original offline repair/application activation and patched client matrix remain
unqualified. Windows remains held and required.
