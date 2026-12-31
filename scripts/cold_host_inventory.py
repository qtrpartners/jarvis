"""Bounded inert-root inventory. Never read environment values or execute root code.

Output is restricted operator evidence, not a public artifact. Mount/device and
cloud identity checks belong to the separately approved inspection operator.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath

ROLES = ("control", "feed", "notebook")
UNIT = re.compile(
    r"[A-Za-z0-9_@.\\:-]+\.(?:service|socket|timer|path|target|mount|automount|device|slice|swap)"
)
BASES = ("etc/systemd/system", "usr/lib/systemd/system", "lib/systemd/system")
RELATIONS = {
    "Requires",
    "Wants",
    "Requisite",
    "BindsTo",
    "PartOf",
    "Before",
    "After",
    "Conflicts",
    "WantedBy",
    "RequiredBy",
    "Also",
    "Unit",
    "Service",
}
PRIOR_UNIT = re.compile(
    r"(?:jarvis-[A-Za-z0-9@_.-]+|docker|containerd)\.(?:service|socket|timer)(?:\.conf)?$"
)


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def confined(root: Path, relative: str) -> Path:
    """Interpret absolute symlinks against the inert root, never the helper."""
    todo = list(PurePosixPath(relative).parts)
    if not todo or todo[0] == "/":
        raise ValueError("Relative inventory path required")
    resolved: list[str] = []
    links = 0
    while todo:
        part = todo.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            if not resolved:
                raise ValueError("Link escapes inert root")
            resolved.pop()
            continue
        candidate = root.joinpath(*resolved, part)
        if candidate.is_symlink():
            links += 1
            if links > 32:
                raise ValueError("Excessive link chain")
            target = PurePosixPath(os.readlink(candidate))
            if target.is_absolute():
                resolved = []
                target = target.relative_to("/")
            todo = list(target.parts) + todo
        else:
            resolved.append(part)
    return root.joinpath(*resolved)


class Reader:
    def __init__(self, root: Path):
        self.root = root
        self.files = 0
        self.bytes = 0

    def load(self, relative: str, category: str) -> bytes:
        path = confined(self.root, relative)
        resolved = path.relative_to(self.root).as_posix()
        if category == "unit":
            parts = PurePosixPath(resolved).parts
            allowed = any(resolved.startswith(base + "/") for base in BASES) and (
                bool(UNIT.fullmatch(parts[-1]))
                or parts[-1].endswith(".conf")
                and len(parts) > 1
                and parts[-2].endswith(".d")
                and bool(UNIT.fullmatch(parts[-2][:-2]))
            )
        elif category == "container":
            allowed = bool(
                re.fullmatch(r"var/lib/docker/containers/[0-9a-f]{64}/hostconfig.json", resolved)
            )
        elif category == "compose":
            allowed = bool(
                re.fullmatch(
                    r"opt/research/(?:control|feed|notebook)/compose/[a-zA-Z0-9_.-]+\.ya?ml",
                    resolved,
                )
            )
        elif category == "fstab":
            allowed = resolved == "etc/fstab"
        else:
            allowed = False
        if not allowed:
            raise ValueError("Resolved inventory file is outside allowlist")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
                raise ValueError("Inventory file type/size unsupported")
            self.files += 1
            self.bytes += info.st_size
            if self.files > 2048 or self.bytes > 16 * 1024**2:
                raise ValueError("Inventory read budget exceeded")
            data = os.read(fd, 1024**2 + 1)
            if len(data) != info.st_size:
                raise ValueError("Inventory file changed while reading")
            return data
        finally:
            os.close(fd)


def unit_summary(raw: bytes) -> dict:
    result: dict = {
        "sha256": sha(raw),
        "relations": {},
        "executables": [],
        "environment_directive_present": False,
    }
    text = raw.decode("utf-8")
    result["container_reference_present"] = any(
        v in text.lower() for v in ("docker", "containerd", "podman", "jarvis-compose")
    )
    for line in text.splitlines():
        if line.lstrip().startswith(("#", ";")):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator:
            continue
        if key in {
            "Environment",
            "EnvironmentFile",
            "PassEnvironment",
            "LoadCredential",
            "SetCredential",
        }:
            result["environment_directive_present"] = True
        elif key in RELATIONS:
            tokens = value.split()
            result["relations"].setdefault(key, []).extend(v for v in tokens if UNIT.fullmatch(v))
            if any(not UNIT.fullmatch(v) for v in tokens):
                result["unparsed_relation"] = True
        elif key.startswith("Exec"):
            token = value.strip().split(maxsplit=1)[0] if value.strip() else ""
            executable = token.lstrip("-@:+!")
            result["executables"].append(
                {
                    "directive": key,
                    "binary": executable
                    if re.fullmatch(r"/[A-Za-z0-9_./+@%-]+", executable)
                    else "unclassified",
                    "command_sha256": sha(value.encode()),
                    "shell_or_interpreter": Path(executable).name
                    in {"sh", "bash", "dash", "python", "python3", "perl", "env"},
                }
            )
    return result


def inventory(root: Path, role: str) -> dict:
    if role not in ROLES or root.resolve() == Path("/"):
        raise ValueError("An inert root and a known role are required")
    reader = Reader(root)
    records: list[dict] = []
    outside = []
    seen = set()
    for base in BASES:
        directory = confined(root, base)
        if not directory.exists():
            continue
        entries = sorted(directory.iterdir())
        if len(entries) > 1024:
            raise ValueError("Unit entry budget exceeded")
        candidates = []
        for entry in entries:
            relative = base + "/" + entry.name
            if UNIT.fullmatch(entry.name):
                candidates.append((entry, relative))
                if (
                    base == BASES[0]
                    and entry.name.endswith((".service", ".timer", ".socket"))
                    and not PRIOR_UNIT.fullmatch(entry.name)
                ):
                    outside.append({"name": entry.name, "name_sha256": sha(entry.name.encode())})
            elif entry.name.endswith((".wants", ".requires", ".d")):
                if entry.is_symlink() or not entry.is_dir():
                    raise ValueError("Unsupported unit dependency directory")
                children = sorted(entry.iterdir())
                if len(children) > 512:
                    raise ValueError("Unit dependency budget exceeded")
                for child in children:
                    if (
                        UNIT.fullmatch(child.name)
                        or entry.name.endswith(".d")
                        and UNIT.fullmatch(entry.name[:-2])
                        and child.name.endswith(".conf")
                    ):
                        candidates.append((child, relative + "/" + child.name))
        for path, relative in candidates:
            row = {"path": relative}
            if path.is_symlink():
                target = os.readlink(path)
                row.update({"kind": "link", "target": target, "masked": target == "/dev/null"})
                if row["masked"]:
                    records.append(row)
                    continue
            resolved = confined(root, relative)
            row["resolved_path"] = resolved.relative_to(root).as_posix()
            if row["resolved_path"] == "dev/null":
                row["masked"] = True
                records.append(row)
                continue
            if not resolved.exists():
                row["missing_target"] = True
            elif resolved in seen:
                row["same_file_as_prior_record"] = True
            else:
                row.update(unit_summary(reader.load(relative, "unit")))
                seen.add(resolved)
            records.append(row)
    containers = []
    directory = confined(root, "var/lib/docker/containers")
    if directory.exists():
        children = sorted(directory.iterdir())
        if len(children) > 128:
            raise ValueError("Container count exceeds scope")
        for child in children:
            if child.is_symlink() or not re.fullmatch(r"[0-9a-f]{64}", child.name):
                raise ValueError("Unexpected container entry")
            raw = reader.load(
                f"var/lib/docker/containers/{child.name}/hostconfig.json", "container"
            )
            value = json.loads(raw)
            binds = []
            for item in value.get("Binds", []) or []:
                if not isinstance(item, str) or len(item.split(":")) not in (2, 3):
                    raise ValueError("Unsupported Linux bind mapping")
                source, target, *options = item.split(":")
                if (
                    not target.startswith("/")
                    or ".." in PurePosixPath(target).parts
                    or ".." in PurePosixPath(source).parts
                ):
                    raise ValueError("Unsupported bind path")
                if not source.startswith("/") and not re.fullmatch(
                    r"[A-Za-z0-9][A-Za-z0-9_.-]*", source
                ):
                    raise ValueError("Unsupported named volume")
                binds.append(
                    {
                        "source": source,
                        "target": target,
                        "options_sha256": sha(":".join(options).encode()),
                        "read_only": bool(options and "ro" in options[0].split(",")),
                        "kind": "bind" if source.startswith("/") else "volume",
                    }
                )
            mounts = []
            for mount in value.get("Mounts", []) or []:
                kind = mount.get("Type")
                if kind not in {"bind", "volume", "tmpfs"}:
                    raise ValueError("Unsupported Linux mount type")
                source, target = mount.get("Source", ""), mount.get("Target", "")
                if (
                    not isinstance(source, str)
                    or not isinstance(target, str)
                    or not target.startswith("/")
                ):
                    raise ValueError("Unsupported mount mapping")
                if (
                    ".." in PurePosixPath(target).parts
                    or ".." in PurePosixPath(source).parts
                    or source
                    and not source.startswith("/")
                    and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", source)
                ):
                    raise ValueError("Unsupported mount source")
                mounts.append(
                    {
                        "type": kind,
                        "source": source,
                        "target": target,
                        "read_only": mount.get("ReadOnly", False),
                    }
                )
            containers.append(
                {
                    "container_id_sha256": sha(child.name.encode()),
                    "hostconfig_sha256": sha(raw),
                    "restart_policy": value.get("RestartPolicy", {}).get("Name", "no"),
                    "binds": binds,
                    "mounts": mounts,
                }
            )
    compose = []
    directory = confined(root, f"opt/research/{role}/compose")
    if directory.exists():
        entries = sorted(directory.iterdir())
        if len(entries) > 64:
            raise ValueError("Compose inventory budget exceeded")
        for child in entries:
            if re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", child.name):
                raw = reader.load(f"opt/research/{role}/compose/{child.name}", "compose")
                compose.append({"name": child.name, "sha256": sha(raw)})
    fstab = []
    if confined(root, "etc/fstab").exists():
        for line in reader.load("etc/fstab", "fstab").decode().splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split()
            if (
                len(parts) not in (4, 5, 6)
                or not parts[0].startswith(("/dev/", "UUID=", "LABEL=", "PARTUUID=", "PARTLABEL="))
                and parts[0] not in {"none", "tmpfs"}
            ):
                raise ValueError("Fstab entry requires focused review; no raw value exported")
            fstab.append(
                {
                    "source": parts[0],
                    "target": parts[1],
                    "type": parts[2],
                    "options_sha256": sha(parts[3].encode()),
                    "noauto": "noauto" in parts[3].split(","),
                }
            )
    return {
        "schema_version": 1,
        "role": role,
        "units": records,
        "previously_omitted_local_units": outside,
        "containers": containers,
        "compose_file_hashes": compose,
        "fstab": fstab,
        "files_read": reader.files,
        "bytes_read": reader.bytes,
        "environment_values_exported": False,
        "runtime_environment_files_read": False,
        "boot_safety_established": False,
        "production_write_authorized": False,
    }
