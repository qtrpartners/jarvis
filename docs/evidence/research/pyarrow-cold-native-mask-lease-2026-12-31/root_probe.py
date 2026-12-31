"""Stock-helper root/boot checks before any clone exists; no disk contents read."""

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def emit(value):
    text = json.dumps(value, sort_keys=True)
    if len(text.encode()) > 16384:
        text = json.dumps(
            {
                "stage": value.get("stage"),
                "oversized": True,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "bytes": len(text.encode()),
            },
            sort_keys=True,
        )
    print("JARVIS_ROOT_PROBE_DIAGNOSTIC " + text, file=sys.stderr, flush=True)


def probe(value, runner=subprocess.run):
    if (
        os.geteuid() != 0
        or set(value) != {"expected_boot_device"}
        or not re.fullmatch(r"[a-zA-Z0-9_-]{1,63}", value["expected_boot_device"])
    ):
        raise ValueError("Exact boot device and root required")
    for tool in [
        "systemctl",
        "mount",
        "umount",
        "blockdev",
        "lsblk",
        "dumpe2fs",
        "findmnt",
    ]:
        if shutil.which(tool) is None:
            raise ValueError("Required stock helper tool missing")
    for unit in ["docker.service", "docker.socket", "containerd.service"]:
        state = runner(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            timeout=10,
            check=False,
        )
        if state.returncode not in (3, 4):
            raise ValueError("Container daemon not positively inactive")
    if glob.glob("/dev/disk/by-id/google-cold-*"):
        raise ValueError("Clone attached before stock root verification")
    argv = ["lsblk", "--json", "--tree", "--output", "PATH,TYPE,MOUNTPOINTS"]
    value0 = runner(
        argv,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if value0.returncode:
        emit(
            {
                "stage": "lsblk-command",
                "argv": argv,
                "returncode": value0.returncode,
                "stdout": value0.stdout[:8192],
                "stderr": value0.stderr[:2048],
            }
        )
        raise ValueError("Stock-helper block layout query failed")
    try:
        layout = json.loads(value0.stdout)
    except ValueError:
        emit({"stage": "lsblk-JSON", "argv": argv, "stdout": value0.stdout[:8192]})
        raise ValueError("Stock-helper block layout JSON invalid") from None
    version0 = runner(
        ["lsblk", "--version"], capture_output=True, text=True, timeout=5, check=False
    )
    version = version0.stdout.strip()
    # Retain bounded kernel metadata on success and before a layout assertion.
    # No filesystem contents, environment, application or copied disk is read.
    diagnostic = {
        "stage": "stock-helper-layout",
        "uid": os.geteuid(),
        "lsblk_argv": argv,
        "lsblk_version": version,
        "layout": layout,
    }
    encoded = json.dumps(diagnostic, sort_keys=True)
    if len(encoded.encode()) > 16384:
        diagnostic["layout"] = {
            "omitted_oversize": True,
            "sha256": hashlib.sha256(value0.stdout.encode()).hexdigest(),
            "bytes": len(value0.stdout.encode()),
        }
        emit(diagnostic)
        raise ValueError("Helper layout exceeds bounded diagnostic scope")
    emit(diagnostic)
    if version0.returncode:
        raise ValueError("Stock-helper lsblk version query failed")
    disks = [n for n in layout["blockdevices"] if n.get("type") == "disk"]
    boot = Path("/dev/disk/by-id/google-" + value["expected_boot_device"])
    if len(disks) != 1 or str(boot.resolve(strict=True)) != disks[0]["path"]:
        raise ValueError("Helper must contain only its exact new boot disk")
    nodes = []

    def visit(items):
        for node in items:
            nodes.append(node)
            visit(node.get("children", []))

    visit([disks[0]])
    if (
        len(
            [
                n
                for n in nodes
                if isinstance(n.get("mountpoints"), list) and "/" in n["mountpoints"]
            ]
        )
        != 1
    ):
        raise ValueError("Root filesystem not on the sole new helper boot")
    return {
        "uid": 0,
        "root_filesystem_from_helper_boot": True,
        "clone_disks_attached_at_boot": 0,
        "container_daemons_inactive": True,
        "required_stock_tools_present": True,
    }


if __name__ == "__main__":
    print(json.dumps(probe(json.loads(sys.stdin.read(1024)))))
