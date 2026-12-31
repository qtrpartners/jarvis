"""Load only the frozen scripts-only payload on the verified clean helper."""

import base64
import hashlib
import importlib
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

FILES = {
    "scripts/__init__.py",
    "scripts/cold_host_inventory.py",
    "scripts/cold_host_masks.py",
    "scripts/cold_rehearsal_guest.py",
    "scripts/maintenance_forward_repair.py",
    "scripts/maintenance_forward_rehearsal.py",
}


def validated_payload(value):
    if set(value) != {
        "payload_base64",
        "payload_sha256",
        "action",
        "role",
        "reviewed_inventory_sha256",
    }:
        raise ValueError("Unexpected bootstrap fields")
    if value["action"] not in {"inventory", "rehearse", "fault-model"}:
        raise ValueError("Unexpected bootstrap action")
    if value["role"] not in {"control", "feed", "notebook"}:
        raise ValueError("Unexpected bootstrap role")
    data = base64.b64decode(value["payload_base64"], validate=True)
    if (
        len(data) > 1024**2
        or hashlib.sha256(data).hexdigest() != value["payload_sha256"]
    ):
        raise ValueError("Frozen payload hash/size differs")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) != len(FILES) or {x.filename for x in entries} != FILES:
            raise ValueError("Unexpected or duplicate payload member")
        if sum(x.file_size for x in entries) > 1024**2:
            raise ValueError("Payload expansion exceeds limit")
        for entry in entries:
            if entry.flag_bits & 1 or entry.is_dir():
                raise ValueError("Encrypted/directory payload members forbidden")
    return data


def main():
    raw = sys.stdin.buffer.read(2 * 1024**2 + 1)
    if len(raw) > 2 * 1024**2:
        raise ValueError("Bootstrap input exceeds limit")
    value = json.loads(raw)
    data = validated_payload(value)
    directory = Path(tempfile.mkdtemp(prefix="jarvis-cold-payload-", dir="/run"))
    try:
        target = directory / "payload.zip"
        target.write_bytes(data)
        target.chmod(0o600)
        sys.path.insert(0, str(target))
        if value["action"] == "fault-model":
            module = importlib.import_module("scripts.maintenance_forward_rehearsal")
            result = module.rehearse()
        else:
            module = importlib.import_module("scripts.cold_rehearsal_guest")
            result = module.collect_or_rehearse(
                value["role"], value["action"], value["reviewed_inventory_sha256"]
            )
        encoded = json.dumps(result, sort_keys=True)
        if len(encoded.encode()) > 4 * 1024**2:
            raise ValueError("Restricted output exceeds limit")
        print(encoded)
    finally:
        shutil.rmtree(directory)


if __name__ == "__main__":
    main()
