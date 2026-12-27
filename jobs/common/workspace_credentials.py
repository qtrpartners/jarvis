"""Verify broker credential provenance without granting a notebook cloud identity."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import stat
from datetime import UTC, datetime
from pathlib import Path

from jobs.common.data_access.models import Source


def verified_projection(source: Source, env, raw: str) -> bool:
    """Only a root-owned, read-only, unexpired individual projection is accepted.

    The ordinary production environment-credential prohibition remains in force
    everywhere else. Native SQL identities/grants remain the data boundary.
    """
    if platform.system() != "Linux" or os.getuid() != os.geteuid() or os.geteuid() < 100001:
        return False
    path = Path("/run/workspace/projection.json")
    try:
        if any(p.is_symlink() for p in (path, *path.parents)):
            return False
        for directory in path.parents:
            info = directory.stat()
            if info.st_uid != 0 or info.st_mode & 0o022:
                return False
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
        if not any(
            line.split()[4] == "/run/workspace" and "ro" in line.split()[5].split(",")
            for line in mounts
        ):
            return False
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != 0
                or info.st_nlink != 1
                or info.st_mode & 0o022
                or info.st_size > 65536
            ):
                return False
            value = json.loads(stream.read(65537))
        if set(value) != {
            "schema_version",
            "uid",
            "environment",
            "project",
            "principal",
            "provider",
            "expires_at",
            "sources",
            "credentials",
        }:
            return False
        credential = value["credentials"].get(source.credential_env, {})
        return bool(
            value["schema_version"] == 1
            and value["uid"] == os.geteuid()
            and value["environment"] == env.get("RP_ENV")
            and value["project"] == env.get("RP_COST_PROJECT")
            and value["principal"] == env.get("RP_COST_OWNER")
            and value["provider"] in {"gcp", "aws", "azure"}
            and datetime.now(UTC) < datetime.fromisoformat(value["expires_at"])
            and hashlib.sha256(source.model_dump_json().encode()).hexdigest() in value["sources"]
            and credential.get("reference")
            and credential.get("sha256") == hashlib.sha256(raw.encode()).hexdigest()
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return False
