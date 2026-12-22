# Release record

Copy into the release/change record; use a private record for security details
or restricted identifiers. Follow [release-policy.md](release-policy.md). Every
applicable checkbox requires an evidence link; mark omissions as blocking or
explicitly approved, owned risks. An empty field is not acceptance evidence.

## Change and accountability

- Change/PR and reason:
- Class: routine / migration / emergency / rollback
- Affected environment/services and user/data-freshness impact:
- Release manager, operator, reviewer, recovery owner and accepted delegation:
- Window start/end (UTC), notice time/audience, staging observation interval:
- Timing exceptions, reason and exact-change approval (if any):
- Latest recovery decision time and reserved restore duration/evidence:

## Artifact and acceptance evidence

- Source commit and exact passing CI run/attempt:
- Image digest, base-image digest, lockfile hash and configuration fingerprint:
- SBOM, signature, provenance and exact-artifact vulnerability report:
- Staging publication/integration run attempts and recovery evidence:
- Reviewed Terraform plan/revision (or reason not applicable):
- Desired-state PR, final commit, exact-commit review and protected-run approval:
- Expected current and target digest/configuration:
- Previous compatible, non-vulnerable recovery target and retained evidence:
- Backup/PITR reference, compatibility result and migration drill (if applicable):

## Execution and disposition

- [ ] Required checks and upstream acceptance gates pass for the exact candidate.
- [ ] Window, notice, staging observation and recovery reserve meet policy or have
      an eligible timing exception; no concurrent environment change is active.
- [ ] Required backups and restore capacity are verified before mutation.
- [ ] Migration preflight/final heads match the candidate, where applicable.
- [ ] Deployed roles and batch converge on digest and configuration.
- [ ] Health, logs, synthetic output and change-specific regression checks pass.
- [ ] At least 30 minutes of attended post-deployment observation passes.
- [ ] Cleanup is verified and evidence is archived for the required lifetime.
- Start/end and downtime (UTC), errors/aborts/rollback and evidence:
- Decision: accepted / rolled back / stopped / blocked; approver and time:
- Next-working-day health/freshness/cost check: owner, due date, result/evidence:
- Remaining risks/actions: owner, deadline and tracking reference:

## Emergency/security addendum (private)

- Discovery (UTC), severity, affected revisions and applicability evidence:
- Acknowledgement/assessment, containment and remediation deadlines (UTC):
- Containment action/time and verification:
- Fix or service-withdrawal time and production verification:
- Eligible exception: approver, original/revised deadline, controls, review/expiry:
- Escalations or missed-deadline incident:
- One-day closeout and two-working-day review: owners, due dates and outcomes:
