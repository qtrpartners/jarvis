"""Generate an immediately testable research project for the frozen Jarvis runtime."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import jupytext
import nbformat

from ctl.commands._util import REPO_ROOT
from jobs.common.research.models import ResearchError


def initialize(destination: Path, name: str, owner: str) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", name) or not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]{0,62}", owner
    ):
        raise ResearchError("project and owner must use safe logical identifiers")
    if destination.exists() and any(destination.iterdir()):
        raise ResearchError("research project destination must be empty")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    for folder in (
        f"src/rp_{name}",
        "notebooks/jupyter",
        "notebooks/marimo",
        "notebooks/scratch",
        "tests",
        "reports",
        "environment",
        ".github/workflows",
    ):
        (destination / folder).mkdir(parents=True, exist_ok=True)
    files = {
        ".gitignore": (
            ".research/\nreports/*\n!reports/.gitkeep\n__pycache__/\n"
            ".pytest_cache/\n.ipynb_checkpoints/\n"
        ),
        "src/rp_" + name + "/__init__.py": "",
        "src/rp_"
        + name
        + "/study.py": '''"""Shared maintained function for notebook preview and durable batch."""
import numpy as np


def run(context):
    prices = context.table("prices").column("close").to_pylist()
    return {"mean_close": float(np.mean(prices)) * context.parameters["scale"],
            "instrument_count": float(len(prices)),
            "seed_draw": float(np.random.default_rng(context.seed).random())}
''',
        "research.toml": f'''schema_version = 1
[project]
name = "{name}"
owner = "{owner}"
entrypoint = "rp_{name}.study:run"
universe_role = "universe"
[[inputs]]
role = "universe"
dataset = "universe"
day_offset = -1
[[inputs]]
role = "prices"
dataset = "prices"
day_offset = 0
[parameters.defaults]
scale = 1.0
[parameters.schema]
type = "object"
required = ["scale"]
additionalProperties = false
[parameters.schema.properties.scale]
type = "number"
minimum = 0
maximum = 100
[cache]
deterministic = false
# Enable only for reviewed deterministic code, with an owner-provisioned policy.
# policy = "active_v1"
''',
        "report.json": json.dumps(
            {
                "schema_version": 1,
                "title": "Research results",
                "subtitle": "Reviewed results from immutable database snapshots",
                "sections": [
                    {
                        "id": "summary",
                        "title": "Summary",
                        "kind": "text",
                        "text": "Describe the question, assumptions and limitations here.",
                    },
                    {
                        "id": "results",
                        "title": "Results",
                        "kind": "metrics",
                        "metrics": [
                            {"key": "mean_close", "label": "Mean close", "decimals": 4},
                            {"key": "instrument_count", "label": "Instrument count", "decimals": 0},
                        ],
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        "pyproject.toml": f"""[project]
name = "rp-{name.replace("_", "-")}"
version = "0.1.0"
requires-python = ">=3.12,<3.13"
[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
""",
        "jupytext.toml": (
            'formats = "ipynb,py:percent"\n'
            'notebook_metadata_filter = "kernelspec,language_info,jupytext"\n'
            'cell_metadata_filter = "tags"\n'
        ),
        "tests/test_study.py": f'''from datetime import date
from pathlib import Path

from jobs.common.research.api import preview
from jobs.common.research.fixture import seed
from jobs.common.research.project import execute_notebooks


def test_governed_example(tmp_path, monkeypatch):
    for key,value in seed(tmp_path,"{name}","{owner}").items():
        monkeypatch.setenv(key,value)
    result = preview(Path(__file__).resolve().parents[1],date(2026,12,20),seed=17)
    assert result["mean_close"] == 11.5
    assert result["instrument_count"] == 2.0
    execute_notebooks(Path(__file__).resolve().parents[1])
''',
        "reports/.gitkeep": "",
        "OWNERS.toml": f'owner = "{owner}"\nreview_required = true\n',
        "DATA_CONTRACTS.md": (
            "Use approved database publications, a historical universe and UTC cutoffs.\n"
            "Record licensing, adjustments and quality in the approved catalog.\n"
            "No market-file or vendor fallback.\n"
        ),
        "README.md": """# Reproducible research project

Use the frozen Jarvis runtime identified by `environment/uv.lock`. Run
`ctl research check .` and `python -m pytest -q` before review. Tests create
an isolated synthetic database; they require no vendor credentials or live data.
The generator creates an initial commit in this independent Git repository.
Commit subsequent edits before publication.
The Jupyter notebook in `notebooks/jupyter/` is paired with percent source;
clear its outputs with nbconvert and then sync the paired source with Jupytext
before committing (exact commands are in the workflow guide). The native Marimo application
in `notebooks/marimo/` is independent Python source: never pair it with Jupytext.
Both preview the same maintained function with pinned inputs and a fixed seed.
Scratch notebooks are not publication evidence. In the frozen runtime, run
`python -m marimo check --strict notebooks/marimo/study.py` and
`python -m pytest -q`; tests execute both formats with fresh interpreters.
See Jarvis `docs/notebook-workflows.md` for editor access and migration steps.

Preview and batch use the same maintained `src/` function. Use
`ctl research build . --base-image <approved-immutable-image> --tag <project-image>`
then `ctl research run . --image <immutable-image> --date 2026-12-20`.
Set the reviewed analysis/resource profiles in the caller environment first.
Use `ctl research status`, `logs`, `cancel` and `result` with the returned receipt.
Remote targets must be provisioned with the same project image and least-privilege
execution identity; the generated workflow requires `JARVIS_RESEARCH_IMAGE` to be
an immutable approved Jarvis runtime image. No workflow clones research into prod.
""",
        ".github/workflows/research.yml": """name: research
on: [push, pull_request]
permissions:
  contents: read
jobs:
  verify:
    runs-on: ubuntu-latest
    container:
      image: ${{ vars.JARVIS_RESEARCH_IMAGE }}
      # Disposable CI overlay only; published runtime remains non-root and frozen.
      options: --user 0:0
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - name: Check immutable CI runtime reference
        env:
          RESEARCH_IMAGE: ${{ vars.JARVIS_RESEARCH_IMAGE }}
        run: test "${RESEARCH_IMAGE#*@sha256:}" != "$RESEARCH_IMAGE"
      - name: Install frozen CI tools while retaining the selected profile
        run: |
          case "$RP_IMAGE_PROFILE" in
            core) PROFILE_EXTRA="" ;;
            quant|ml|gpu) PROFILE_EXTRA="--extra $RP_IMAGE_PROFILE" ;;
            *) exit 2 ;;
          esac
          uv sync --project /app --frozen --extra dev \\
            --extra "$RP_IMAGE_CLOUD" --no-install-package ray $PROFILE_EXTRA
          python -m jobs.common.profiles bake \\
            --profile "$RP_IMAGE_PROFILE" --cloud "$RP_IMAGE_CLOUD"
      - run: ctl research check .
      - run: python -m pytest -q
""",
    }
    for name_, content in files.items():
        (destination / name_).write_text(content)
    lock = REPO_ROOT / "uv.lock"
    if not lock.exists():
        import importlib.resources

        raw_lock = (
            importlib.resources.files("jobs.common.research").joinpath("platform.lock").read_bytes()
        )
    else:
        raw_lock = lock.read_bytes()
    (destination / "environment/uv.lock").write_bytes(raw_lock)
    notebook = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_markdown_cell(
                "# Governed research\nThis notebook previews the maintained function. "
                "Durable results come from batch with pinned database inputs."
            ),
            nbformat.v4.new_code_cell(
                "from datetime import date\nfrom pathlib import Path\n"
                "from jobs.common.research.api import preview\n\n"
                "from jobs.common.research.project import find_project\n\n"
                "project = find_project(Path.cwd())\n"
                "metrics = preview(project,date(2026,12,20),seed=17)\nmetrics"
            ),
        ],
        metadata={
            "jupytext": {"formats": "ipynb,py:percent"},
            "kernelspec": {"display_name": "Python 3", "name": "python3", "language": "python"},
            "language_info": {"name": "python"},
        },
    )
    nbformat.write(notebook, destination / "notebooks/jupyter/study.ipynb")
    jupytext.write(notebook, destination / "notebooks/jupyter/study.py", fmt="py:percent")
    (destination / "notebooks/marimo/study.py").write_text("""import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    from datetime import date
    from jobs.common.research.api import preview
    from jobs.common.research.project import find_project

    return date, find_project, mo, preview


@app.cell
def _(date, find_project, mo, preview):
    project = find_project(mo.notebook_dir())
    metrics = preview(project, date(2026, 12, 20), seed=17)
    assert metrics["mean_close"] == 11.5
    assert metrics["instrument_count"] == 2.0
    metrics  # noqa: B018
    return (metrics,)


if __name__ == "__main__":
    app.run()
""")

    for command in (
        ["git", "init", "-b", "main", str(destination)],
        ["git", "-C", str(destination), "add", "."],
        [
            "git",
            "-C",
            str(destination),
            "-c",
            "user.name=Jarvis Scaffold",
            "-c",
            "user.email=jarvis-scaffold@example.invalid",
            "commit",
            "-m",
            "Initialize research project",
        ],
    ):
        subprocess.run(command, check=True, capture_output=True)
