"""Exercise copied onboarding source and generated version references."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.toolchain import references

ROOT = Path(__file__).resolve().parents[2]


def test_toolchain_references_are_current():
    for path, expected in references(ROOT).items():
        assert path.read_text() == expected, f"run python scripts/toolchain.py: {path.name}"


def test_toolchain_regenerates_drifted_docs_images_and_workflow_styles(tmp_path):
    files = [
        "config/toolchain.toml",
        "docs/build-environment.md",
        "docker/Dockerfile",
        "scripts/exercise_failure_drills.py",
        ".github/workflows/ci.yml",
        ".github/workflows/research-integration.yml",
    ]
    for relative in files:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, path)
        if relative != "config/toolchain.toml":
            path.write_text(path.read_text().replace("0.13.4", "0.12.5"))
    rendered = references(tmp_path)
    for relative in files[1:]:
        assert rendered[tmp_path / relative] == (ROOT / relative).read_text()

    workflow = tmp_path / ".github/workflows/ci.yml"
    workflow.write_text(workflow.read_text().replace("version: 0.12.5", "enable-cache: true"))
    with pytest.raises(ValueError, match="one explicit setup-uv version"):
        references(tmp_path)


def test_documented_first_result(tmp_path):
    guide = (ROOT / "docs/getting-started.md").read_text()
    line = next(line for line in guide.splitlines() if line.startswith("./jarvis -- python "))
    arguments = shlex.split(line)[3:]
    arguments[0] = str(ROOT / arguments[0].removeprefix("/app/"))
    destination = tmp_path / "First result étude"
    arguments[-1] = str(destination)
    environment = {**os.environ, "PYTHONPATH": str(ROOT), "RP_ENV": "dev"}
    command = [sys.executable, *arguments]
    result = subprocess.run(
        command,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    saved = destination / "result.json"
    payload = json.loads(result.stdout)
    assert json.loads(saved.read_text()) == payload
    expected = json.loads(guide.split("```json\n")[1].split("\n```")[0])
    assert payload == expected
    before = saved.read_bytes()
    repeated = subprocess.run(
        command,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert repeated.returncode == 2
    assert "choose a new directory" in repeated.stderr
    assert saved.read_bytes() == before


def test_first_result_rejects_production(tmp_path):
    destination = tmp_path / "must-not-exist"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "examples/notebook-runtime/first_result.py"),
            "--output",
            str(destination),
        ],
        env={**os.environ, "PYTHONPATH": str(ROOT), "RP_ENV": "prod"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 2
    assert "development-only" in result.stderr
    assert not destination.exists()
