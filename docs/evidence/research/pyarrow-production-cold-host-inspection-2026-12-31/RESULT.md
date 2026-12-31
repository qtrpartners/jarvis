# Production cold-host inspection — December 31, 2026

**Review result: NO-GO for the existing deployment helper or an original-host
start.** The owner-approved clone-only collection completed for all three roles.
It confirms a startup path that can select the retained production release.
The bounded inventory leaves additional unit and data-preservation questions
open, and the existing role/batch fallback paths still need a forward-only fix.

The [frozen inspection review](https://github.com/qtrpartners/jarvis/blob/4fc6bdb0c5a1174de6b91a2bf4e7fb3a164bd1cd/docs/evidence/research/pyarrow-production-cold-host-review-2026-12-31/REVIEW.md)
bound the one consumed phase, collector and guards. Owner approval included the
manual diagnostic delegation, shortened notice and USD 1 incremental inspection
allocation, increasing the cumulative maintenance ceiling from USD 5 to USD 6.
It did not authorize an original-disk write, production start or deployment.

## Observed result

| Role | Allowlisted file reads | Bytes read | Retained containers | Docker restart policy | Local unit entries outside collector allowlist |
|---|---:|---:|---:|---|---:|
| control | 19 | 14,908 | 3 | all `no` | 7 |
| feed | 18 | 13,268 | 2 | all `no` | 7 |
| notebook | 17 | 11,802 | 1 | `no` | 7 |

Counts are reads, not unique files: filesystem directory aliases can expose the
same unit through more than one path. Restricted configuration, disk/VM numeric
identities, release-reference contents and private diagnostics remain local.
[Execution summary](EXECUTION-SUMMARY.json) contains aggregate results and the
checksums binding those private records; it does not contain their contents.

Each role has an enabled, unmasked systemd Compose dependency link and a template
with restart-on-failure. Current and previous release references remain present.
The installed template matches the pinned host-image source rather than current
main or the maintenance application source. Application-image qualification is
not a host-image upgrade. No original boot was attempted to test activation.

The six enumerated containers have Docker restart policy `no`. Thus the confirmed
startup hazard is systemd Compose; policy-driven Docker container restart was not
found in this inventory. Docker/containerd configuration reports no nonstandard
roots or live restore. Their store/volume directories remain present; these flags
do not establish the identity or preservation of all persistent mounts.

Seven local service/timer/socket entries per role are outside the collector's
content allowlist. That does not establish whether they are custom or dangerous,
and it does not establish their activation paths. Do not relabel this bounded
read as a complete boot-safety inventory. The notebook data disk was outside the
copy/read scope throughout.

## Execution and cleanup boundaries

The clean private helper booted with only its new stock boot disk. Its identity,
root, authenticated host keys and inactive container daemons were verified before
the three independent boot copies were attached read-only. The frozen collector
ran once per role, mounted each copy kernel read-only with no journal replay or
execution, read only its allowlist and unmounted it. No source filesystem was
booted or executed. Runtime environment/credential files, notebook, database and
backup contents were not opened.

The helper and its new boot disk were deleted, followed by individual deletion
of each read-only copy. All eleven exact task operations are DONE without errors.
The first absence observer failed on a TLS handshake timeout after its last
completed 177.780042-second sample; that result is retained as a failure. A fresh,
separate read-only observation supplies the completed >=180-second cleanup check
recorded in the execution summary. Control-call duration is not server runtime.
No resource was recreated to recover observation.

The same original production VMs remain stopped, protected and unchanged, and the
batch identity/configuration remains unchanged with zero active executions. Its
manual submission/apply freeze remains necessary; an idle job is not an IAM deny.
The task-only OS Login key, local keys, new helper known-host alias and temporary
idle-sleep assertion were cleaned up; unrelated keys and host settings were
preserved. The conservative incremental cost reservation remains USD 0.745616680;
this is not a finalized provider bill. The approved USD 6 cumulative ceiling and
the existing remediation deadlines are unchanged.

## Required work before deployment approval

1. Resolve the outside-allowlist unit/link/drop-in and persistent-mount inventory.
   Then freeze an exact offline before/after transaction with preimage hashes,
   private configuration preservation, complete first-boot inhibition and a
   separate explicit fixed-release activation. An installable original-disk
   changeset is not established by this inspection.
2. Fix and test every role/batch fallback and activation-failure branch so none
   can select a disallowed prior release. Verify all-role recontainment, exact
   owned-probe cancellation and zero active executions after partial failure.
   The [source findings](../pyarrow-production-cold-host-review-2026-12-31/SOURCE-FINDINGS.json)
   identify the existing unsafe paths; this inspection did not modify them.
3. Rehearse the exact transaction under a new lease, integrate the source change
   with applicable CI, and review the exact private desired-state commit,
   signature/provenance, schema/no-migration compatibility and backup/PITR
   evidence. Obtain separate protected production approval and a bounded window
   with recovery reserve and at least 30 minutes of attended observation.

Do not overwrite the local unit template with an assumed mask, edit Docker's
internal metadata, discard volumes/data roots, or use a normal production boot
followed by an SSH stop command as an inhibition procedure. A previous release
reference is not an approved recovery target.

The private `INSPECTION-RESULT.md` contains the source-hash comparison and detailed
forward-repair requirements. This is a completed inspection and a NO-GO review,
not a completed production repair. Staging integration/physical recovery remain
passing within their recorded boundaries. The production finding remains OPEN;
patched-image clients, Safari's full Hub journey, held/required Windows and full
DASH-006 owner acceptance remain incomplete.
