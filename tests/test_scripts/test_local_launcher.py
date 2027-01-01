"""Exercise launcher lifecycle and argument boundaries without a Docker daemon."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "jarvis"


@pytest.fixture
def launcher(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    state = tmp_path / "image"
    log = tmp_path / "docker.jsonl"
    docker = fake_bin / "docker"
    docker.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "with open(os.environ['LAUNCHER_LOG'], 'a') as stream:\n"
        "    stream.write(json.dumps(args) + '\\n')\n"
        "state = Path(os.environ['LAUNCHER_STATE'])\n"
        "if args[0] == 'info':\n"
        "    print(os.environ.get('LAUNCHER_OS', 'linux'))\n"
        "    sys.exit(int(os.environ.get('LAUNCHER_INFO_EXIT', '0')))\n"
        "if args[:2] == ['image', 'inspect']:\n"
        "    if not state.exists(): sys.exit(1)\n"
        "    print('sha256:local-fixture')\n"
        "elif args[0] == 'build':\n"
        "    code = int(os.environ.get('LAUNCHER_BUILD_EXIT', '0'))\n"
        "    if not code: state.touch()\n"
        "    sys.exit(code)\n"
        "elif args[0] == 'run':\n"
        "    sys.exit(int(os.environ.get('LAUNCHER_RUN_EXIT', '0')))\n"
        "else: sys.exit(99)\n"
    )
    docker.chmod(0o755)
    env = {
        **os.environ,
        "PATH": str(fake_bin) + os.pathsep + os.environ["PATH"],
        "LAUNCHER_LOG": str(log),
        "LAUNCHER_STATE": str(state),
    }

    def invoke(*args, executable=LAUNCHER, terminal=None, **overrides):
        streams = (
            {"capture_output": True}
            if terminal is None
            else {"stdin": terminal, "stdout": terminal, "stderr": subprocess.PIPE}
        )
        return subprocess.run(
            ["bash", str(executable), *args],
            cwd=tmp_path,
            env={**env, **overrides},
            **streams,
            text=True,
            timeout=10,
        )

    def calls():
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    return invoke, calls, state, tmp_path


def test_first_start_builds_and_preserves_command_arguments(launcher):
    invoke, calls, _, _ = launcher
    result = invoke("--", "python", "-c", "print('a b; $HOME')", RP_ENV="prod")
    assert result.returncode == 0, result.stderr
    build = next(call for call in calls() if call[0] == "build")
    assert build[-1] == str(ROOT)
    run = calls()[-1]
    assert run[-4:] == ["sha256:local-fixture", "python", "-c", "print('a b; $HOME')"]
    assert "RP_ENV=dev" in run
    assert "RP_LOCAL_ROOT=/data/notebooks/.artifacts" in run
    assert "type=volume,source=jarvis-work,target=/data/notebooks" in run
    assert "--env-file" not in run
    assert "--rm" in run and "-it" not in run


def test_cached_start_does_not_build_and_rebuild_is_explicit(launcher):
    invoke, calls, state, _ = launcher
    state.touch()
    assert invoke("--", "true").returncode == 0
    assert not any(call[0] == "build" for call in calls())
    assert invoke("--rebuild", "--", "true").returncode == 0
    assert sum(call[0] == "build" for call in calls()) == 1


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"LAUNCHER_INFO_EXIT": "1"}, "Cannot connect to Docker"),
        ({"LAUNCHER_OS": "windows"}, "requires Linux containers"),
        ({"LAUNCHER_BUILD_EXIT": "7"}, "Build failed"),
    ],
)
def test_preflight_and_build_failures_never_start_a_container(launcher, overrides, message):
    invoke, calls, _, _ = launcher
    result = invoke("--", "true", **overrides)
    assert result.returncode != 0
    assert message in result.stderr
    assert not any(call[0] == "run" for call in calls())


def test_child_exit_status_is_preserved(launcher):
    invoke, _, state, _ = launcher
    state.touch()
    assert invoke("--", "false", LAUNCHER_RUN_EXIT="42").returncode == 42


@pytest.mark.parametrize("args", [("--help",), (), ("--unknown",)])
def test_help_and_invalid_noninteractive_invocations_do_not_touch_docker(launcher, args):
    invoke, calls, _, _ = launcher
    result = invoke(*args)
    assert result.returncode == (0 if args == ("--help",) else 2)
    assert calls() == []


def test_installed_relative_symlink_resolves_checkout_with_spaces(launcher):
    invoke, calls, _, tmp_path = launcher
    checkout = tmp_path / "checkout with spaces"
    checkout.mkdir()
    shutil.copyfile(LAUNCHER, checkout / "jarvis")
    installed = tmp_path / "installed"
    installed.symlink_to(Path("checkout with spaces") / "jarvis")
    result = invoke("--", "true", executable=installed)
    assert result.returncode == 0, result.stderr
    build = next(call for call in calls() if call[0] == "build")
    assert build[-1] == str(checkout)


def test_missing_docker_has_actionable_error(tmp_path):
    result = subprocess.run(
        [shutil.which("bash"), str(LAUNCHER), "--", "true"],
        env={**os.environ, "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 1
    assert "Docker is missing" in result.stderr


def test_interactive_default_opens_bash_with_a_tty(launcher):
    import pty

    invoke, calls, state, _ = launcher
    state.touch()
    master, slave = pty.openpty()
    try:
        result = invoke(terminal=slave)
        assert result.returncode == 0, result.stderr
        run = calls()[-1]
        assert "-it" in run
        assert run[-2:] == ["sha256:local-fixture", "bash"]
    finally:
        os.close(master)
        os.close(slave)
