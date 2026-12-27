"""Runs without Linux runtime extras on each native supported controller."""

from __future__ import annotations

import importlib.metadata
import json
import os
import platform
from datetime import date

import pytest
from typer.testing import CliRunner

from ctl.commands import run
from ctl.commands._util import private_environment_file
from ctl.host_platform import container_path, container_user, local_runtime
from ctl.main import app
from ctl.research.scaffold import initialize
from jobs.common.research.api import prepare, preview
from jobs.common.research.fixture import seed


def test_installed_controller_and_cli_help():
    if os.environ.get("JARVIS_HOST_ONLY") == "1":
        for package in ("apache-airflow", "marimo", "jupyterlab"):
            with pytest.raises(importlib.metadata.PackageNotFoundError):
                importlib.metadata.version(package)
    for command in ([], ["research", "--help"], ["config", "--help"], ["run", "--help"]):
        result = CliRunner().invoke(app, command or ["--help"])
        assert result.exit_code == 0, result.exception
    assert container_user() == (
        "50000:50000" if platform.system() == "Windows" else f"{os.getuid()}:{os.getgid()}"
    )


def test_explicit_windows_translation_and_rejected_mount_syntax():
    assert container_path(r"C:\Research files\étude.sqlite", system="Windows") == (
        "/jarvis/host/c/Research files/étude.sqlite"
    )
    for invalid in (
        r"C:relative",
        r"\\server\share\database",
        r"\\?\C:\database",
        "relative",
        "C:\\a,b",
    ):
        with pytest.raises(ValueError):
            container_path(invalid, system="Windows")


def test_native_research_preview_and_linux_mount_plan(tmp_path, monkeypatch):
    project = tmp_path / "Research files étude"
    initialize(project, "alpha", "alice")
    values = seed(tmp_path / "Synthetic data étude", "alpha", "alice")
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    assert preview(project, date(2026, 12, 20), seed=17)["mean_close"] == 11.5
    request = prepare(project, date(2026, 12, 20), image_digest="sha256:" + "a" * 64, seed=17)
    with local_runtime(values) as (runtime, mounts):
        payload = dict(line.split("=", 1) for line in runtime.read_text().splitlines())
        policy = json.loads(payload["RP_ANALYSIS_CONFIG"])
        reader = next(iter(policy["data"]["sources"].values()))["path"]
        assert (
            reader.startswith("/jarvis/host/")
            if platform.system() == "Windows"
            else reader.startswith("/")
        )
        assert any(reader in argument and argument.endswith(",readonly") for argument in mounts)
        assert request.inputs  # Snapshot/publication identities are unchanged by mount planning.
        assert (
            json.loads(values["RP_ANALYSIS_CONFIG"])["data"]["datasets"]
            == policy["data"]["datasets"]
        )
    assert not runtime.exists()


def test_runtime_file_is_private_and_never_accepts_multiline_values():
    with private_environment_file({"RP_ENV": "dev"}) as runtime:
        assert runtime.read_text() == "RP_ENV=dev\n"
        if platform.system() == "Windows":
            import subprocess

            result = subprocess.run(
                ["icacls.exe", str(runtime), "/verify"], capture_output=True, check=True
            )
            assert result.returncode == 0
            listing = subprocess.run(
                ["icacls.exe", str(runtime)], capture_output=True, text=True, check=True
            )
            assert "(I)" not in listing.stdout  # No inherited grants.
        else:
            assert runtime.stat().st_mode & 0o777 == 0o600
    assert not runtime.exists()
    with (
        pytest.raises(ValueError, match="single-line"),
        private_environment_file({"RP_ENV": "dev\nOTHER=value"}),
    ):
        pytest.fail("multiline payload accepted")


def test_foreground_interrupt_stops_only_owned_container(tmp_path, monkeypatch):
    values = seed(tmp_path / "fixture", "alpha", "alice") | {"IMAGE": "fixture/image"}
    monkeypatch.setattr(run, "load_env", lambda: values)
    started = []
    stopped = []

    def interrupt(command):
        started.append(command)
        raise KeyboardInterrupt

    monkeypatch.setattr(run, "sh", interrupt)
    actual_run = run.subprocess.run

    def stop(args, **kwargs):
        if args[:2] == ["docker", "stop"]:
            stopped.append(args)
            return None
        return actual_run(args, **kwargs)

    monkeypatch.setattr(run.subprocess, "run", stop)
    result = CliRunner().invoke(
        app, ["run", "pull_ohlcv", "--date", "2026-12-20", "--tag", "local"]
    )
    assert result.exit_code == 130, result.exception
    identifier = started[0][started[0].index("--name") + 1]
    assert identifier.startswith("jarvis-local-")
    assert stopped == [["docker", "stop", "--time", "30", identifier]]
