"""Native host identity and explicit host-to-Linux bind-mount translation."""

from __future__ import annotations

import csv
import os
import platform
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath


def container_user() -> str:
    if platform.system() == "Windows":
        # Docker Desktop mediates NTFS access; Windows has no POSIX UID/GID.
        # Keep the image's declared non-root workload UID, never fall back to root.
        return "50000:50000"
    return f"{os.getuid()}:{os.getgid()}"


def container_path(path: str | Path, *, system: str | None = None) -> str:
    value = str(path)
    if any(character in value for character in ("\n", "\r", ",")):
        raise ValueError("Docker bind paths cannot contain newlines or commas")
    if (system or platform.system()) == "Windows":
        windows = PureWindowsPath(value)
        if not windows.is_absolute() or windows.drive.startswith("\\\\"):
            raise ValueError("use an absolute local Windows drive path; UNC mounts are unqualified")
        return "/jarvis/host/" + windows.drive[0].lower() + "/" + "/".join(windows.parts[1:])
    posix = Path(value)
    if not posix.is_absolute():
        raise ValueError("Docker bind paths must be absolute")
    return str(posix)


def local_environment(values: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Translate physical Source paths only; logical input identities stay intact."""
    from jobs.common.analysis import AnalysisPolicy
    from jobs.common.data_access.models import AccessConfig, Source
    from jobs.common.resources import AdmissionConfig

    result = dict(values)
    mounts: dict[Path, bool] = {}

    def mount(path: Path, readonly: bool) -> str:
        path = path.resolve()
        target = container_path(path)
        if path == Path(path.anchor) or path == Path.home():
            raise ValueError("local workloads require dedicated private mount paths")
        if path in mounts and mounts[path] != readonly:
            raise ValueError("local reader and writer mounts overlap")
        mounts[path] = readonly
        return target

    def source(item: Source, *, readonly: bool) -> Source:
        updates = {}
        if item.plugin == "sqlite":
            path = Path(item.path or "")
            if not path.is_absolute():
                raise ValueError("local SQLite needs an absolute host path")
            if readonly:
                updates["path"] = mount(path, True)
            else:
                parent = path.parent
                if parent == Path(parent.anchor) or parent == Path.home():
                    raise ValueError("local writable database needs a private directory")
                parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                mount(parent, False)
                updates["path"] = container_path(path.resolve())
        if item.sslrootcert:
            certificate = Path(item.sslrootcert)
            if certificate.is_file():
                updates["sslrootcert"] = mount(certificate, True)
        return item.model_copy(update=updates)

    if result.get("RP_LOCAL_ROOT"):
        root = Path(result["RP_LOCAL_ROOT"])
        if platform.system() == "Windows" and root.drive and not root.is_absolute():
            raise ValueError("Windows drive-relative output paths are ambiguous")
        root = root.resolve()
        if root == Path(root.anchor) or root == Path.home():
            raise ValueError("local outputs require a dedicated private directory")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        result["RP_LOCAL_ROOT"] = mount(root, False)
    if result.get("RP_DATA_ACCESS_CONFIG"):
        data = AccessConfig.model_validate_json(result["RP_DATA_ACCESS_CONFIG"])
        result["RP_DATA_ACCESS_CONFIG"] = data.model_copy(
            update={
                "sources": {
                    name: source(item, readonly=True) for name, item in data.sources.items()
                }
            }
        ).model_dump_json()
    if result.get("RP_ANALYSIS_CONFIG"):
        policy = AnalysisPolicy.from_env(values)
        data = policy.data.model_copy(
            update={
                "sources": {
                    name: source(item, readonly=True) for name, item in policy.data.sources.items()
                },
            }
        )
        result["RP_ANALYSIS_CONFIG"] = policy.model_copy(
            update={
                "data": data,
                "audit": source(policy.audit, readonly=False),
            }
        ).model_dump_json()
    if result.get("RP_RESOURCE_CONFIG"):
        admission = AdmissionConfig.from_env(values)
        result["RP_RESOURCE_CONFIG"] = admission.model_copy(
            update={
                "state": source(admission.state, readonly=False),
            }
        ).model_dump_json()
    if result.get("RP_DATA_QUARANTINE_CONFIG"):
        from jobs.common.data_access.contracts import QuarantineConfig

        quarantine = QuarantineConfig.model_validate_json(result["RP_DATA_QUARANTINE_CONFIG"])
        result["RP_DATA_QUARANTINE_CONFIG"] = quarantine.model_copy(
            update={
                "state": source(quarantine.state, readonly=False),
            }
        ).model_dump_json()
    for reader, readonly in mounts.items():
        if readonly and any(
            not parent_readonly and reader.is_relative_to(parent)
            for parent, parent_readonly in mounts.items()
            if parent != reader
        ):
            raise ValueError("local database reader lies inside a writable mount")
    arguments = []
    for host, readonly in mounts.items():
        arguments += [
            "--mount",
            f"type=bind,source={host},target={container_path(host)}"
            + (",readonly" if readonly else ""),
        ]
    return result, arguments


def secure_file(path: Path) -> None:
    """Restrict an existing empty file before writing a runtime payload."""
    if platform.system() != "Windows":
        path.chmod(0o600)
        return
    try:
        identity = subprocess.run(
            ["whoami.exe", "/user", "/fo", "csv", "/nh"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        rows = list(csv.reader(identity.stdout.strip().splitlines()))
        sid = rows[0][1]
        if len(rows) != 1 or not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise ValueError
        subprocess.run(
            ["icacls.exe", str(path), "/inheritance:r", "/grant:r", f"*{sid}:(F)"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        raise ValueError("cannot restrict Windows runtime file ACL") from None


@contextmanager
def local_runtime(values: dict[str, str]) -> Iterator[tuple[Path, list[str]]]:
    # Validate physical host paths before translating them to Linux paths. Native
    # Windows policy validation must never reinterpret /jarvis/host as a host path.
    from ctl.commands._util import deployment_env, private_environment_file

    selected = deployment_env(values)
    if values.get("RP_LOCAL_ROOT"):
        selected["RP_LOCAL_ROOT"] = values["RP_LOCAL_ROOT"]
    mapped, mounts = local_environment(selected)
    with private_environment_file(mapped) as runtime:
        yield runtime, mounts
