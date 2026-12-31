# Actual diagnostic result — December31 UTC

**Phase failed; no write rehearsal or production repair occurred.** The approved
single start was consumed. Control's expanded read-only inventory completed;
feed failed before guest execution, so notebook and every copy-write/model action
were left unstarted under the first-required-failure rule.

The task's Google SDK log records an OS Login `sshPublicKeys` **PATCH / HTTP409**,
ABORTED: “Multiple concurrent mutations were attempted.” Installed SDK source
shows that an existing key with `--ssh-key-expire-after` triggers an expiry update
before SSH launches. The feed call produced zero guest stdout. This is a confirmed
pre-SSH credential-control failure, not a demonstrated reader or mount failure.
No resource or guest action was automatically retried.

Control returned665 unit records,244 allowlisted reads /169,548 bytes and three
container host configurations. Its seven formerly omitted names resolve to two
masked package-update units and five standard OS service aliases. Exact name
hashes account for the names on all roles; **feed/notebook targets, contents and
mounts are not inferred from that match**. Their live inventories remain missing.
Restricted unit/mount evidence remains local. No runtime environment, notebook,
database or backup contents were opened.

The helper/new boot and all three copies were individually deleted. All eleven
exact task operations are DONE without errors. Independent absence passed over
**192.542284 seconds / ten observations**; original stopped/protected identities,
all boot/data attachments, networks and tags match the baseline. The batch remains
unchanged with zero active executions. Task-only OS Login/local keys, helper host
alias and temporary idle assertion were removed. Original disks/VMs were untouched.

The confirmed connection fix is a single authenticated OpenSSH master followed
by native multiplexed clients, with fresh authentication/fallback disabled. A real
loopback OpenSSH/Paramiko fixture passed seven commands over one authenticated
connection and rejected a missing-master fallback. It made no GCP calls or host
SSH-setting changes. Actual GCP master/IAP opening remains unqualified.

[Corrected bounded proposal](../pyarrow-cold-master-rehearsal-2026-12-31/REVIEW.md)
requests a separate25-minute phase, USD0.50 maximum within the existing USD7 cap,
with no additional allocation. The prior start cannot be reused. It excludes
original mutation/boot, source merge and production approval.

PR173 at7b869073e47ead1399a30f6665fa7f665da28551 has49/50 passing checks. Chrome's
native update/rollback test hit its aggregate five-second denial deadline; its
diagnostic is retained and unresolved. It is not relabelled as a pass or waived
by a manual inert-copy phase. Production remains contained with the finding OPEN.
