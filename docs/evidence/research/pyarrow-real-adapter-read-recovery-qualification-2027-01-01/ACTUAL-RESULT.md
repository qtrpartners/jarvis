# Actual result: pinned package connection timeout; cleanup passes

**Qualification FAILED before watcher creation or worker entry.**
The owner-approved phase began 2027-01-01T03:29:06.890777+00:00 with source
`5cff5d82a5fd035af8729c470478221896e61c15` and all fifty exact-head CI checks passing. An initial price-read batch hit
429 before phase begin; after its per-minute cooldown, full fresh
admission passed without quota change or gate bypass. Exact schema, fixed-image
job readiness, six scoped grants and all three clean private VM/boot creates
passed. The job had zero executions.

## Confirmed cause and stopped forward work

The control guest published `CalledProcessError`. Its private serial output
identifies the first pinned `containerd.io` package GET:

```
curl: (28) Connection timeout after 10000 ms
```

The package URL, size and checksum are retained in [structured evidence](ACTUAL-RESULT.json).
The curl command had a ten-second connect timeout and no retry. It exited28
before package installation. This is a separate guest download failure; it is
not the previous operator TLS-handshake failure, nor a demonstrated common cause.
The underlying network cause remains unresolved.

The controller detected failure at 2027-01-01T03:34:07.347989+00:00 and preserved its marker.
The concurrently prepared watcher grants stopped before any grant was applied.
No watcher VM, scope/key registration, native authentication, source worker,
runtime version probe, job PATCH/submission/execution or intended SIGKILL ran.
The tested SDK read-recovery change was not reached. No guest, worker, action or
authentication was restarted. Diagnostic serial reads were restricted to the
newly owned guests. An initial method-name URL returned404; the documented
[`serialPort` GET](https://docs.cloud.google.com/compute/docs/reference/rest/v1/instances/getSerialPortOutput)
then captured all three logs. That read correction was not a mutation replay.

## Containment and cleanup

Operator control-plane readback proved all three exact new role VMs stopped,
their STOP operations DONE/error-free, and the same-UID job idle with zero
executions. The watcher was never created, so no independent-watcher containment
pass is claimed. The six actual grants, including both staged readers, were
removed; the managed identity, its role and prior reader baseline were preserved.
All three task VMs/auto-delete boots, idle job, empty state bucket and three task
accounts were deleted. The fourth VM and its disk never existed. Four custom
roles remain inactive in provider retention.

The task key was never registered. Profile absence was verified and no OSLogin
keys were modified. No native/IAP process or known-host file existed. The unused
keypair and three owned empty socket directories were removed. All **eleven known
provider operations are DONE/error-free**: nine Compute (three inserts, three
failure STOPs, three deletes), two Run (create/delete). No source forward mutation.

Independent cleanup passed **219.482356 real seconds /
10 samples**, at 2027-01-01T03:44:19.446186+00:00, proving task resource/account/
grant/key/local absence, inactive roles, managed baseline preservation and
unchanged stopped/protected originals with idle original batch. This is cleanup
evidence, not worker-loss/cancellation qualification.

## Prepared fix and remaining authority

A separate future bootstrap candidate retries only curl exit28 once, with the
same unauthenticated pinned GET. Both attempts share a 180-second acceptance
budget and the existing 190-second outer process allowance; the second transfer
gets only remaining time. It removes only its own regular partial file and
requires the original checksum before installation. Other curl/HTTP/certificate
and outer process errors are terminal. It retains per-package attempt/hash
receipts in readiness proof. Fifteen local tests and Ruff pass; it was **not
applied to this consumed phase** and has no GCP qualification yet.

The [fresh package-recovery review](../pyarrow-real-adapter-package-recovery-qualification-2027-01-01/REVIEW.md)
requires a new one-phase/cost decision. The USD1.50 phase/USD19 cumulative bounds
remain the consumed authority. All worst cases USD18.1214139250 stay retained;
none are reclaimed or called a final bill. No replacement start is approved.
Source5cff5d82 remains123 focused tests/all50CI; the bootstrap correction adds
local evidence, not a passing full qualification. Finding OPEN; original
deadline2027-01-02T01:19:15Z unchanged. No merge, original production boot/write,
image promotion/publication, deployment or full DASH-006 acceptance. Windows held/
required, patched clients and Safari's full Hub journey remain separate.
