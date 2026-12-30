"""Resource and identity gates for the proposed task-owned Mac; never starts it."""

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


def read_plan(root):
    path = root / "plan.json"
    if path.is_symlink():
        raise RuntimeError("ForeignPlan")
    data = path.read_bytes()
    plan = json.loads(data)
    if plan["guest_cpu_count"] != 2 or plan["guest_memory_MiB"] != 4096:
        raise RuntimeError("ResourceScopeChanged")
    if plan["scratch_volume_max_bytes"] != 44 * 1024**3:
        raise RuntimeError("StorageScopeChanged")
    if plan["maximum_guest_work_seconds"] != 3600 or plan["cleanup_reservation_seconds"] != 300:
        raise RuntimeError("TimeScopeChanged")
    if plan["GCP_starts"] != 0 or plan["Windows_actions"] is not False:
        raise RuntimeError("ForeignResourceScope")
    if plan["host_trust_proxy_DNS_changes"] is not False:
        raise RuntimeError("HostSettingsScopeChanged")
    url = urlsplit(plan["image"]["url"])
    if (
        url.scheme != "https"
        or url.hostname != "updates.cdn-apple.com"
        or url.username
        or url.password
        or url.query
    ):
        raise RuntimeError("ForeignRestoreSource")
    if (
        plan["image"]["filesize"] != 15738221177
        or plan["image"]["sha256sum"]
        != "62aad6a3849eca5f368dc6768356f7d9a939f05463989d18c04d36990dec105a"
    ):
        raise RuntimeError("RestoreSubjectChanged")
    return plan, hashlib.sha256(data).hexdigest()


def require_owner(root):
    if (root / "lease-closed.json").exists():
        raise RuntimeError("LocalVMLeaseConsumed")
    plan, sha = read_plan(root)
    path = root / "owner-vm-lease.json"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("OwnerVMLeaseRequired")
    value = json.loads(path.read_text())
    if value != {
        "owner_approved": True,
        "plan_sha256": sha,
        "one_local_installation_lifecycle": True,
        "GCP_starts": 0,
        "host_trust_proxy_DNS_changes": False,
        "maximum_work_seconds": 3600,
        "cleanup_seconds": 300,
    }:
        raise RuntimeError("OwnerVMLeaseRequired")
    return plan


def capacity(plan, free_bytes):
    if free_bytes < plan["scratch_volume_max_bytes"] + plan["minimum_host_free_reserve_bytes"]:
        raise RuntimeError("InsufficientHostStorageReserve")


def own_vm(plan, value):
    if isinstance(value, list):
        if len(value) != 1:
            raise RuntimeError("AmbiguousVMReadback")
        value = value[0]
    fields = {k.lower().replace("_", "").replace(" ", ""): v for k, v in value.items()}
    identifier = str(fields.get("uuid", fields.get("id", ""))).strip("{}").lower()
    name = fields.get("name")
    home = fields.get("home", fields.get("homepath", fields.get("path")))
    if (
        identifier != plan["vm_uuid"].lower()
        or name != plan["vm_name"]
        or not isinstance(home, str)
    ):
        raise RuntimeError("ForeignVM")
    expected = Path(plan["vm_parent"]).resolve()
    actual = Path(home).expanduser().resolve()
    if not actual.is_relative_to(expected) or actual == expected:
        raise RuntimeError("ForeignVMStorage")
    return fields
