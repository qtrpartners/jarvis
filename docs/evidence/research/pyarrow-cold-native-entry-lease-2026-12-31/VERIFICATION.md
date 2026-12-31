# Lease preparation verification

Owner: joshuamyers22. Scope: one manual cold-host inventory/inert-copy phase,
with explicit owner resource/budget approval before key registration/acquisition.
Material preparation is complete; live inventory/rehearsal acceptance is pending.

| Dimension | Blocking threshold | Preparation result |
|---|---|---|
| Operational outcome | Three reviewed inventories, three native mask/restoration/final-inhibition results and36 model cases | Not executed; no live qualification claimed |
| Safety/abort behavior | Wrong scope/source/identity/readiness/time/budget cannot acquire or advance; cleanup accepts only owned new identities |116 tests pass |
| Native transport | Strict explicit identity, one authentication, reused native mux, no dead-master fallback | Prior non-root GCP probe plus final loopback proof; new GCP master/root still required |
| Supply chain | All13 frozen assets bound; five runtime modules match CI source, original payload/bootstrap unchanged | Pass; package initializer remains the previously frozen empty stub |
| Source CI | All50 checks on the exact frozen PR173 head | Pass; fresh metadata retained; rechecked before acquisition |
| Resource/cost | One helper/copy phase, provider1500s DELETE, action margins, cleanup75minutes, USD0.50/USD7.50 approval | Prepared; owner approval absent |
| Privacy/release boundary | Restricted metadata/logs remain private; no original writes/boots, merge or deployment; real adapter remains unqualified | Explicit in plan/runbook; production remains NO-GO |

The final local suite covers106 earlier guard/entry/root cases plus eight added
admission failures and two I/O regressions, **116 total**. Ruff passes for the
guards, reader, observer, bootstrap, native entry/mux/root/parser, preflight and
fixture/test sources. The zip duplicate-member refusal test intentionally emits
one warning; it verifies rejection rather than importing duplicate code.

The real local fixture uses native OpenSSH and an already installed task-local
Paramiko environment. It opens one temporary loopback listener and temporary
fixture key/socket directory, runs the production native builder, replaces only
the IAP transport/destination with localhost, and verifies nine commands through
one authenticated connection. The two public-key offer/signature callbacks are
not counted as two sessions. It closes the master, checks missing-master refusal
without a new connection, and removes the fixture resources. No GCP call, OS
Login change or host SSH setting change occurs. Bindings are in
`LOCAL-MASTER-PROOF.json`; the fixture is reproducible from the included source.

Earlier preparation checks remain distinguishable from the final pass:

- The unit fixture initially used pytest's long directory for the Unix socket.
  The short-socket guard refused it. The fixture now creates/removes a short
  owned mode0700 directory under `/private/tmp`, matching the planned operator.
- The first real fixture generated a mode0644 public file. The private-file
  guard refused it. The fixture was changed to0600, matching the actual prepared
  task files. No production control was weakened.
- A catalog read returned429. Later provider detail identified a per-minute
  request limit; a bounded later full read passed with the same identity and
  quota. The failed read and metadata remain private and are not called a pass.
  An optional `fields=None` parameter error in the exploratory exact-SKU lookup
  was fixed and covered by a regression; the lease retains the verified v1
  catalog reader. No quota increase or alternate identity was used.
- The original inert payload's empty `scripts/__init__.py` differs from source's
  docstring-only initializer. This is recorded as a package stub, not falsely
  described as a sixth identical runtime module. All five executable runtime
  modules and the original zip/bootstrap bytes remain unchanged.

The historical GCP public-key rejection remains unproved. The successful
authentication diagnostic varied pre-registration/readiness and explicit native
conditions together; it did not isolate the earlier failing condition. This
lease's helper-first gate tests the resulting path before any copy exists.

No real production cloud adapter/supervisor failure drill, original boot/offline
repair, physical production restore, patched-image browser acceptance, Safari
full Hub journey or Windows qualification is established by these controls.
No production approval or full owner acceptance is requested. Existing incident
deadlines and the OPEN finding remain unchanged.
