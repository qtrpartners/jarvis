# Native quota exhaustion confirmed; historical500 explained with evidence limits

The corrected approved metadata run completes successfully. The actual native
HubConfig.environment is dev; base and managed scope registrations match the
runtime catalogue digests. Resource module SHA matches the local reproduction.
No workload, policy/charge reset, publication, browser, fixture or backup action
runs. [Raw bounded metadata](admission-ledger-evidence.json).

| Retained admission history | Measured value |
|---|---:|
| December28 small reservations |56 /102,480 CPU-seconds|
| December29 small reservations |94 /172,020 CPU-seconds|
| Next small reservation |1,830 CPU-seconds|
| Daily CPU limit |172,800 CPU-seconds|
| Requested total with next reservation |173,850 CPU-seconds: denied|
| Current unexpired running attempts |0|

Charges retain the full timeout/grace envelope even after failed/completed
sessions. This is daily reservation exhaustion, not current concurrency. The last
accepted reservation is18:44:01.560966 UTC, derived from native expiry minus its
reserved duration, inside the original Chrome run. That run starts with148
historical admissions and ends with150; the retained day totals are56+94=150.
Its synthetic Alice session has an admission attempt; Bob is failed without one.
Chrome records Bob-context500/no websockets while Alice has live websocket frames.
The later publication409 is independently recorded at lifecycle stage admission.
Together these support quota exhaustion and uncaught ResourceError as the500
explanation. **The original GCP exception stack and exact failed URL were never
captured.** Do not claim the real500 was reproduced by the later canary. The live
canary verified capture only; the actual ResourceError500 stack is a local test.

The [typed denial fix](../dash006-admission-denial-fix-2026-12-29/REVIEW.md) returns
503 without bypassing native quota, rechecks current grant/capacity, and retains
all charges. A full happy-path qualification cannot pass against this exhausted
UTC day. Admission's next native UTC day is the natural path; no record reset,
refund, quota increase, environment switch or waiver is authorized.

Operation a422f622f32b41288ee3f3140b968ccf consumes98 conservative seconds.
Independent VM readback confirms TERMINATED/original1800s STOP/no restart; safe
stop verified, no cleanup errors. **8573/9000s used,427 remain, USD2.35 unchanged.**
Fifteen starts consumed, none approved. Existing task-resource cleanup stays
verified. Fresh snapshot remains blocked:51,289,857-byte dump above unchanged50MB
guard. The read consumed its grant; no further start or qualification is included.
