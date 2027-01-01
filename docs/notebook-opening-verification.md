# UX-003 managed notebook opening: bounded verification

Authority: the first UX-003 client-opening slice in the
[usability plan](usability-efficiency-project-plan.md), building on installed
startup at `b54021d` / PR 184. Guidance: production-project-template
`c5b331b82355a6dca150f0b1730e9f0cd6133361`, project brief and bounded verification loop.

Outcome: installed `jarvis --open jupyter` and `--open marimo` reuse the selected
authorized Hub workspace, check actual client readiness, and open a protected
browser route without manual tunnels or token copying. Headless users receive a
credential-free URL. The explicit project/environment/profile remains unchanged.

## Blocking rubric

| Requirement | Acceptance evidence |
|---|---|
| Shared installed interface | Both `jarvis` and `ctl start` accept the same client options outside a checkout; existing terminal/default behavior stays compatible. |
| Authorized reuse | Existing workspace ensure/reconnect runs once; current identity, policy, environment, profile, image and owned-user endpoint are checked before and after readiness. A login rotation cannot send another identity's token to the prior user's server. |
| Client readiness | Probe the actual JupyterLab/Marimo route with bounded requests, response sizes and readiness retries. Login/error pages are not readiness evidence. Never follow cross-origin, cross-user, credential-bearing or unexpected redirects. |
| Browser/headless | Browser opening uses the Hub's current sign-in flow and a credential-free handoff route. `--no-browser` and `--json` open no browser and return a usable URL; browser failure returns a safe nonzero diagnostic with the prepared URL retained. |
| Restrictions | Production and unsupported local targets fail before mutation; no automatic target fallback. Dry-run/diagnose do not trigger lazy Marimo startup or browser opening. No secrets, app bodies or provider tracebacks appear in output. |
| Integration | Existing native Hub browser qualification uses returned handoff URLs for both apps and exercises peer denial. Native installer checks exercise the new options and supported headless interface. |

Budget: three evidence-changing local correction passes or one engineering day,
followed by the existing native CI qualification. No cloud provisioning, paid
target activation, new identity provider or Airflow/scheduler work. Stop on
credential exposure, privilege expansion, cross-user routing or retained-work loss.
Rollback restores the prior host wheel; owned workspaces and saved files remain.

Trust boundaries: target configuration supplies context, while the existing Hub
supplies current authority. CLI bearer material stays in request headers and is
never transferred to a browser or URL. Browser authentication remains the approved
Hub/PAM/OAuth flow. This slice supports existing managed Hub workspaces; local
Docker notebook adapters and AF-001 remain separate delivery/qualification work.
Normal terminal startup remains independent of notebook opening and scheduling.

## Local evidence

- Full regression suite with development, GCP, workspace and AWS/Azure client
  extras: **1,429 passed, 254 skipped**. Native Linux/root, provider and explicitly
  gated qualifications are not substituted by these skips.
- Focused client/actual-HTTP tests after the final redirect changes:
  **35 passed**, including canonical redirects, peer/credential-bearing redirect
  denial, login/wrong/oversized responses, bounded retries, policy changes,
  credential rotation, browser failure and production preflight denial.
- Actual HTTP tests check request integrity and absence of bearer, cookie and
  private page canaries from output/debug events. The first installed check
  caught a trace callback altering live transport kwargs; the correction preserves
  start-event arguments and redacts only diagnostic completion/failure events.
- The real isolated `uv tool install` check passed outside the checkout, including
  both entry points and both clients over an owned synthetic loopback fixture.
  The installed environment contains no Airflow, JupyterLab or Marimo runtime.
- Ruff, mypy (**155 source files**), toolchain consistency, workflow YAML parsing
  and whitespace checks passed. No dependency/lock changes were required.

## Native qualification boundary

The existing native installation matrix now exercises headless notebook opening.
The Linux tenancy job also runs a separate real Hub/PAM/browser test over a
fixture HTTPS frontend, preserving the existing kernel/resource/recovery test.
CLI requests trust the fixture CA with certificate and hostname verification;
Chromium trusts only the exact fixture key. Both apps must load through the
returned Hub URLs, reuse one owned session, deny a peer user's copied handoff,
and require normal sign-in in a fresh browser. Only controlled aggregate results
are retained in `notebook-opening.json`; no tokens, page bodies or raw logs.

Native results are recorded on the dependent draft PR after CI completes. This
record does not claim provider acceptance, full browser/platform qualification,
production rollout, AF-001 delivery or closure of the broader UX-003/IDE/XPL work.

The final host matrix runs all 135 cases together on every native host, followed
by the installed-wheel check. Windows has a 30-minute limit; other hosts retain
15 minutes. Quiet output, fail-fast errors and test durations preserve useful
failure logs. Native DACL verification and every client assertion remain enabled.

Initial Windows runs exceeded serial 15- and 30-minute budgets without publishing
a usable job log. Temporary, coverage-checked partitions localized the stall to
failure cases. The 1,048,577-byte response parameter generated a
1,048,662-character test ID; pytest exported 1,048,670 characters through
`PYTEST_CURRENT_TEST` to native subprocesses. Native child creation reproduced an
environment-size failure (`errno 7`) locally. Explicit short parameter IDs reduce
the longest collected ID to 156 characters, and the same native child then starts
successfully. The original oversized response body and every assertion remain
unchanged; a test-ID bound prevents recurrence. The diagnostic partitions are
removed from the final workflow.

The audit also found a fixture replacing process-wide `time.sleep`. A regression
assertion reproduced this isolation defect. The fixture now supplies a notebook
clock with real monotonic time and a local retry-delay stub, preserving normal
subprocess/security timing. The corrected full host-only suite passed all 135
cases in 6.15 seconds locally. No production code, dependency or native DACL check
was changed by these fixture corrections. Final native results are recorded on
the PR rather than treating diagnostic timeouts as qualification.
