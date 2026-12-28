# ADR 0003: Host-owned notebook deployment transactions

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](../pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

- Status: implemented; native qualification recorded in the recovery report
- Date: 2026-12-26
- Scope: existing accepted GCP notebook deployments

## Problem and decision

The JPR-030 unhealthy-candidate drill lost its controller connection before the
client completed rollback. Service supervision survived, but the rejected image
and configuration remained selected. Service lifecycle ownership alone does not
provide transaction ownership.

Run the complete notebook preflight, activation, health/log gates and compensating
restore in a detached systemd service. Ship the standard-library-only coordinator
as an identified release payload under the existing operator-controlled deployment
directory. Retain the baked supervisor and selector without modifying their bytes
or bypassing their storage, image or capability checks. This requires no new host
package or cloud identity.

Each operation has a random ID, immutable submitted file hashes, an expected
active/previous-state hash, an exclusive host lock, a saved deployment and retained
JSON status/events. The same operation cannot repeat a completed mutation. Stale
state or changed payloads reject before activation. Commands and child processes
have finite deadlines; failure diagnostics cannot delay rollback indefinitely.
The host restores image, runtime configuration, Compose service set, previous
slots and release evidence together. Retained evidence identifies a failed
candidate even after recovery succeeds.

The controller submits once and observes. An uncertain start or lost observation
returns the operation ID; it never resubmits or compensates against a potentially
running host transaction. `ctl deploy-status notebook OPERATION` reads the retained
result. A nonterminal abandoned operation blocks subsequent changes until a
recovery owner reconciles it. Operator access remains root-equivalent; hashes
provide identity/change detection, not protection against an authorized root user.

## Scope and limits

`ctl deploy notebook`, the notebook step in `ctl deploy all`, and GCP notebook
rollback use this path. First installation still requires an accepted baseline;
the coordinator refuses to invent one. AWS/Azure and control/feed/batch transaction
ownership are unchanged. The multi-host release is not a distributed atomic
transaction; an uncertain notebook result stops controller compensation and
requires inspection of every role before the release resumes.

Controller/SSH loss is covered. Whole-host power loss, forced worker SIGKILL,
disk loss and reboot during mutation remain explicit recovery cases. The saved
state survives on the host disk, and incomplete status blocks new deployments;
this change does not claim automatic crash/reboot reconciliation.

## Verification

Tests cover killed controllers before promotion and during successful/failed
health checks, stale/tampered inputs, conflicting submissions, failed recovery,
finite child lifetime, repeated completed operations and uncertain submission.
Native staged evidence and browser/file readbacks belong in
[the December 26 recovery report](../notebook-deployment-recovery-2026-12-26.md).
JPR-030 technical/owner acceptance and provider production acceptance remain separate;
the owner withdrew the mandatory five-day pilot requirement on December 28.
