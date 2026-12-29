# macOS26 runner workaround review

Completed — the owner enabled Team and the API verified it. One exact-head,
first-attempt macOS26-xlarge job passes the OS26/ARM64 guard and original tests
in17s. GitHub's evaluator passes27 actual routing cases. The temporary selector
is removed. [Actual runner/cost model proof](completed-runner-proof.json) models
one rounded minute/USD0.102, not an invoice. [Current same-grant source binding](
../dash006-xlarge-source-binding-2026-12-29/REVIEW.md) preserves all47 approved
files and all five runtime modules, with only a CI-only Git change. The proposal
below is retained as historical planning; the active route is PR/head/attempt scoped.

Status: prepared only. No source, runner, billing or authentication change.
GitHub's standard macOS ARM64 pool is capacity-constrained. Jarvis's current
candidate has49 passing checks; the macOS26 host job has no assigned runner or
executed steps. One unchanged-label queue replay has been requested.

## Paid equivalent runner

The prepared patch changes only the macOS26 matrix entry's scheduling label to
`macos-26-xlarge`. It keeps the same displayed check name, OS major26, ARM64,
frozen Python/uv, complete commands, other four matrix entries and15-minute
job timeout. An explicit OS/architecture guard rejects an unexpected machine.
`git apply --check` passes and parsed workflow controls confirm unchanged tests.

GitHub's [larger-runner reference](https://docs.github.com/en/actions/reference/runners/larger-runners)
lists this as the5-core M2 ARM64 macOS option. Its current [published rate](
https://docs.github.com/en/billing/reference/actions-runner-pricing) is USD0.102/min,
so15 execution minutes estimate USD1.53. A proposed one-job USD2 ceiling is
separate from the approved USD2.35 GCP client-plan cap.

The organization currently reports **Free**. Larger runners require Team or
Enterprise and paid Actions access. A plan upgrade changes account-wide billing
and is **not included in the USD2 job proposal**. No plan, spending limit,
payment method or authentication scope has been changed. The organization API
reports larger-hosted runners unsupported; organization self-hosted visibility is
403 with the current connection. The repository has0 registered self-hosted runners.

The patch is not applied: applying it creates a new source head and would require
fresh CI plus a reviewed replacement of the exact GCP source/manifest binding.
The prior one-start approval remains unconsumed; it must not be duplicated or
silently rewritten for a changed manifest.

## Routes that avoid a plan change

- Continue a bounded number of standard-pool acquisition retries, only for jobs
  that never receive a machine or execute a step; this is not a reliable capacity
  fix and never counts a cancelled check as passing.
- Use an existing authorized macOS26 ARM64 self-hosted machine if one is available.
  The current local Mac reports15.1 and cannot establish the26 cell. Organization
  inventory is not visible with the current token; no broader scope was requested.

The required macOS gate stays intact. The GCP VM stays stopped until all50
exact-head checks and the applicable manifest-bound approval are valid.
