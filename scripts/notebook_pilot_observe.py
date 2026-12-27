"""Collect one real, unreviewed JPR-030 day from the approved operator Mac.

The private plan pins the release, host, source, calendar and benchmark. This
observer never supplies human review or backfills an observation for another day.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shlex
import socket
import statistics
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

CHECK = r"""
from pathlib import Path
import sys, json, subprocess, hashlib

p = json.loads(sys.argv[1])
owned = Path(p["owned_directory"])
assert owned.is_dir() and not owned.is_symlink()
services = []
loopback = True
references = set()
for name in ["jupyter", "marimo"]:
    d = json.loads(
        subprocess.check_output(
            ["docker", "inspect", "jarvis-notebook-" + name + "-1"], text=True, timeout=15
        )
    )[0]
    assert d["State"]["Running"] and d["Config"]["Image"].endswith(
        "@" + p["subject"]["image_digest"]
    )
    env = dict(v.split("=", 1) for v in d["Config"]["Env"])
    assert env["RP_CONFIG_FINGERPRINT"] == "sha256:" + p["subject"]["configuration_sha256"]
    for binds in d["NetworkSettings"]["Ports"].values():
        for b in binds or []:
            loopback = loopback and b["HostIp"] == "127.0.0.1"
    if name == "marimo":
        h = d["HostConfig"]
        assert h["NanoCpus"] == 2000000000 and h["Memory"] == 4294967296
        assert h["PidsLimit"] == 256 and h["ReadonlyRootfs"] and h["CapDrop"] == ["ALL"]
    services.append(name)
raw = subprocess.check_output(
    ["/usr/local/sbin/jarvis-compose", "health", "notebook"], text=True, timeout=45
)
lines = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
assert lines[-1]["healthy"] and any(line.get("verified") for line in lines)
files = {n: hashlib.sha256((owned / n).read_bytes()).hexdigest() for n in p["saved_files_sha256"]}
assert files == p["saved_files_sha256"]
sources = {
    n: hashlib.sha256((owned / "benchmark" / n).read_bytes()).hexdigest()
    for n in p["benchmark_sha256"]
}
assert sources == p["benchmark_sha256"]
lock = subprocess.check_output(
    ["docker", "exec", "jarvis-notebook-jupyter-1", "sha256sum", "/app/uv.lock"],
    text=True,
    timeout=15,
).split()[0]
assert lock == p["subject"]["lock_sha256"]
token = subprocess.check_output(
    ["docker", "exec", "jarvis-notebook-marimo-1", "cat", "/run/marimo/token"], timeout=15
).strip()
assert token and all(token not in (owned / n).read_bytes() for n in p["saved_files_sha256"])
for name in services:
    logs = subprocess.run(
        ["docker", "logs", "--tail", "200", "jarvis-notebook-" + name + "-1"],
        capture_output=True,
        timeout=15,
    )
    assert token not in logs.stdout + logs.stderr
print(
    json.dumps(
        {
            "both_editors_ready": True,
            "loopback_only": loopback,
            "verified_durable_mount": True,
            "identical_release_identity": True,
            "no_secret_leak": True,
        }
    )
)
"""

FIXTURE = r"""
from pathlib import Path
import json, sys, tempfile, shutil, subprocess, os, time, ast, hashlib
from jobs.common.research.fixture import seed
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient
import nbformat

owned = Path(sys.argv[1])
expected = sys.argv[2]
times = []
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    example = root / "example"
    shutil.copytree(owned / "benchmark", example)
    kernel = root / "kernels" / "qualification"
    kernel.mkdir(parents=True)
    (kernel / "kernel.json").write_text(
        json.dumps(
            {
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "Owned pilot",
                "language": "python",
            }
        )
    )
    for i in range(5):
        values = seed(root / str(i), "alpha", "alice")
        env = os.environ | values
        manager = KernelManager(
            kernel_name="qualification",
            kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel.parent)]),
        )
        try:
            start = time.monotonic()
            notebook = NotebookClient(
                nbformat.read(example / "study.ipynb", as_version=4), km=manager, timeout=60
            ).execute(cwd=str(example), env=env)
            times.append(time.monotonic() - start)
            results = [
                ast.literal_eval(o["data"]["text/plain"])
                for o in notebook.cells[-1].outputs
                if "data" in o and "text/plain" in o["data"]
            ]
            assert len(results) == 1
            jupyter = hashlib.sha256(
                json.dumps(results[0], sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            assert jupyter == expected
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    result = subprocess.run(
        [sys.executable, "-m", "marimo", "check", "--strict", str(example / "study.py")],
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import runpy,json;"
            "values=dict(runpy.run_path('study.py')['app'].run()[1]);"
            "print(json.dumps(values['metrics'],sort_keys=True))",
        ],
        cwd=example,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0
    native = hashlib.sha256(
        json.dumps(
            json.loads(result.stdout.strip().splitlines()[-1]),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    assert native == expected
print(
    json.dumps(
        {"jupyter_seconds": times, "jupyter_result_sha256": jupyter, "marimo_result_sha256": native}
    )
)
"""

PROBE = r"""
from pathlib import Path
import sys, nbformat, json

owned = Path(sys.argv[1])
folder = owned / sys.argv[2]
folder.mkdir(mode=0o700)
(folder / "browser.py").write_text(
    'import marimo\n__generated_with = "0.26.1"\n'
    'app = marimo.App()\n@app.cell\ndef _():\n'
    '    value = "original"\n    return (value,)\n'
    'if __name__ == "__main__":\n    app.run()\n'
)
nbformat.write(
    nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell("value = 1")],
        metadata={
            "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}
        },
    ),
    folder / "browser.ipynb",
)
print(json.dumps({"created": True}))
"""


def read_plan(path: Path) -> dict:
    plan = json.loads(path.read_text())
    if plan["project"] != "qtr-jarvis-stage" or plan["host"] != "research-stage-notebook":
        raise ValueError("only the approved notebook staging host is eligible")
    if not re.fullmatch(
        r"/mnt/jarvis-notebooks/jarvis-qualification-[a-z0-9-]+", plan["owned_directory"]
    ):
        raise ValueError("an owned synthetic workspace is required")
    if set(plan["runner_sha256"]) != {
        "notebook_pilot_observe.py",
        "notebook_pilot_collect.py",
        "notebook_browser.py",
    }:
        raise ValueError("all observer source identities are required")
    for name, expected in plan["runner_sha256"].items():
        if hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError("observer implementation changed; review before collecting")
    if "ssh_config" in plan and (
        hashlib.sha256(Path(plan["ssh_config"]).read_bytes()).hexdigest()
        != plan["ssh_config_sha256"]
    ):
        raise ValueError("SSH routing configuration changed; review before collecting")
    return plan


def budget_failures(measurement: dict) -> list[str]:
    failures = []
    if measurement["readiness_seconds"] > 120:
        failures.append("readiness_budget_exceeded")
    if max(item["rss_mib"] for item in measurement["idle_samples"]) >= 1024:
        failures.append("idle_memory_budget_exceeded")
    if statistics.median(measurement["candidate_jupyter_seconds"]) > (
        statistics.median(measurement["baseline_jupyter_seconds"]) * 1.10
    ):
        failures.append("jupyter_regression_budget_exceeded")
    if measurement["candidate_image_bytes"] > measurement["baseline_image_bytes"] * 1.15:
        failures.append("image_growth_budget_exceeded")
    if not all(measurement["checks"].values()):
        failures.append("daily_safety_check_failed")
    return failures


def ssh(plan: dict, args: list[str], timeout: int = 60) -> str:
    result = subprocess.run(
        [
            "/usr/bin/ssh",
            "-F",
            plan["ssh_config"],
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=15",
            "-o",
            "ServerAliveInterval=10",
            "-o",
            "ServerAliveCountMax=2",
            plan["host"],
            shlex.join(args),
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    return result.stdout.strip()


def rpc(
    plan: dict, program: str, arguments: list[str], *, container: bool = False, timeout: int = 90
) -> dict:
    prefix = (
        ["sudo", "docker", "exec", "jarvis-notebook-jupyter-1", "python"]
        if container
        else ["sudo", "python3"]
    )
    return json.loads(ssh(plan, [*prefix, "-c", program, *arguments], timeout))


@contextlib.contextmanager
def tunnels(plan: dict, directory: Path):
    ports = []
    for _ in range(2):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            ports.append(sock.getsockname()[1])
    with (directory / "tunnel.log").open("x") as log:
        process = subprocess.Popen(
            [
                "/usr/bin/ssh",
                "-F",
                plan["ssh_config"],
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=15",
                "-o",
                "ServerAliveInterval=10",
                "-o",
                "ServerAliveCountMax=2",
                "-o",
                "ExitOnForwardFailure=yes",
                "-N",
                "-L",
                f"127.0.0.1:{ports[0]}:127.0.0.1:2718",
                "-L",
                f"127.0.0.1:{ports[1]}:127.0.0.1:8888",
                plan["host"],
            ],
            stdout=log,
            stderr=log,
        )
        try:
            time.sleep(3)
            if process.poll() is not None:
                raise RuntimeError("loopback tunnel failed")
            yield ports
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def idle_window(plan: dict, label: str, directory: Path) -> list[dict]:
    remote_root = f"/opt/research/notebook/.pilot/{label}"
    ssh(plan, ["mkdir", "-p", "-m", "700", remote_root])
    collector = Path(__file__).with_name("notebook_pilot_collect.py").read_text()
    # Only versioned non-secret code is sent; runtime secrets stay with the role.
    ssh(
        plan,
        [
            "python3",
            "-c",
            "from pathlib import Path;import sys;"
            "p=Path(sys.argv[1]);p.write_text(sys.argv[2]);p.chmod(0o600)",
            remote_root + "/collector.py",
            collector,
        ],
    )
    ssh(
        plan,
        [
            "sudo",
            "systemd-run",
            "--quiet",
            "--no-block",
            "--unit=jarvis-pilot-" + label,
            "--property=RuntimeMaxSec=1950",
            "--property=UMask=0077",
            "python3",
            remote_root + "/collector.py",
            remote_root + "/memory",
            plan["subject"]["image_digest"],
            "sha256:" + plan["subject"]["configuration_sha256"],
        ],
    )
    deadline = time.monotonic() + 1980
    while time.monotonic() < deadline:
        time.sleep(30)
        result = rpc(
            plan,
            "from pathlib import Path;import json,sys;"
            "p=Path(sys.argv[1]);print(p.read_text() if p.exists() else '{}')",
            [remote_root + "/memory/status.json"],
        )
        if result.get("complete"):
            raw = ssh(plan, ["sudo", "cat", remote_root + "/memory/samples.jsonl"])
            (directory / "idle-samples.jsonl").write_text(raw + "\n")
            samples = [json.loads(line) for line in raw.splitlines()]
            elapsed = [x["elapsed_seconds"] for x in samples]
            if (
                len(samples) != 31
                or elapsed[0] != 0
                or elapsed[-1] < 1800
                or any(b - a > 61 for a, b in zip(elapsed, elapsed[1:], strict=False))
            ):
                raise ValueError("incomplete real idle measurement window")
            return [{k: x[k] for k in ("elapsed_seconds", "rss_mib")} for x in samples]
    raise TimeoutError("idle collector did not complete; retain its partial window")


def observe(plan: dict, output: Path, *, preparation: bool = False) -> dict:
    import fcntl

    os.umask(0o077)
    today = datetime.now(UTC).date().isoformat()
    if not preparation and today not in plan["working_dates"]:
        return {"collected": False, "reason": "outside_approved_working_dates", "date": today}
    label = ("preparation-" + uuid.uuid4().hex[:10]) if preparation else today.replace("-", "")
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (output / ".observer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        directory = output / label
        directory.mkdir(mode=0o700)  # Existing attempts require explicit reconciliation.
        try:
            instance = json.loads(
                subprocess.check_output(
                    [
                        plan["gcloud"],
                        "compute",
                        "instances",
                        "describe",
                        plan["host"],
                        "--project=" + plan["project"],
                        "--zone=" + plan["zone"],
                        "--format=json(id,status)",
                    ],
                    text=True,
                    timeout=60,
                )
            )
            if instance != {"id": plan["host_id"], "status": "RUNNING"}:
                raise ValueError("pilot host changed or is unavailable")
            readiness = time.monotonic()
            checks = rpc(plan, CHECK, [json.dumps(plan)])
            child_name = "pilot-browser-" + label
            inside = "/data/notebooks/" + Path(plan["owned_directory"]).name
            rpc(plan, PROBE, [inside, child_name], container=True)
            token = ssh(
                plan,
                ["sudo", "docker", "exec", "jarvis-notebook-marimo-1", "cat", "/run/marimo/token"],
            )
            if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
                raise ValueError("invalid editor token")
            try:
                if __package__:
                    from scripts.notebook_browser import qualify
                else:
                    from notebook_browser import qualify
                with tunnels(plan, directory) as (marimo, jupyter):
                    browser = qualify(
                        f"http://127.0.0.1:{marimo}",
                        f"http://127.0.0.1:{jupyter}",
                        token,
                        native_path=inside + "/" + child_name + "/browser.py",
                        jupyter_path=Path(plan["owned_directory"]).name
                        + "/"
                        + child_name
                        + "/browser.ipynb",
                    )
            except Exception:
                raise RuntimeError(
                    "owned browser qualification failed; credentials redacted"
                ) from None
            finally:
                del token
            readiness = time.monotonic() - readiness
            fixture = rpc(
                plan, FIXTURE, [inside, plan["expected_result_sha256"]], container=True, timeout=540
            )
            samples = idle_window(plan, label, directory)
            checks.update(
                {
                    "anonymous_denied": browser["anonymous_denied"]
                    and browser["anonymous_websocket_denied"],
                    "authenticated_websocket": browser["authenticated_websocket"],
                    "save_reopen": browser["jupyter_save_reopen"] and browser["marimo_save_reopen"],
                }
            )
            rpc(plan, CHECK, [json.dumps(plan)])
            completed = datetime.now(UTC)
            if not preparation and completed.date().isoformat() != today:
                raise ValueError("observation crossed its approved UTC date")
            measurement = {
                "subject": plan["subject"],
                "observed_at": completed.isoformat(),
                "host_id": plan["host_id"],
                "baseline_host_id": plan["host_id"],
                "baseline_image_digest": plan["baseline_image_digest"],
                "readiness_seconds": readiness,
                "idle_samples": samples,
                "cpu_limit": 2,
                "memory_limit_mib": 4096,
                "baseline_jupyter_seconds": plan["baseline_jupyter_seconds"],
                "candidate_jupyter_seconds": fixture["jupyter_seconds"],
                "baseline_image_bytes": plan["baseline_image_bytes"],
                "candidate_image_bytes": plan["candidate_image_bytes"],
                "jupyter_result_sha256": fixture["jupyter_result_sha256"],
                "marimo_result_sha256": fixture["marimo_result_sha256"],
                "expected_result_sha256": plan["expected_result_sha256"],
                "checks": checks,
            }
            report = {
                "collected": True,
                "kind": "preparation" if preparation else "pilot_day",
                "review_status": "pending",
                "measurement": measurement,
                "budget_failures": budget_failures(measurement),
            }
            (directory / "measurement.json").write_text(json.dumps(report, indent=2) + "\n")
            if report["budget_failures"]:
                raise ValueError("pilot measurement budget failed; retain the original observation")
            return {
                "collected": True,
                "kind": report["kind"],
                "date": today,
                "review_status": "pending",
            }
        except Exception as error:
            (directory / "failure.json").write_text(
                json.dumps(
                    {
                        "observed_at": datetime.now(UTC).isoformat(),
                        "error_type": type(error).__name__,
                        "review_status": "pending",
                        "collected": False,
                    }
                )
                + "\n"
            )
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--preparation", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(observe(read_plan(args.plan), args.output, preparation=args.preparation)))
    except Exception as error:
        print(
            json.dumps(
                {"collected": False, "error_type": type(error).__name__, "human_review": "pending"}
            )
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
