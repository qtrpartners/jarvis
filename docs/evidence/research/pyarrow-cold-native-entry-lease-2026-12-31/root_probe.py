"""Stock-helper root/boot checks before any clone exists; no disk contents read."""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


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
    value0 = runner(
        ["lsblk", "--json", "--output", "PATH,TYPE,MOUNTPOINT"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    layout = json.loads(value0.stdout)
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
    if len([n for n in nodes if n.get("mountpoint") == "/"]) != 1:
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
