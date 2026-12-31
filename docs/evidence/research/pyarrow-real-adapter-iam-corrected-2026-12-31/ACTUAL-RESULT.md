# Actual result — repository correction passes; CreateJob setup fails

**Runtime qualification NOT RUN. Setup FAILED at CreateJob; cleanup PASS.**
The owner-approved phase began2026-12-31T23:27:30.859473+00:00. The exact unconditional
repository-only reader grant was successfully applied and read back, fixing the
preceding conditional-policy rejection. All four approved task grants succeeded.

The next required step, CreateJob, returned HTTP400 INVALID_ARGUMENT:
**“Violation in CreateJobRequest.job: job.name must be empty on CreateJobRequest.”**
The request incorrectly supplied the output identifier in its body as well as
jobId in the query. The job is absent on direct readback. Stop-on-first-failure
prevented any corrected creation retry. No VM/disk/job, key registration, native
authentication, worker, supervisor or fault exercise occurred; originals unchanged.
[Actual structured result / bounded receipt hashes](ACTUAL-RESULT.json).

Diagnosis removed only body.name and performed one documented non-persisting
`validateOnly=true` request with the existing task probe account. HTTP200 accepted
that corrected schema. The response returned an operation name, but its direct
GET returned404 (ephemeral dry run), and direct job GET remained404. This is schema
acceptance with an existing account, not resource creation, future account/IAM or
runtime qualification. [CreateJob API semantics](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs/create).

Cleanup revoked the unconditional repository member first, then the project and
two bucket members, preserving other members/etags. The empty bucket,3accounts and
4roles were deleted; local key files/empty socket directories removed. Fresh OSLogin
read confirms the task key was never registered. Each DELETE was sent once; IAM
retention records are deleted/inactive rather than physically erased.
An independent GET-only process observed absence/inactive state, all task grants/
access removed and original stopped/protected/unchanged identities/attachments/
network/tag/metadata with the same idle batch for **217.607856
real seconds / ten observations**. All eight accepted delete receipts are retained.
There were25 mutation requests:24 accepted/one rejected, plus the separate
non-persisting schema check. No Compute or accepted real-job mutation LRO exists.

The approved USD1.50 phase / USD11.50 cumulative ceiling is unchanged. Full prior
and failed-phase worst cases remain reserved atUSD10.8540162850; nothing is
reclaimed and this is not a final bill. The one phase is consumed despite zero
VM starts. [The separate schema-gated proposal](../pyarrow-real-adapter-schema-qualification-2026-12-31/REVIEW.md)
requires another bounded owner resource/cost decision and has not started.

PR174 source9fa9d823fdcbf125386b1734e305a238676806d6 remains50/50 CI passing;
source/local evidence is not relabeled as live control-plane qualification.
Production remains contained, finding OPEN, original2027-01-02T01:19:15Z deadline
unchanged. No source merge, original boot/write/deploy or full DASH-006 acceptance.
