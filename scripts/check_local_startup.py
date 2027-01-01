"""Qualify the owned local lifecycle against a real, explicitly selected CI image."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def command(args, *, env, cwd, structured=False):
    result = subprocess.run(
        args, env=env, cwd=cwd, capture_output=True, text=True, timeout=180, check=True
    )
    return json.loads(result.stdout) if structured else result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Explicit immutable Docker image ID/digest.")
    parser.add_argument("--identity", type=Path, required=True)
    args = parser.parse_args()
    identity = json.loads(args.identity.read_text())
    with tempfile.TemporaryDirectory(prefix="jarvis-start-native-") as directory:
        root = Path(directory).resolve()
        env = {**os.environ, "JARVIS_HOME": str(root / "Private settings étude")}
        bundle = root / "targets.json"
        bundle.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "targets": [
                        {
                            "project": "synthetic",
                            "environment": "dev",
                            "kind": "local",
                            "provider": identity["cloud"],
                            "profile": identity["profile"],
                            "image": args.image,
                            "identity": identity,
                            "ttl_seconds": 300,
                        }
                    ],
                }
            )
        )
        ctl = [sys.executable, "-m", "ctl.main"]
        command([*ctl, "setup", "--bundle", str(bundle), "--json"], env=env, cwd=root)
        try:
            first = command([*ctl, "start", "--json"], env=env, cwd=root, structured=True)
            assert first["ok"] and not first["result"]["reused"]
            name = first["result"]["workspace"]
            command(
                [
                    "docker",
                    "exec",
                    name,
                    "python",
                    "-c",
                    "from pathlib import Path; "
                    "Path('/data/notebooks/saved.txt').write_text('retained')",
                ],
                env=env,
                cwd=root,
            )
            second = command([*ctl, "start", "--json"], env=env, cwd=root, structured=True)
            assert second["result"]["reused"] and second["result"]["workspace"] == name
            command([*ctl, "stop", "--json"], env=env, cwd=root)
            assert (Path(first["result"]["saved_files"]) / "saved.txt").read_text() == "retained"
            third = command([*ctl, "start", "--json"], env=env, cwd=root, structured=True)
            assert not third["result"]["reused"]
            assert (
                command(
                    ["docker", "exec", name, "cat", "/data/notebooks/saved.txt"], env=env, cwd=root
                )
                == "retained"
            )
            # Verify CLI child exit propagation through a real Docker PTY.
            if os.name != "nt":
                import pty
                import select
                import time

                master, slave = pty.openpty()
                child = subprocess.Popen(
                    [*ctl, "start", "--no-input"],
                    env=env,
                    cwd=root,
                    stdin=slave,
                    stdout=slave,
                    stderr=slave,
                )
                os.close(slave)
                try:
                    deadline = time.monotonic() + 30
                    received = b""
                    while child.poll() is None and time.monotonic() < deadline:
                        if select.select([master], [], [], 0.2)[0]:
                            try:
                                received += os.read(master, 65536)
                            except OSError:
                                break
                            if b"ready" in received:
                                os.write(master, b"exit 42\n")
                                received = b""
                    assert child.wait(timeout=5) == 42
                finally:
                    if child.poll() is None:
                        child.terminate()
                        child.wait(timeout=10)
                    os.close(master)
        finally:
            command([*ctl, "stop", "--json"], env=env, cwd=root)
    print("local startup/reconnect/stop and saved-work retention passed with a real Docker image")


if __name__ == "__main__":
    main()
