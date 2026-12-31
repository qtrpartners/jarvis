"""Inspect approved boot-disk clones without executing or exporting their config."""

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path, PurePosixPath

import tomllib

ROLES = ("control", "feed", "notebook")
MAX_FILE = 1024 * 1024
MAX_FILES = 512
MAX_TOTAL = 16 * 1024 * 1024
UNIT = re.compile(
    r"(?:jarvis-[A-Za-z0-9@_.-]+|docker|containerd)\.(?:service|socket|timer)(?:\.conf)?$"
)
POLICIES = {"no", "on-failure", "always", "unless-stopped"}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def confined(root, relative):
    """Resolve links inside the mounted clone, never against the helper's root."""
    todo = list(PurePosixPath(relative).parts)
    if not todo or todo[0] == "/":
        raise ValueError("Relative allowlisted path required")
    resolved = []
    links = 0
    while todo:
        part = todo.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            if not resolved:
                raise ValueError("Link escapes the clone root")
            resolved.pop()
            continue
        candidate = root.joinpath(*resolved, part)
        if candidate.is_symlink():
            links += 1
            if links > 16:
                raise ValueError("Too many filesystem links")
            target = PurePosixPath(os.readlink(candidate))
            if target.is_absolute():
                resolved = []
                target = target.relative_to("/")
            todo = list(target.parts) + todo
        else:
            resolved.append(part)
    return root.joinpath(*resolved)


class Reader:
    def __init__(self, root):
        self.root = root
        self.files = 0
        self.bytes = 0

    def load(self, relative, category):
        path = confined(self.root, relative)
        resolved = path.relative_to(self.root).as_posix()
        if category == "unit":
            allowed = resolved.startswith(
                (
                    "etc/systemd/system/",
                    "usr/lib/systemd/system/",
                    "lib/systemd/system/",
                )
            )
        elif category == "container":
            allowed = bool(
                re.fullmatch(
                    r"var/lib/docker/containers/[0-9a-f]{64}/hostconfig.json", resolved
                )
            )
        elif category == "release":
            allowed = bool(
                re.fullmatch(
                    r"opt/research/(control|feed|notebook)/\.env\.(?:tag|previous-tag)",
                    resolved,
                )
            )
        else:
            allowed = resolved in {
                "etc/docker/daemon.json",
                "etc/containerd/config.toml",
                "etc/rc.local",
                "etc/crontab",
            } or resolved.startswith("etc/cron.d/")
        if not allowed:
            raise ValueError("Resolved path is outside the config allowlist")
        info = path.stat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size > MAX_FILE
            or info.st_nlink != 1
        ):
            raise ValueError("Config file type/size exceeds inspection scope")
        self.files += 1
        self.bytes += info.st_size
        if self.files > MAX_FILES or self.bytes > MAX_TOTAL:
            raise ValueError("Inspection file/byte budget exceeded")
        return path.read_bytes()


def unit_summary(value):
    text = value.decode("utf-8", errors="strict")
    safe = {"Restart", "WantedBy", "RequiredBy", "ConditionPathExists"}
    result = {"sha256": digest(value), "bytes": len(value), "directives": {}}
    for line in text.splitlines():
        key, sep, item = line.partition("=")
        key = key.strip()
        if sep and key in safe:
            # Values may be customized; export only bounded configuration classes.
            if key == "Restart":
                result["directives"][key] = (
                    item.strip()
                    if item.strip()
                    in {
                        "no",
                        "always",
                        "on-failure",
                        "on-success",
                        "on-abnormal",
                        "on-abort",
                        "on-watchdog",
                    }
                    else "unrecognized"
                )
            else:
                result["directives"][key + "_present"] = True
    result["contains_container_start_reference"] = any(
        x in text.lower() for x in ("docker", "containerd", "podman", "jarvis-compose")
    )
    result["environment_directive_present"] = any(
        x.lstrip().startswith(("Environment=", "EnvironmentFile="))
        for x in text.splitlines()
    )
    return result


def inspect_root(root, role):
    if role not in ROLES:
        raise ValueError("Unknown production role")
    reader = Reader(root)
    result = {
        "schema_version": 1,
        "role": role,
        "read_only": True,
        "units": [],
        "unreviewed_unit_names_sha256": [],
        "container_restart_policies": [],
        "release_metadata": {},
        "other_boot_entrypoints": [],
    }
    for base in ("etc/systemd/system", "usr/lib/systemd/system", "lib/systemd/system"):
        directory = confined(root, base)
        if not directory.exists():
            continue
        entries = list(directory.iterdir())
        if len(entries) > MAX_FILES:
            raise ValueError("Unit directory exceeds inspection scope")
        for entry in entries:
            relative = str(PurePosixPath(base) / entry.name)
            if (
                entry.name.endswith((".wants", ".requires", ".d"))
                and entry.is_dir()
                and not entry.is_symlink()
            ):
                children = list(entry.iterdir())
                if len(children) > MAX_FILES:
                    raise ValueError("Unit dependency directory exceeds scope")
                for child in children:
                    if child.is_symlink() and (
                        UNIT.fullmatch(child.name)
                        or entry.name.endswith(".d")
                        and UNIT.fullmatch(entry.name[:-2])
                    ):
                        target = os.readlink(child)
                        result["units"].append(
                            {
                                "path": str(PurePosixPath(relative) / child.name),
                                "kind": "dependency-link",
                                "target_sha256": digest(target.encode()),
                                "masked": target == "/dev/null",
                            }
                        )
                    elif (
                        child.is_file()
                        and entry.name.endswith(".d")
                        and UNIT.fullmatch(entry.name[:-2])
                    ):
                        data = reader.load(
                            str(PurePosixPath(relative) / child.name), "unit"
                        )
                        result["units"].append(
                            {
                                "path": str(PurePosixPath(relative) / child.name),
                                **unit_summary(data),
                            }
                        )
                continue
            if not UNIT.fullmatch(entry.name):
                if base == "etc/systemd/system" and entry.name.endswith(
                    (".service", ".timer", ".socket")
                ):
                    result["unreviewed_unit_names_sha256"].append(
                        digest(entry.name.encode())
                    )
                continue
            if entry.is_symlink() and os.readlink(entry) == "/dev/null":
                result["units"].append(
                    {"path": relative, "kind": "mask", "masked": True}
                )
            elif confined(root, relative).is_file():
                data = reader.load(relative, "unit")
                result["units"].append({"path": relative, **unit_summary(data)})
    daemon = confined(root, "etc/docker/daemon.json")
    custom_root = False
    if daemon.exists():
        raw = reader.load("etc/docker/daemon.json", "config")
        config = json.loads(raw)
        custom_root = config.get("data-root", "/var/lib/docker") != "/var/lib/docker"
        result["docker_daemon"] = {
            "sha256": digest(raw),
            "custom_data_root": custom_root,
            "live_restore": config.get("live-restore") is True,
        }
    else:
        result["docker_daemon"] = {"present": False, "custom_data_root": False}
    containerd = confined(root, "etc/containerd/config.toml")
    if containerd.exists():
        raw = reader.load("etc/containerd/config.toml", "config")
        config = tomllib.loads(raw.decode())
        result["containerd"] = {
            "config_sha256": digest(raw),
            "custom_root": config.get("root", "/var/lib/containerd")
            != "/var/lib/containerd",
            "custom_state": config.get("state", "/run/containerd") != "/run/containerd",
        }
    else:
        result["containerd"] = {"config_present": False}
    result["containerd_store_directory_present"] = confined(
        root, "var/lib/containerd"
    ).exists()
    result["docker_volume_directory_present"] = confined(
        root, "var/lib/docker/volumes"
    ).exists()
    containers = confined(root, "var/lib/docker/containers")
    if containers.exists() and not custom_root:
        directories = list(containers.iterdir())
        if len(directories) > 128:
            raise ValueError("Container inventory exceeds128")
        for directory in directories:
            if (
                not re.fullmatch(r"[0-9a-f]{64}", directory.name)
                or directory.is_symlink()
            ):
                raise ValueError("Unexpected container storage entry")
            relative = f"var/lib/docker/containers/{directory.name}/hostconfig.json"
            if not (root / relative).exists():
                raise ValueError("Container host configuration missing")
            raw = reader.load(relative, "container")
            policy = json.loads(raw).get("RestartPolicy", {})
            name = policy.get("Name", "no")
            result["container_restart_policies"].append(
                {
                    "container_id_sha256": digest(directory.name.encode()),
                    "config_sha256": digest(raw),
                    "policy": name if name in POLICIES else "unrecognized",
                    "maximum_retry_count": policy.get("MaximumRetryCount")
                    if type(policy.get("MaximumRetryCount")) is int
                    else None,
                    "bind_mapping_hashes": [
                        digest(x.encode())
                        for x in json.loads(raw).get("Binds", []) or []
                        if isinstance(x, str)
                    ],
                    "mount_types": [
                        x.get("Type")
                        if x.get("Type")
                        in {"bind", "volume", "tmpfs", "npipe", "cluster"}
                        else "unrecognized"
                        for x in json.loads(raw).get("Mounts", []) or []
                        if isinstance(x, dict)
                    ],
                }
            )
    for name in ("tag", "previous-tag"):
        relative = f"opt/research/{role}/.env.{name}"
        if not confined(root, relative).exists():
            result["release_metadata"][name] = {"present": False}
            continue
        raw = reader.load(relative, "release")
        pairs = [
            line.split("=", 1) for line in raw.decode().splitlines() if "=" in line
        ]
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate release-reference keys")
        if set(fields) - {"IMAGE_TAG", "IMAGE_DIGEST", "IMAGE_DIGEST_SUFFIX"}:
            raise ValueError("Unexpected field in release-reference file")
        value = fields.get("IMAGE_DIGEST", "")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
            raise ValueError("Release digest is invalid")
        if (
            not re.fullmatch(
                r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", fields.get("IMAGE_TAG", "")
            )
            or fields.get("IMAGE_DIGEST_SUFFIX", "@" + value) != "@" + value
        ):
            raise ValueError("Release tag/suffix is invalid")
        result["release_metadata"][name] = {
            "present": True,
            "file_sha256": digest(raw),
            "image_digest": value,
        }
    candidates = ["etc/rc.local", "etc/crontab"]
    cron = confined(root, "etc/cron.d")
    if cron.exists():
        names = list(cron.iterdir())
        if len(names) > 32:
            raise ValueError("Cron inventory exceeds scope")
        candidates += [
            "etc/cron.d/" + p.name for p in names if p.is_file() and not p.is_symlink()
        ]
    for relative in candidates:
        if confined(root, relative).exists():
            raw = reader.load(relative, "config")
            result["other_boot_entrypoints"].append(
                {
                    "path_sha256": digest(relative.encode()),
                    "file_sha256": digest(raw),
                    "contains_container_reference": any(
                        x in raw.lower()
                        for x in (
                            b"docker",
                            b"compose",
                            b"podman",
                            b"containerd",
                            b"jarvis",
                        )
                    ),
                }
            )
    result["bytes_read"] = reader.bytes
    result["files_read"] = reader.files
    result["deployment_authorized"] = False
    result["actual_boot_permission_established"] = False
    return result


def mounted_inspection(device, role):
    if role not in ROLES or device != f"/dev/disk/by-id/google-cold-{role}":
        raise ValueError("Only the reviewed clone device for this role is allowed")
    for unit in ("docker.service", "docker.socket", "containerd.service"):
        state = subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            timeout=15,
            check=False,
        )
        if state.returncode == 0:
            raise ValueError("Inspection helper must not run a container daemon")
    subprocess.run(
        ["blockdev", "--setro", device], check=True, capture_output=True, timeout=15
    )
    if (
        subprocess.check_output(
            ["blockdev", "--getro", device], text=True, timeout=15
        ).strip()
        != "1"
    ):
        raise ValueError("Clone kernel read-only state not verified")
    data = json.loads(
        subprocess.check_output(
            ["lsblk", "--json", "--output", "PATH,TYPE,FSTYPE,MOUNTPOINT", device],
            text=True,
            timeout=15,
        )
    )
    nodes = []

    def visit(items):
        for item in items:
            nodes.append(item)
            visit(item.get("children", []))

    visit(data["blockdevices"])
    roots = [x for x in nodes if x.get("fstype") == "ext4"]
    if len(roots) != 1 or any(x.get("mountpoint") for x in nodes):
        raise ValueError(
            "Require one unmounted ext4 filesystem; no filesystem repair allowed"
        )
    target = Path("/run/jarvis-coldinspect") / role
    target.mkdir(parents=True, mode=0o700, exist_ok=False)
    mounted = False
    try:
        subprocess.run(
            [
                "mount",
                "-t",
                "ext4",
                "-o",
                "ro,noload,nodev,nosuid,noexec",
                roots[0]["path"],
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        mounted = True
        return inspect_root(target, role)
    finally:
        if mounted:
            subprocess.run(
                ["umount", str(target)], check=True, capture_output=True, timeout=30
            )
        target.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=ROLES, required=True)
    parser.add_argument("--device", required=True)
    args = parser.parse_args()
    encoded = json.dumps(mounted_inspection(args.device, args.role), sort_keys=True)
    if len(encoded.encode()) > 1024 * 1024:
        raise ValueError("Sanitized result exceeds1MiB")
    print(encoded)
