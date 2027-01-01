# Actual result: successful server creation; lost initial HTTP reply

**Phase FAILED at the feed create reply deadline; adapter/supervisor runtime NOT RUN.**
The owner-approved phase began 2027-01-01T01:09:46.607760+00:00, frozen review a3f57b26,
source775c7c3f with50/50CI. The corrected IAM helper passed all6grant readbacks,
exact post-account schema validation passed,and the real job operation completed
successfully with the staged fixed image ready and zero executions.

Control VM creation returnedHTTP200 after41.539648seconds. The feed create request
hit the frozen45-second HTTP deadline after45.052804seconds without a captured
reply. The failure marker stopped forward work. No create was repeated. Read-only
reconciliation matched the previously absent feed name,exact startup metadata,
task label,creation time and new VM/clean-boot IDs; its creation operation is DONE
without error. Control and feed were both RUNNING; notebook/watcher were absent.

[Provider/control timings](CREATE-LATENCY.json): control's server operation was
10.534seconds;feed's was9.993seconds. Feed request-record→provider-insert timestamp
was51.255840seconds and request-record→provider-DONE61.248840seconds. These are
timestamp intervals,not server operation duration; network versus admission delay
is not isolated. The45-second client reply failure is not called a server creation
failure. [Structured receipts](ACTUAL-RESULT.json). No new RPC timeout was applied
to continue this consumed phase,and no required failure marker was removed.

Cleanup stopped and deleted only those two new VMs; their auto-delete boots are
absent. Both staged readers were revoked,preserving the existing managed account
and preexisting policy. Other4task grants were removed,the idle same-UID job and
empty bucket deleted,3task accounts deleted and4roles inactive in provider retention.
All6Compute operations (2insert,2stop,2delete) and both job operations are DONE
without errors.36 mutation requests:35HTTP-accepted,one uncertain reply subsequently
reconciled; every mutation sent once. No task key registration/native authentication,
adapter worker,supervisor,job execution or intentional fault occurred.

The never-registered key pair and3empty owned socket directories were removed;
no task master/listener exists. Independent cleanup passes **221.030068
real seconds / 10 samples**, finishing 2027-01-01T01:23:14.885506+00:00,
including all task resources/accounts/grants/local and OSLogin access absent,
managed-reader baseline/service-agent role preserved,and stopped/protected/unchanged
original identities/attachments/network/tags/metadata with the same idle batch.

The single phase is consumed. USD1.50 phase/USD14.50 cumulative approval does not
authorize a replacement. All worst cases USD14.4877151050 remain retained;no
reclaim/credit or final-bill claim. The [separate bounded reply-window proposal](../pyarrow-real-adapter-timeout-qualification-2027-01-01/REVIEW.md)
is unapproved/unstarted. Production remains contained,findingOPEN and original
2027-01-02T01:19:15Z deadline unchanged. No merge/original repair/deploy/full DASH-006 acceptance.
