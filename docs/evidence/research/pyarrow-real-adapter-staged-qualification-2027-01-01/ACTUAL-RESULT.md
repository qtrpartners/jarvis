# Actual result: correct IAM write; operator verifier failed

**Operator setup FAILED; adapter/supervisor runtime NOT RUN; cleanup PASS.**
Owner-approved review a632267 ran once at 2027-01-01T00:56:34.620459+00:00.
All50 source checks passed before admission. It created3keyless accounts,4custom
roles and an empty private bucket; four task grants were accepted and read back.
On the staged host-reader grant, the provider reordered members within the same
binding. The operator helper compared unsorted member lists and raised AssertionError.

The actual permission contents matched all four exact requests, including the
repository write. No wrong permission or provider API failure is observed. The
fault was in my extra operator-side assertion. Its failure marker stopped forward
work and was not removed/reinterpreted to continue. No mutation was repeated.
[Actual helper](ACTUAL-OPERATOR-SETUP.txt) and [result/receipt hashes](ACTUAL-RESULT.json).
The32 frozen lease assets remain unchanged; the delegated operator helper was
created during execution and was not part of that earlier bundle. The correction
now freezes and tests the helper before any new phase.

No job,VM,disk,key registration,native authentication,worker,supervisor or fault
exercise occurred. The existing production Cloud Run service-agent reader was
never added. The temporary host reader and other3grants were removed with fresh
etags,preserving unrelated members. The bucket and3new accounts were deleted once;
four roles are deleted/inactive in provider retention. No Compute/CloudRun LRO was
created. All24 mutation HTTP requests were accepted; this is not runtime success.

The task key was never registered. Its positively matched key pair and3empty owned
socket directories were removed; no task master/listener exists. Independent
read-only cleanup passes **220.422901 real seconds / 10 samples**,
finishing 2027-01-01T01:03:55.116923+00:00. It freshly verifies resources/accounts/grants/
local and OSLogin access absent,managed-reader baseline and existing service-agent
role preserved,originals stopped/protected/unchanged and same idle batch.

The one phase is consumed. Approved USD1.50 phase / USD14.50 cumulative limits
remain; full worst-case reservations USD13.2764821650 are retained,not reclaimed
or called a final bill. [The separate corrected-verifier proposal](../pyarrow-real-adapter-policy-qualification-2027-01-01/REVIEW.md)
requires fresh one-phase authority within the same cap; it has not started.

FindingOPEN and original2027-01-02T01:19:15Z deadline unchanged. Source PR174
remains775c7c3f with169 focused source tests/Ruff and50/50 current CI. The initial
native-route CI timeout is retained; its cause remains unresolved. No source merge,
original write/boot,deployment or full DASH-006 acceptance. Windows held/required.
