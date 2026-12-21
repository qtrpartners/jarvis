from __future__ import annotations

import os
from pathlib import Path

import nbformat
import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient

from examples.analysis.access import summarize
from scripts.check_analysis_access import check, violations
from scripts.seed_analysis_fixture import seed


def test_clean_kernel_and_research_script_use_same_database_inputs(tmp_path, monkeypatch):
    import json
    import sys

    policy = seed(tmp_path / "fixture")
    monkeypatch.setenv("RP_ENV", "dev")
    monkeypatch.setenv("RP_ANALYSIS_CONFIG", policy.read_text())
    from datetime import date

    result = summarize(date(2026, 12, 20))
    assert result["raw_rows"] == 2 and result["derived_rows"] == 2
    assert result["total_pnl"] == 4.0 and result["close_mean"] == 11.5
    kernel = tmp_path / "kernels" / "jarvis-test"
    kernel.mkdir(parents=True)
    (kernel / "kernel.json").write_text(
        json.dumps(
            {
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "Jarvis isolated fixture",
                "language": "python",
            }
        )
    )
    manager = KernelManager(
        kernel_name="jarvis-test",
        kernel_spec_manager=KernelSpecManager(
            kernel_dirs=[str(kernel.parent)],
        ),
    )
    notebook = nbformat.read("examples/analysis/governed.ipynb", as_version=4)
    executed = NotebookClient(notebook, km=manager, timeout=60).execute(
        cwd=str(Path.cwd()),
        env=dict(os.environ) | {"RP_ANALYSIS_MODE": "governed"},
    )
    assert not any(
        output["output_type"] == "error"
        for cell in executed.cells
        for output in cell.get("outputs", [])
    )
    assert "4.0" in str(executed.cells[-1].outputs)
    assert check(Path("examples/analysis/access.py")) == []
    assert check(Path("examples/analysis/governed.ipynb")) == []


@pytest.mark.parametrize(
    "source",
    [
        'import httpx as acquire; acquire.get("https://vendor.invalid")',
        'from pandas import read_parquet as rows; rows("market.parquet")',
        'import psycopg; psycopg.connect("source")',
        'from jobs.common import storage as rows; rows.read_parquet("market.parquet")',
        'open("market.csv")',
    ],
)
def test_review_guard_rejects_direct_input_routes(source):
    assert violations(source)
