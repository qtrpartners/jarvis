"""Native capsule for an approved disposable original-host copy, never originals.

Executed over the existing strictly pinned one-authentication transport. All
imported bytes are checked against the owner-bound source manifest first.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

MODULES = {
    "__init__",
    "cold_host_inventory",
    "cold_host_masks",
    "maintenance_copy_contract",
    "maintenance_copy_application",
    "maintenance_copy_runtime",
}


def metadata(name):
    request = Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/" + name,
        headers={"Metadata-Flavor": "Google"},
    )
    with urlopen(request, timeout=5) as response:
        return response.read(16384).decode()


def main():
    os.umask(0o077)
    if os.geteuid() != 0:
        raise ValueError("Root is required only inside the disposable copy")
    raw = sys.stdin.buffer.read(65537)
    if len(raw) > 65536:
        raise ValueError("Request exceeds the bounded capsule contract")
    value = json.loads(raw)
    if set(value) != {"role", "action", "image", "instance_id", "expires", "prefix", "host"}:
        raise ValueError("Unexpected disposable-copy request")
    if (
        value["role"] not in {"control", "feed", "notebook"}
        or value["action"] not in {"inhibited", "prepare", "activate", "verify"}
        or not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", value["prefix"])
        or metadata("name") != value["prefix"] + "-" + value["role"]
        or metadata("id") != value["instance_id"]
    ):
        raise ValueError("Exact new copy VM identity required; production names are forbidden")
    expires = datetime.fromisoformat(value["expires"].replace("Z", "+00:00")).timestamp()
    if not 0 < expires - time.time() <= 3600:
        raise ValueError("Bounded current activation lease required")
    root = Path("/opt/jarvis-copy-rehearsal")
    if root.resolve(strict=True) != root:
        raise ValueError("Real trusted source directory required")
    hashes = value["host"].get("module_sha256", {})
    if set(hashes) != MODULES:
        raise ValueError("Complete frozen module inventory required")
    for name, expected in hashes.items():
        path = root / "scripts" / (name + ".py")
        info = path.lstat()
        if (
            path.is_symlink()
            or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > 512 * 1024
            or hashlib.sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise ValueError("Frozen trusted guest source differs")
    sys.path.insert(0, str(root))
    from scripts.maintenance_copy_runtime import CopyGuest

    guest = CopyGuest(value)
    result = guest.execute()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
