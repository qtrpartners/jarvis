# Native controller feasibility: initial P10 spike

Status: feasibility demonstrated for import/help only, 2026-12-24. No required
OS lifecycle cell is qualified. Platform/developer experience own the next slice;
Joshua Myers is the accountable maintainer for this requested investigation.

The current CLI can import and display help on macOS arm64/Python 3.12 without
Airflow or any provider extra installed. The root package manifest still requires
Airflow and the full notebook/scientific runtime, so ordinary `uv sync` is not a
Windows host-controller installer. This experiment does not change packaging.

## Evidence

- [Machine-readable aggregate](evidence/cross-platform/controller-feasibility-2026-12-24.json)
  records source/lock identity, host, installed package versions, absent Airflow
  and provider distributions, and the actual CLI help exit code. No credentials,
  private paths or raw logs are retained.
- The isolated probe began with missing `pandas`, then `pydantic-settings`;
  `ctl.research.service` eagerly imports `jobs.common.storage`, and the latter
  imports pandas and runtime configuration. These are real host dependencies
  today even when only help is requested. Notebook/scaffold imports also require
  Jupytext/nbformat/nbclient. Do not describe the current controller as Typer-only.
- Fifteen direct inputs constrained to current `uv.lock` registry versions resolve
  to binary wheels for macOS x86_64/arm64 and Linux x86_64/arm64 (49 distributions
  each), plus Windows x86_64 (51). This is resolver evidence, not execution on those
  hosts, an operating-system-version support promise, or full runtime portability.
- The fresh macOS probe environment installs the 49-package locked subset, with
  no editable project install that would pull mandatory runtime dependencies.
  `python -m scripts.controller_feasibility` imports source from the checkout.

The direct inputs were `typer`, `pydantic`, `pydantic-settings`, `fsspec`, `pyarrow`,
`numpy`, `pandas`, `polars`, `tenacity`, `nbformat`, `jupytext`, `jsonschema`,
`psycopg[binary]`, `httpx` and `nbclient`. Registry versions and transitive
constraints came from the authoritative `uv.lock`; temporary resolver files live
under ignored `.runtime` and are not a second maintained lock.

## Reproduce the import check

In an environment containing the controller subset, run from the repository root:

```sh
python -m scripts.controller_feasibility
```

The script records whether Airflow is actually importable, so running it in the
full runtime cannot accidentally count as an Airflow-free result. Check the
installed inventory as well as the exit code. To repeat resolution, create a
temporary constraints file from registry package versions in `uv.lock`, list the
15 direct inputs above, and use `uv pip compile --only-binary :all:` with Python
3.12 and each target (`x86_64-pc-windows-msvc`, `x86_64-apple-darwin`,
`aarch64-apple-darwin`, `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`).
Install the selected output into a fresh venv before running the probe.

## Next bounded implementation

1. XPL-001: pin exact OS/PowerShell/WSL/Docker/browser versions and minimum host
   resources, then agree the host-package versus Linux-runtime version contract.
2. XPL-002: split controller installation from Airflow/provider/runtime-only
   dependencies. Reduce eager scientific/notebook imports where there is a clear
   boundary, preserving real command behavior and frozen lock compatibility.
3. XPL-003: centralize UID/GID and path handling. Existing local launch code in
   `ctl/commands/run.py` and `ctl/research/backends.py` still calls `os.getuid()` and
   `os.getgid()`. Do not silently switch Windows runs to root or claim that a
   simulated platform flag verifies Docker Desktop bind-mount ownership.
4. Add native host CLI CI and supervised Windows/WSL2/macOS/Linux Docker tests for
   quoting, spaces/Unicode, ACLs, cancellation/child cleanup and persistence. Keep
   the Linux process-group supervisor inside its Linux runtime.

P10 remains required and incomplete. Image architecture, sleep/reboot, IDE/browser,
upgrade/rollback/removal, keychain and remote reconnect checks retain their separate
acceptance rows in [the cross-platform plan](cross-platform-delivery-plan.md).
