"""Bounded retained project source shared by report and live-app recovery."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path, PurePosixPath, PureWindowsPath

from jobs.common.private_files import secure_file
from jobs.common.research.models import BuildContract, ResearchError
from jobs.common.research.project import verify_source


def decode(source: dict[str, str], contract: BuildContract) -> dict[str, bytes]:
    for name in source:
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or not path.parts
            or "\\" in name
            or ":" in name
            or PureWindowsPath(name).is_reserved()
            or ".git" in path.parts
        ):
            raise ResearchError("unsafe retained source path")
    if set(source) != set(contract.source_files):
        raise ResearchError("retained source closure differs from its build contract")
    result, total = {}, 0
    for name, encoded in source.items():
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ResearchError("invalid retained source encoding") from None
        total += len(raw)
        if total > 5_000_000 or hashlib.sha256(raw).hexdigest() != contract.source_files[name]:
            raise ResearchError("retained source identity or size mismatch")
        result[name] = raw
    return result


def restore(source: dict[str, str], contract: BuildContract, destination: Path) -> None:
    sources = decode(source, contract)
    if destination.exists() and any(destination.iterdir()):
        raise ResearchError("source restore requires an empty destination")
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ResearchError("source restore cannot follow a symlink")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    secure_file(destination)
    for name, raw in sources.items():
        path = destination / name
        if not path.resolve().is_relative_to(destination.resolve()):
            raise ResearchError("retained source escapes its recovery destination")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for parent in path.parents:
            if not parent.is_relative_to(destination):
                break
            secure_file(parent)
        with path.open("xb") as stream:
            secure_file(path)
            stream.write(raw)
    verify_source(destination, contract)
