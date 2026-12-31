# Frozen PyArrow maintenance image: staging and physical recovery pass

The exact maintenance image is qualified in staging, using **manual independent
cleanup verification after the original automatic observer failed**. The original
staging notebook is restored RUNNING with the same identity. This is not a
production deployment, security-finding closure or full DASH-006 acceptance.

[Integration 52905697927](https://github.com/qtrpartners/jarvis/actions/runs/52905697927)
and [physical recovery 52973016601](https://github.com/qtrpartners/jarvis/actions/runs/52973016601)
are actual owner-dispatched first attempts at unchanged harness
`930e52366ae4a17515d07bbf91c2f188c06c8fc3`, with actual named GitHub staging reviews.
All 50 exact-main checks/all 12 first-attempt push workflows pass. The retained
integration was revalidated before this recovery's pause and dispatch.

The subject remains image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`,
source/config `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, Airflow 3.3.2 and
PyArrow/Arrow C++ 26.0.1. Standard fresh signature verification passed. No signature,
identity, source/runtime or application-validation bypass was used.

## Evidence and result

The trusted consumer validates actual named approval, exact run/source/image/runtime,
artifact identity and downloaded archive SHA256 before validating payloads. Recovery
artifact 18335315062 is 3459 bytes, SHA256
`3fd2246a22869db1cef5a6146293cd79c826c673b82ce325e3f219d3c4770690`.
The [receipt](RECOVERY-QUALIFICATION-RECEIPT.json) records all five exercises passed:
preflight, cloud_sql, object_version, terraform_state and notebook_volume. All four
workflow cleanup results passed. Integration's success output, intentional failure,
remote logs and independent 214.760-second cleanup window remain passing evidence.

The fresh physical SQL target was separate from its source, RUNNABLE, and validated
SQL queries plus Airflow DB connectivity using the exact image. Measured SQL RTO
is 664 seconds against 7200 seconds. The reported/configured RPO objective is 300 seconds;
this is not an independent observed production data-loss experiment. Notebook
snapshot/restore/replacement-host mounting and canary validation passed.

| Clock | Seconds | Meaning |
|---|---:|---|
| Physical SQL recovery RTO |664|Harness-observed recovery through application validation|
| SQL clone server operation |489.436|Server startTime to endTime, exact CLONE operation|
| SQL delete server operation |108.892|Server startTime to endTime, exact DELETE operation|
| Failed operations-list call |0.624|Operator control-call latency; not server cleanup/runtime|
| Independent absence window |204.221|Repeated read-only observations; not deletion duration|

Exact [server-operation records](SQL-SERVER-OPERATIONS.json) and the
[cleanup certificate](INDEPENDENT-CLEANUP.json) keep these clocks separate.

## Automatic observer failure and read-only fallback

The original observer stopped when SQL operations-list on the already-deleted
owned target returned an authorization/nonexistence response. It did **not**
complete independent cleanup verification. The response is retained privately and
was never treated as an empty operation list. No IAM change or additional qualification start was made for that fallback.
[Observer boundary](OBSERVER-BOUNDARY.json).

Paired successful server audit records identified exact CLONE and DELETE operation
IDs. Direct reads of both operations returned DONE without errors. The separate
[read-only verifier](diagnostic-verifier/manual_recovery_cleanup.py) binds those IDs
to the single target in the exact completed run's logs and immutable resource ledger,
then repeatedly checks resource absence and pending operations on existing instances.
It completed 204.221 seconds/six observations with no active owned resources or pending
known-instance clones. Eight targeted negative/positive verifier tests and Ruff pass;
the 76 frozen operator controls remain tested and all 18 original modules byte-match
the approved manifest. [Control provenance](CONTROL-PROVENANCE.json).

This manually verified cleanup result is the basis for qualification. The original
failed observer result remains a limitation of automatic operation; future execution
should retain exact operation IDs and use direct terminal reads after target deletion.
An extra live replacement-size describe also raced deletion and is not claimed as a
retained live size measurement. Frozen resource-contract/model bounds remain explicit.

## Original source restoration and cost

Source notebook identity `1655388099525320374` was verified TERMINATED at
13:26:39.848919Z before dispatch at 13:27:26.783910Z and actual first job step at 13:34:17Z.
After independent cleanup completed 13:59:13Z, the source was verified same-ID
RUNNING at 13:59:25.662787Z, with no start-control error. Verified paused-to-running
interval 1965.814 seconds is within the 210-minute source bound. The
[final chronology check](FINAL-CHRONOLOGY-CHECK.json) passes. See
[source restoration](SOURCE-RESTORATION.json). The temporary task-only idle-sleep
assertion ended with its supervisor; no persistent host setting changed.

The one replacement dispatch and staging pause are consumed. No automatic retry,
new integration, IAM apply or production action occurred. The earlier approved
staging repository Reader membership persists as reviewed. USD 5 remains the
cumulative incremental ceiling across prior attempts; the frozen reservation stays
USD 4.969357485, not a final invoice. Active test resources are absent. Snapshot
recycle retention up to seven days and clone-backup contingency remain in the cost
reservation; no claim of zero retained storage or zero future billing is made.

## Production and DASH-006 handoff

Fresh [production metadata](PRODUCTION-BOUNDARY.json) confirms the original three
VMs stopped and zero active batch executions. Manual invocation freeze still applies.
Production's configured image remains unrepaired and the security finding stays OPEN.
There is no production restart, image copy, deployment or full owner acceptance.

Next prepare the cold-host production repair review. The existing deploy path assumes
running control/feed SSH, while booting their existing disks can start old containers.
Its legacy role and batch fallbacks can also reactivate the vulnerable image. Concrete
offline boot-configuration inspection/forward-repair authority and safe failure handling
must be reviewed before production approval; do not boot old services to establish SSH.
The private incident/security deadlines remain unchanged.

This legacy maintenance image predates current dashboard modules and the Airflow 3.4
main baseline. Passing it does not qualify those modules or complete patched-image
browser support. Safari's full Hub journey, remaining client cells and explicit
DASH-006 owner acceptance remain separate; Windows stays held and required.

Earlier [approval/dispatch receipt](APPROVAL-DISPATCH-RECEIPT.json) retains its dated
waiting state. The original observer failure remains preserved rather than rewritten.
