# Bound the initial helper/watch guest-readiness observer

A disposable VM can finish its Compute create operation before its startup
script publishes the `jarvis-forward/ready` guest attribute. The first required
observer in phase `f582bf5f39e741d0f91c00dfbd9cc3b0fc9bab467579e55923d82290aed0bf7f`
treated that namespace's initial HTTP404 as fatal. The phase correctly stayed
closed after that failure; later readiness did not grant permission to resume.

`scripts/maintenance_guest_readiness.py` makes only GETs. Each poll confirms the
same explicitly bound disposable helper/watch VM still exists and is RUNNING.
Only an absent guest namespace or missing ready record is pending, for at most
120 seconds per role. A missing VM, other provider error, published failure,
identity change, duplicate/malformed record, late reply or failed role-specific
verification stops the observer. It cannot create a VM, register a key or
authenticate. No mutation or authentication retry is added.

The next local packet must freeze both the observer and its creation entrypoint,
use the reviewed module through a tooling hash, and exercise the actual observer
with pending-then-ready, bad-source/fixture and never-ready cases before owner
approval. Every role-specific fixture/source check remains required. A running
VM or a namespace's existence alone never establishes readiness.

The maintained regression suite has 21 tests, including disappearance of the VM,
source/identity/authority drift, provider errors, duplicate records and exhausted
read budgets. The existing host CLI check now runs this suite. The frozen local
observer adds six integration cases using this actual reader and verification
path. Existing recovery and workflow policy checks remain required, alongside
the Docker29 native check; main currently enforces its existing 50-check set.

The sanitized actual failed-phase result and cleanup certificate are retained in
[the result](evidence/research/rehearsal-guest-readiness-2027-01-01/RESULT.json).
Its [evidence hashes](evidence/research/rehearsal-guest-readiness-2027-01-01/EVIDENCE-HASHES.json)
bind the private operation, readiness, access and cleanup records. The result
does not qualify copied-host repair, application activation or worker-loss
containment: none of those stages ran. The helper did pass its real strict
Docker29 PostgreSQL config/fixture/archive gate with daemons masked.

Google approved regional SSD quota request `3ee09819326a449eb7` for 400 GiB after
the owner separately approved upgrading Free Trial billing to paid billing. No
paid Support service was purchased, and no technical support case was opened.
The prepared escalation was submitted on the existing quota preference as its
justification; its HTTP200 acknowledgment did not echo the text. The resolved
400 GiB grant was independently verified through Compute Engine and the console.
After the failed phase, the explicit preferred/effective limit returned to
250 GiB with 200 GiB usage, and both temporary APIs returned to DISABLED. Google
retains request history, and the owner-approved paid billing upgrade remains.

The phase's full USD5 maximum is retained, bringing retained reservations to
USD46.7938798050 under the approved USD47 ceiling. Another attempt requires a
fresh exact packet/window and another USD5 maximum under a newly approved USD52
ceiling. Prior unused maxima are not reclaimed. Historical provider approval
is not current capacity: fresh actual SSD admission must pass again before any
new phase starts. Original VMs/disks, production data/secret access, deployment,
source merge and new registry publication remain outside the rehearsal scope.
Two older unknown-acceptance requests stay explicit.

The critical finding remains OPEN with its unchanged
`2027-01-02T01:19:15Z` deadline. A copied-host result or later cleanup deadline
cannot close that production finding or extend its deadline.
