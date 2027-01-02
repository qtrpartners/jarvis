# UX-007/008 verification record

Objective: preserve shell/log child status, deliver approved merged local runtime
configuration, and provide consistent setup documentation with a runnable synthetic
first result. Authority: [P12](../PRODUCTION_PLAN.md) and the
[UX delivery plan](usability-efficiency-project-plan.md). Starting point: clean
`3e26d6b`, branch `fix/ux007-ux008-cli-docs-20270101`.

This record follows the production-project-template project brief, bounded
verification loop and release-readiness guidance at
`c5b331b82355a6dca150f0b1730e9f0cd6133361`. Jarvis release policy remains
authoritative. This is independent feature work; it does not deploy a release.

## Blocking rubric and budget

| Requirement | Blocking acceptance evidence |
|---|---|
| Failure signaling | Local/remote shell and logs retain 0, nonzero, SSH failure, signal and Ctrl+C status; timeout/missing executable remain actionable. |
| Configuration boundary | Generated configuration is checked locally for drift and projected through the existing runtime allowlist into a private temporary file; no operator coordinates, raw credentials, or generated pointer reach Docker. Cleanup covers success, failure and interruption. |
| Input and output compatibility | Role injection and option-shaped service names fail before execution; remote service arguments remain quoted; existing child streams and machine interfaces retain their format; completion is explicitly opt-in. |
| Documentation | User/contributor/operator paths are distinct; current versus planned commands are labeled; the copied synthetic example computes expected metrics and preserves existing files; toolchain references are generated and checked for drift. |

Maximum three evidence-changing correction passes or one engineering day, with
local tests and existing CI only. No paid cloud execution or provisioning. Stop
on credential exposure, privilege expansion, saved-work loss or unsafe cleanup.
Revert this feature commit to roll back; no state migration is required. A
reverted generated-config fix restores the old limitation and must not be
advertised as qualified behavior.

## Threat and authority boundaries

Inputs are local operator configuration, generated runtime mappings and explicit
CLI arguments. Docker/SSH remain external executables. New settings do not gain
runtime authority by appearing in `.env`; the existing deployment allowlist and
secret prohibition remain authoritative. Local manifest/overlay verification
does not query live Terraform or establish current cloud authorization. Remote
shells use their existing host configuration and authorization. Synthetic inputs
and results are development fixtures, never production or evaluation evidence.

## Evidence and remaining qualification

Verified locally on macOS ARM64 with Python 3.12.14 and the frozen dependency
lock. The documented uv 0.13.4 successfully synced the environment and built the
source distribution and wheel. No dependency lock or runtime image digest changed.

| Check | Result |
|---|---|
| `.venv/bin/ruff check .` | Passed. |
| `.venv/bin/mypy jobs ctl scripts/toolchain.py` | Passed, 148 source files. |
| `.venv/bin/python scripts/toolchain.py --check` | Passed; generated references are current. |
| Workflow YAML syntax and `git diff --check` | Passed. |
| Native host-only matrix command, before runtime extras | 56 passed; final added mount/generation checks are also covered by the full run. |
| `.venv/bin/python -m pytest -q --tb=short`, with local sockets/process signals permitted | **1,325 passed, 270 skipped**. Skipped integrations are not qualification evidence. |
| `uvx --from uv==0.13.4 uv build --out-dir /private/tmp/jarvis-ux007-ux008-build` | Source distribution and wheel built; inspected for CLI, example and toolchain sources. |

The initial sandboxed full run hit notebook/Unix-socket permission failures and
signal restrictions. Its affected files passed with those local capabilities
permitted (54 passed, 3 skipped), followed by the successful final full run above.
No checks were weakened or disabled to obtain that result.

The copied onboarding command is exercised natively from the guide's arguments,
using synthetic fixture `synthetic_v1`, date `2026-12-20`, seed 17, and a fresh
directory containing spaces/Unicode. It computes mean close 11.5 for two
instruments, writes the documented JSON, rejects production use, and refuses
to overwrite saved work. The existing launcher tests cover Docker argument
boundaries and child failures independently.

Three evidence-changing passes covered the core implementation, fault/completion
checks, and final configuration/platform review. Corrections included registering
the completion protocol, reusing the existing native runtime mapper so local
output/database paths survive projection, and preserving real Windows ACL setup
while mocking only workload child processes in the native tests. Runtime files
are removed after nonzero exit and interruption, configuration values remain out
of command arguments, and stale/missing/edited generated inputs fail before Docker.

Stop reason: this implementation slice passed the local rubric. Wider native OS
matrix and container execution require their actual runners; local host tests
do not establish those observations. Docker Desktop is incomplete/unavailable
on this host, so the real container example was not run here. The CPU image
workflow now runs it with networking disabled and an owned temporary filesystem;
the host matrix runs the regression tests and version-consistency check.

The future packaged facade's human/JSON output remains part of UX-001/007; legacy
shell/log streams remain unchanged. No cloud deployment, production release,
performance qualification or evaluation claim is made. Release reviewers must
inspect the pending matrix/container observations under the existing release
policy. P12 and packaged startup are not closed by this slice.
