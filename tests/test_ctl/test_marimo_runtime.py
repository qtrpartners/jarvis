"""Authentication, process ownership and deterministic shared-runtime checks."""

from __future__ import annotations

import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx
import nbformat
import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from ctl.marimo_runtime import editor_command, private_token, readiness
from jobs.common.research.fixture import seed

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/notebook-runtime"
EXPECTED = {"mean_close": 11.5, "instrument_count": 2.0}


@pytest.fixture
def secret(tmp_path):
    path = tmp_path / "token"
    path.write_text(secrets.token_urlsafe(32))
    path.chmod(0o600)
    return path


def test_token_is_private_bounded_and_outside_persisted_source(secret, tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    assert private_token(secret, workspace) == secret.read_bytes()
    for mode in (0o644, 0o660):
        secret.chmod(mode)
        with pytest.raises(ValueError, match="owner-only"):
            private_token(secret, workspace)
    secret.chmod(0o600)
    secret.write_text("short")
    with pytest.raises(ValueError, match="32–256"):
        private_token(secret, workspace)
    with pytest.raises(ValueError, match="outside"):
        private_token(secret, tmp_path)
    with pytest.raises(ValueError, match="absolute"):
        private_token(Path("relative"), workspace)
    link = tmp_path / "link"
    link.symlink_to(secret)
    with pytest.raises(ValueError, match="missing or unreadable"):
        private_token(link, workspace)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo, 0o600)
    with pytest.raises(ValueError, match="regular"):
        private_token(fifo, workspace)


def test_fixed_launch_policy_has_no_inline_secret_or_auth_bypass(tmp_path):
    command = editor_command(tmp_path)
    assert command[command.index("--token-password-file") + 1] == "-"
    assert command[command.index("--port") + 1] == "2718"
    assert "--quiet" in command and "--token" in command
    assert "--no-token" not in command and "--token-password" not in command
    assert "--no-sandbox" in command and "runtime.dotenv=[]" in command
    assert "runtime.auto_instantiate=false" in command


def test_role_rejects_argument_overrides():
    result = subprocess.run(
        ["bash", str(ROOT / "docker/entrypoint.sh"), "marimo", "--no-token"],
        env={"PATH": str(Path(sys.executable).parent) + os.pathsep + os.defpath},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "does not accept launch overrides" in result.stderr


def test_native_notebook_and_jupyter_execute_the_same_approved_fixture(tmp_path, monkeypatch):
    values = seed(tmp_path / "fixture", "alpha", "alice")
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    env = os.environ | values | {"HOME": str(tmp_path), "PYTHONPATH": str(ROOT)}
    checked = subprocess.run(
        [sys.executable, "-m", "marimo", "check", "--strict", str(EXAMPLE / "study.py")],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    executed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json,runpy; app=runpy.run_path('study.py')['app']; "
            "print(json.dumps(dict(app.run()[1])['metrics'],sort_keys=True))",
        ],
        cwd=EXAMPLE,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert executed.returncode == 0, executed.stdout + executed.stderr
    import json

    assert json.loads(executed.stdout.strip().splitlines()[-1]) == EXPECTED
    kernel = tmp_path / "kernels" / "jarvis-example"
    kernel.mkdir(parents=True)
    (kernel / "kernel.json").write_text(
        json.dumps(
            {
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "Jarvis example",
                "language": "python",
            }
        )
    )
    manager = KernelManager(
        kernel_name="jarvis-example",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel.parent)]),
    )
    try:
        notebook = NotebookClient(
            nbformat.read(EXAMPLE / "study.ipynb", as_version=4),
            km=manager,
            timeout=60,
        ).execute(cwd=str(EXAMPLE), env=env)
        assert "11.5" in str(notebook.cells[-1].outputs)
    finally:
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)


def test_editor_requires_authentication_hides_token_and_stops_on_sigterm(tmp_path, secret):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    shutil.copyfile(EXAMPLE / "study.py", workspace / "study.py")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    program = (
        "from pathlib import Path; from ctl.marimo_runtime import serve; "
        "import sys; serve(Path(sys.argv[1]),Path(sys.argv[2]),"
        "host='127.0.0.1',port=int(sys.argv[3]))"
    )
    with (tmp_path / "editor.log").open("w+") as log:
        process = subprocess.Popen(
            [sys.executable, "-c", program, str(workspace), str(secret), str(port)],
            env=os.environ | {"HOME": str(tmp_path)},
            stdout=log,
            stderr=log,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=2) as client:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        pytest.fail("editor exited before readiness")
                    try:
                        response = client.get("/")
                        break
                    except httpx.TransportError:
                        time.sleep(0.1)
                else:
                    pytest.fail("editor did not become ready within 30 seconds")
                assert response.status_code == 303
                assert "/auth/login" in response.headers["location"]
                websocket_url = f"ws://127.0.0.1:{port}/ws?" + urlencode(
                    {"session_id": "qualification", "file": str(workspace / "study.py")}
                )
                with (
                    pytest.raises(InvalidStatus) as denied,
                    connect(websocket_url, open_timeout=5),
                ):
                    pytest.fail("unauthenticated WebSocket was accepted")
                assert denied.value.response.status_code == 403
                logged_in = client.post("/auth/login", data={"password": secret.read_text()})
                assert logged_in.status_code == 302
                assert client.get("/").status_code == 200
                assert readiness(secret, port=port)["ready"]
                cookie = "; ".join(f"{key}={value}" for key, value in client.cookies.items())
                with connect(
                    websocket_url,
                    additional_headers={"Cookie": cookie},
                    origin=f"http://127.0.0.1:{port}",
                    open_timeout=5,
                ) as connected:
                    assert connected.recv(timeout=10)
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=10) in (0, -signal.SIGTERM, 128 + signal.SIGTERM)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            log.seek(0)
            assert secret.read_text() not in log.read()
