"""Review guard for maintained analysis sources, not a Python sandbox.

Reject direct acquisition/storage/driver imports and alternate row-input APIs.
Run on private research code before publication as well as Jarvis examples.
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

FORBIDDEN_IMPORTS = {
    "requests",
    "httpx",
    "urllib",
    "aiohttp",
    "socket",
    "websockets",
    "subprocess",
    "sqlite3",
    "psycopg",
    "psycopg2",
    "sqlalchemy",
    "duckdb",
    "fsspec",
    "gcsfs",
    "s3fs",
    "adlfs",
    "boto3",
    "google",
    "azure",
    "yfinance",
    "importlib",
}
FORBIDDEN_CALLS = {
    "open",
    "exec",
    "eval",
    "__import__",
    "read_parquet",
    "read_csv",
    "read_json",
    "read_sql",
    "read_sql_query",
    "read_sql_table",
    "read_feather",
    "read_pickle",
    "scan_parquet",
    "scan_csv",
    "read_table",
    "read_text",
    "read_bytes",
    "urlopen",
    "connect",
    "execute",
    "executemany",
    "system",
    "popen",
}


def violations(source: str) -> list[str]:
    tree = ast.parse(source)
    errors: list[str] = []
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
            if any(item.name in FORBIDDEN_CALLS for item in node.names):
                errors.append(f"line {node.lineno}: alternate input API import")
            # Importing storage helpers under aliases must not bypass the guard.
            if node.module == "jobs.common" and any(item.name == "storage" for item in node.names):
                modules.append("jobs.common.storage")
        if any(
            module.split(".")[0] in FORBIDDEN_IMPORTS or module.startswith("jobs.common.storage")
            for module in modules
        ):
            errors.append(f"line {getattr(node, 'lineno', 0)}: direct data-input/driver import")
        if isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else node.func.attr
                if isinstance(node.func, ast.Attribute)
                else ""
            )
            if name in FORBIDDEN_CALLS:
                errors.append(f"line {node.lineno}: alternate input or execution API")
    return errors


def check(path: Path) -> list[str]:
    if path.suffix == ".ipynb":
        notebook = json.loads(path.read_text())
        return [
            f"cell {index}: {error}"
            for index, cell in enumerate(notebook["cells"])
            if cell["cell_type"] == "code"
            for error in violations("".join(cell["source"]))
        ]
    return violations(path.read_text())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    errors: list[str] = []
    for path in parser.parse_args().paths:
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for file in files:
            if file.suffix not in {".py", ".ipynb"}:
                continue
            try:
                errors.extend(f"{file}: {error}" for error in check(file))
            except (ValueError, SyntaxError, KeyError):
                errors.append(f"{file}: analysis source could not be validated")
    for error in errors:
        print(error)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
