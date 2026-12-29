# Chrome-only qualification verification

Subject: PR160 `4e099c1d1b7a6d2f06b686be180afa36b0a27664`, the same five runtime
module hashes used by the complete native Firefox PASS. Owner: Joshua Myers.
The executed Firefox→Chrome bundle remains immutable. This new preparation has
no owner receipt, claim or provider run. One new start requires explicit approval.

The confirmed integration failure is `FileExistsError` at Chrome helper HOME
creation: the coordinator creates HOME before invoking the helper. The correction
accepts an existing directory only when lstat confirms a directory, current UID
and mode0700. Symlinks, files, foreign ownership and public modes fail before
launch; a pre-existing Chrome profile still fails. No CA pin, TLS validation,
sandbox, browser journey or authorization threshold changes.

| Gate | Verification and disposition |
|---|---|
| Confirmed cause | New integration tests on original helper: one pass/five failures, including the exact existing-HOME FileExistsError. Corrected helper: all six pass, exercising launch/close/CA installation and unsafe HOME rejection. |
| Actual Chrome bootstrap | Native Chrome159.0.8154.113 calls the byte-identical corrected helper with a coordinator-created HOME and local fixture CA substituted in memory only. Three approved origins return normal TLS200 in two contexts; cookies remain independent; a fresh profile rejects the CA and a separate same-CA leaf outside the DNS suffix is rejected. Task HOME/profile/CA/keys/config/listeners are removed. This is local prerequisite evidence, not a GCP pass. |
| Local negative controls | An initial subdomain control confirms DNS constraints allow suffix descendants. An initial mixed-SAN control rejects the complete leaf because it also names an outside host. The final control uses separate SNI leaves to isolate positive and outside-suffix cases. The GCP relay remains restricted to exactly three configured origins. Original failed controls are retained separately. |
| Exact source | All five runtime modules and the original integrated BrowserProbe remain unchanged. Loaded modules/live PID must match before/after Chrome. The retained Firefox report, after-Firefox module proof and prior cleanup are hash-bound and checked before a new claim. |
| Client window | Chrome only, full400s child/420s command,120s post-case reserve. Case preparation requires720s; launch requires540s. No clipping. Both synthetic browser journeys reach both persistent observers or stop at the first failed gate. |
| Resource authority | 7676+1000+120=8796 within unchanged9000s/USD2.35. Ten starts consumed; request exactly one more. Missing/old/wrong receipt blocks before CI/cloud/run creation. No receipt is created by preparing the schema. |
| Regression | 267 tests and2 subtests pass in9.36s; changed helpers/tests pass Ruff with inherited long lines excluded. The full suite requires task-owned Unix sockets and was run with that local permission. A strict float-equality test was corrected to approximate sub-nanosecond arithmetic; no runtime time gate changed. |
| CI and state | All50 exact-head checks pass; PR remains draft/open/unmerged. Retained VM is independently TERMINATED with original1800s STOP policy and automatic restart disabled. |

Stop on first required failure, source drift, authorization ambiguity, failed CI,
cleanup uncertainty or budget exhaustion. No automatic retry, merge, rollout or
full owner acceptance. Windows remains held; Safari automation remains Disabled.
No private backup contents are accessed. Other client/matrix cells remain open.
