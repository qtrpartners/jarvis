"""Actual designated unprivileged Jupyter kernel in the bounded Linux fixture."""

import hashlib
import json
import os
import select
import signal
import subprocess
import sys
import uuid
from contextlib import suppress
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("JARVIS_TEST_AGENT_LINUX") != "1",
    reason="owned root Linux kernel fixture required",
)


@pytest.fixture
def designated_kernel():
    assert os.geteuid() == 0
    uid = 100101
    home, runtime = Path("/home/workspace"), Path("/tmp/jupyter-runtime")
    assert not home.exists() and not runtime.exists()
    for path in (home, runtime):
        path.mkdir(mode=0o700)
        os.chown(path, uid, uid)
    identifier = str(uuid.uuid4())
    connection = runtime / ("kernel-" + identifier + ".json")
    env = {
        "PATH": os.environ["PATH"],
        "LANG": "C.UTF-8",
        "HOME": str(home),
        "JUPYTER_RUNTIME_DIR": str(runtime),
        "IPYTHONDIR": "/tmp/agent-kernel-ipython",
    }
    script = """
import json,os,sys
from jupyter_client import KernelManager
manager=KernelManager(connection_file=sys.argv[1])
manager.start_kernel(cwd="/home/workspace",stdout=open(os.devnull,"w"),stderr=open(os.devnull,"w"))
client=manager.blocking_client()
client.start_channels()
try:
 client.wait_for_ready(timeout=5)
 print(json.dumps({"pid":manager.provisioner.pid}),flush=True)
 sys.stdin.buffer.read(1)
finally:
 client.stop_channels()
 manager.shutdown_kernel(now=True)
"""
    manager = subprocess.Popen(
        [sys.executable, "-I", "-c", script, str(connection)],
        user=uid,
        group=uid,
        extra_groups=[],
        env=env,
        cwd="/tmp",
        start_new_session=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pid = None
    try:
        assert select.select([manager.stdout], [], [], 10)[0], "owned kernel startup deadline"
        line = manager.stdout.readline(4096)
        assert line, manager.stderr.read(4096).decode()
        pid = json.loads(line)["pid"]
        assert connection.stat().st_uid == uid
        yield home, identifier, uid, env
    finally:
        manager.stdin.close()
        try:
            manager.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(manager.pid, signal.SIGKILL)
            manager.wait(timeout=2)
        finally:
            if pid:
                with suppress(ProcessLookupError):
                    os.killpg(pid, signal.SIGKILL)
            for path in (home, runtime):
                import shutil

                shutil.rmtree(path)


@pytest.mark.parametrize("case", ["success", "timeout", "output_bound", "changed_source"])
def test_actual_kernel_exec_is_bounded_and_returns_no_output_data(designated_kernel, case):
    home, identifier, uid, env = designated_kernel
    code = "print('PRIVATE_KERNEL_OUTPUT_CANARY')\n"
    seconds = 2
    if case == "timeout":
        code = "while True:\n    pass\n"
        seconds = 1
    elif case == "output_bound":
        code = "print('PRIVATE_KERNEL_OUTPUT_CANARY' * 10000)\n"
    path = home / "study.py"
    path.write_text(code)
    path.chmod(0o600)
    os.chown(path, uid, uid)
    digest = hashlib.sha256(code.encode()).hexdigest()
    if case == "changed_source":
        path.write_text("# Synthetic independent change\nanswer = 99\n")
    request = {
        "kernel": identifier,
        "code": code,
        "seconds": seconds,
        "path": "study.py",
        "source_sha256": digest,
        "cell": None,
    }
    worker = Path(__file__).resolve().parents[2] / "jobs/common/agents/kernel_worker.py"
    result = subprocess.run(
        [sys.executable, "-I", str(worker)],
        input=json.dumps(request),
        user=uid,
        group=uid,
        extra_groups=[],
        env=env,
        cwd="/tmp",
        capture_output=True,
        text=True,
        timeout=seconds + 8,
    )
    assert result.returncode == 0
    assert "PRIVATE_KERNEL_OUTPUT_CANARY" not in result.stdout + result.stderr
    receipt = json.loads(result.stdout)
    assert set(receipt) == {"state", "execution_id", "output_sha256"}
    if case == "success":
        assert receipt["state"] == "complete" and len(receipt["output_sha256"]) == 64
    elif case == "changed_source":
        assert receipt["state"] == "unavailable" and receipt["execution_id"] is None
    else:
        assert receipt["state"] in {"cancelled", "interruption_unconfirmed"}
