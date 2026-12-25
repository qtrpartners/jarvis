"""Clean source snapshots and strict, reviewable notebook projects."""

from __future__ import annotations

import ast
import hashlib
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.models import BuildContract, ResearchError


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(project: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(project), *args], capture_output=True, check=False)
    if result.returncode:
        raise ResearchError("research project needs an initialized Git repository")
    return result.stdout.decode().strip()


def configuration(project: Path) -> dict[str, Any]:
    value = tomllib.loads((project / "research.toml").read_text())
    if (
        value["project"]["entrypoint"].split(":")[0].split(".")[0]
        != "rp_" + value["project"]["name"]
    ):
        raise ResearchError("entrypoint must belong to the generated project package")
    return value


def source_contract(project: Path, *, clean: bool = True) -> BuildContract:
    project = project.resolve()
    if Path(git(project, "rev-parse", "--show-toplevel")).resolve() != project:
        raise ResearchError("project must be its own Git worktree")
    if clean and git(project, "status", "--porcelain"):
        raise ResearchError("published research requires a clean committed project")
    files = git(project, "ls-files", "-z").split("\x00")
    hashes = {}
    for name in files:
        if not name:
            continue
        path = project / name
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(project)
            or path.suffix.lower() in {".csv", ".parquet", ".sqlite", ".db", ".pem", ".key"}
            or path.name.startswith(".env")
        ):
            raise ResearchError(
                "source snapshots cannot contain data files, symlinks or credentials"
            )
        if path.stat().st_size > 5_000_000:
            raise ResearchError("research source file exceeds the size limit")
        hashes[name] = sha(path.read_bytes())
    config = configuration(project)["project"]
    return BuildContract(
        project=config["name"],
        entrypoint=config["entrypoint"],
        code_commit=git(project, "rev-parse", "HEAD"),
        source_files=hashes,
        code_tree_hash=sha(canonical_json(hashes)),
        dependency_lock_hash=sha((project / "environment/uv.lock").read_bytes()),
    )


def verify_source(project: Path, contract: BuildContract) -> None:
    if sha(canonical_json(contract.source_files)) != contract.code_tree_hash:
        raise ResearchError("source tree descriptor changed")
    for name, digest in contract.source_files.items():
        path = project / name
        if (
            not path.resolve().is_relative_to(project.resolve())
            or path.is_symlink()
            or not path.is_file()
            or sha(path.read_bytes()) != digest
        ):
            raise ResearchError("built research source does not match its committed snapshot")


def find_project(start: Path) -> Path:
    """Find the adjacent research root from either editor's working directory."""
    current = start.resolve()
    for _ in range(5):
        if (current / "research.toml").is_file() and (current / "src").is_dir():
            return current
        current = current.parent
    raise ResearchError("notebook must run inside its research project")


def designated_notebooks(project: Path, suffix: str) -> list[Path]:
    """Retain legacy Jupyter projects; never include scratch notebooks."""
    root = project / "notebooks"
    paths = (
        [*root.glob("*.ipynb"), *(root / "jupyter").glob("*.ipynb")]
        if suffix == ".ipynb"
        else list((root / "marimo").glob("*.py"))
    )
    for path in paths:
        if path.is_symlink() or not path.resolve().is_relative_to(project.resolve()):
            raise ResearchError("designated notebook must be a project-owned regular file")
    return sorted(paths)


def check_notebooks(project: Path) -> None:
    import jupytext
    import nbformat

    from jobs.common.research.source_guard import check

    for path in sorted((project / "src").rglob("*.py")):
        if check(path):
            raise ResearchError("research source uses an alternate data-input route")
    paths = designated_notebooks(project, ".ipynb")
    native = designated_notebooks(project, ".py")
    if not paths and not native:
        raise ResearchError("project requires a designated notebook")
    for path in paths:
        notebook = nbformat.read(path, as_version=4)
        nbformat.validate(notebook)
        if set(notebook.metadata) - {"kernelspec", "language_info", "jupytext"}:
            raise ResearchError("notebook has unreviewed or incidental metadata")
        for cell in notebook.cells:
            if set(cell.metadata) - {"tags"}:
                raise ResearchError("notebook cell has unreviewed metadata")
            if cell.cell_type == "code" and (cell.outputs or cell.execution_count is not None):
                raise ResearchError("maintained notebook outputs must be stripped")
        paired = path.with_suffix(".py")
        if not paired.exists():
            raise ResearchError("notebook has no paired percent source")
        text_notebook = jupytext.read(paired)
        if [(cell.cell_type, cell.source) for cell in notebook.cells] != [
            (cell.cell_type, cell.source) for cell in text_notebook.cells
        ]:
            raise ResearchError("paired notebook inputs differ")
        if check(path) or check(paired):
            raise ResearchError("notebook uses an alternate data-input route")
    for path in native:
        try:
            tree = ast.parse(path.read_text())
        except SyntaxError as error:
            raise ResearchError("native notebook is not valid Python") from error
        if not any(
            isinstance(node, ast.Import) and any(alias.name == "marimo" for alias in node.names)
            for node in tree.body
        ) or not any(
            isinstance(node, ast.FunctionDef) and node.decorator_list for node in tree.body
        ):
            raise ResearchError("native notebook must declare a Marimo application and cells")
        if check(path):
            raise ResearchError("native notebook uses an alternate data-input route")


def write_build_contract(project: Path, destination: Path) -> BuildContract:
    contract = source_contract(project)
    check_notebooks(project)
    destination.write_text(contract.model_dump_json(indent=2) + "\n")
    return contract


def execute_notebooks(project: Path) -> None:
    """Execute designated notebooks with a fresh interpreter; never persist outputs."""
    import json
    import os
    import sys
    import tempfile

    import nbformat
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    from nbclient import NotebookClient

    check_notebooks(project)
    with tempfile.TemporaryDirectory(prefix="jarvis-research-kernel-") as temporary:
        kernel = Path(temporary) / "research"
        kernel.mkdir()
        (kernel / "kernel.json").write_text(
            json.dumps(
                {
                    "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                    "display_name": "Frozen research runtime",
                    "language": "python",
                }
            )
        )
        for path in designated_notebooks(project, ".ipynb"):
            manager = KernelManager(
                kernel_name="research",
                kernel_spec_manager=KernelSpecManager(kernel_dirs=[temporary]),
            )
            try:
                NotebookClient(nbformat.read(path, as_version=4), km=manager, timeout=120).execute(
                    cwd=str(project.resolve()), env=dict(os.environ)
                )
            finally:
                if manager.has_kernel:
                    manager.shutdown_kernel(now=True)
    # Runtime-only validation keeps the portable host CLI free of editor dependencies.
    # Each application runs in a fresh interpreter, without persisting cell outputs.
    for path in designated_notebooks(project, ".py"):
        for arguments in (
            ["-m", "marimo", "check", "--strict", str(path.resolve())],
            [
                "-c",
                "import runpy,sys; runpy.run_path(sys.argv[1])['app'].run()",
                str(path.resolve()),
            ],
        ):
            result = subprocess.run(
                [sys.executable, *arguments], cwd=project, capture_output=True, timeout=120
            )
            if result.returncode:
                raise ResearchError("native notebook validation or clean execution failed")
    check_notebooks(project)
