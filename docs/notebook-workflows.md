# Maintained notebooks in both editors

Generate a research project inside the shared workspace with
`ctl research init /data/notebooks/alpha --name alpha --owner alice`.
`notebooks/jupyter/study.ipynb` and its percent-source `study.py` are a Jupytext
pair. `notebooks/marimo/study.py` is a separate native Marimo application. Both
call `preview`, which loads the same maintained `src/rp_alpha/study.py:run`
function with the same pinned database inputs, date and seed. Recomputing a cell
does not submit batch work or publish a result. Keep submissions explicit in the
CLI research lifecycle.

Use Python 3.12 and the checked-in Jarvis lock; do not install dependencies inside
either editor. For a source checkout, the exact verification commands are:

```sh
uv sync --frozen --extra dev --extra gcp --no-install-package ray
uv run --frozen ctl research init /tmp/jarvis-alpha --name alpha --owner alice
uv run --frozen ctl research check /tmp/jarvis-alpha
cd /tmp/jarvis-alpha
/path/to/jarvis/.venv/bin/python -m pytest -q
```

Select `aws` or `azure` in place of `gcp` for that runtime. In a deployed image,
use its existing `ctl` and `python` directly. Generated tests seed isolated
synthetic databases; they execute Jupyter with a fresh kernel and Marimo with a
fresh interpreter, validate the native graph with `marimo check --strict`, and
leave source outputs untouched. The platform regression also compares every
returned Marimo metric against the shared preview result, including the seed.
`ctl research check` only inspects source; it never executes user notebooks and
does not require Marimo in the portable host CLI. Legacy root-level paired
Jupyter notebooks remain supported. Scratch notebooks remain outside acceptance.

For Jupyter, synchronize and strip outputs using the frozen runtime:

```sh
python -m jupytext --sync notebooks/jupyter/study.ipynb
python -m nbconvert --to notebook --ClearOutputPreprocessor.enabled=True --inplace notebooks/jupyter/study.ipynb
ctl research check .
python -m pytest -q
```

Review Jupytext's pairing diff before committing. Native Marimo source has no
stored cell outputs and must not be processed with Jupytext. Validate it with
`python -m marimo check --strict notebooks/marimo/study.py`; review imports,
cell dependency changes, application configuration and shared-function changes.
The source input guard applies to both formats and shared code. It is a review
guard, not a sandbox; tests execute only reviewed maintained applications.

## Access and service lifecycle

For an individually authorized managed Hub workspace, use installed
`jarvis --remote --open jupyter` or `jarvis --remote --open marimo`.
The command reuses the selected workspace, checks readiness and opens a protected
Hub sign-in route without manual tunnels or notebook token copying. Add
`--no-browser` for URL output. See [managed notebook opening](terminal-start.md#open-a-managed-notebook).
Production editors are disabled through this interface.

The following instructions apply to separately operated Compose notebook services.
Enable Marimo through the reviewed deployment configuration described in
[Marimo operations](marimo-operations.md). Both services use the same image and
durable workspace. Open a loopback tunnel through the approved SSH route:

```sh
ssh -N -L 8888:127.0.0.1:8888 -L 2718:127.0.0.1:2718 NOTEBOOK_HOST
```

Open `http://127.0.0.1:8888/lab` or `http://127.0.0.1:2718/`. Enter the Marimo
token into its login form from the approved secret manager; never append it to a
URL, shell command, notebook or ticket. Use the project's native file in each UI.
`ctl shell notebook` opens Jupyter; `ctl shell notebook --service marimo` opens
the Marimo container. `ctl logs notebook --service marimo` selects its logs.

On the GCP notebook host, `sudo systemctl stop jarvis-compose@notebook.service`
and `sudo systemctl start jarvis-compose@notebook.service` stop/start the whole
role. The supervisor owns both editors; do not fight it by independently stopping
a container. To disable only Marimo, set `RP_NOTEBOOK_MARIMO_ENABLED = false` in the runtime section of
reviewed configuration, render it, and deploy through the transactional release
path. Never remove the shared volume. Save and commit before a release or restart.

## User-selected migration

Keep the original committed notebook and work on a new file on a branch. First
move reusable analysis into a pure `src/` function and prove its existing fixture
result. Create a new native file in Marimo's UI, import that function, and call it
from a cell with explicit inputs. Native conversion is a source migration, not a
renaming or pairing operation. Do not overwrite the `.ipynb` or percent source.

Review repeated assignments, cell execution-order assumptions, mutable globals,
IPython magics, shell commands, widgets, display extensions and custom JavaScript
individually. Their semantics do not transfer automatically to Marimo's reactive
graph. Split repeated variable definitions and make effects explicit; move batch
submissions and durable writes out of reactive preview cells. Embedded attachments,
saved output and incidental metadata are not execution evidence. Do not execute
an unreviewed conversion just to make its graph pass.

Run strict native validation, both format-specific hygiene checks, and clean
fixture tests before review. Compare all numeric metrics, input pins and seed
against the retained original. Commit both versions until the researcher accepts
the migration. Revert the new file independently if rollback needs an older
Marimo version; the original remains available to Jupyter.
