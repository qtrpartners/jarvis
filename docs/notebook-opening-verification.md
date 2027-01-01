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

The serial Windows host suite exceeded both its former 15-minute budget and a
30-minute diagnostic budget, before installation; GitHub published timeout
annotations but no usable job log. CI now separates the 100 existing Windows host
tests plus the installed-wheel check from the 35 new notebook tests. Both Windows
jobs have a 30-minute limit, quiet output, per-test durations and fail-fast errors;
passing runs still execute all 135 cases. Other hosts retain their complete suite
and 15-minute limit. Native DACL verification and every client/installer assertion
remain enabled. Results of the separated native jobs are recorded on the PR.

The complete 35-case Windows notebook group also exceeded its serial 30-minute
budget. It now runs in four complementary groups (routing, failures, opening and
context), with a catch-all context selector for future cases. Actual collection
must prove disjoint coverage of all 35 cases; the existing 100-case host job and
the installed-wheel check remain separate. Every native DACL check is retained,
and every job keeps its 30-minute bound. This is test scheduling, not a reduction
of the supported behavior or security assertions.

A subsequent fixture audit found that the notebook unit tests replaced the
process-wide `time.sleep`. A regression assertion reproduced this clock leak.
The fixture now supplies a notebook-only clock with the real monotonic clock and
a local retry-delay stub; native subprocesses and security checks retain normal
timing. The notebook cases exercise 335 private-file helper calls versus 399 in
the existing host cases in a local diagnostic, so check volume alone did not
explain the Windows delay. No production code or native DACL check was changed
by the isolation correction.
