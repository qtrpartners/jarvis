"""Read only the trusted controller's exact current viewer/release descriptor."""

import json
import os
import re
from pathlib import Path

from jobs.common.dashboard.models import Release
from jobs.common.workspaces.models import WorkspaceError

DESCRIPTOR = Path("/run/workspace/dashboard.json")
SOURCE = Path("/run/dashboard-source")


def settings():
    info = DESCRIPTOR.lstat()
    if (
        DESCRIPTOR.is_symlink()
        or info.st_uid != 0
        or info.st_mode & 0o222
        or info.st_size > 10_000_000
        or os.environ.get("RP_DASHBOARD_MANAGED") != "1"
    ):
        raise WorkspaceError("dashboard descriptor is unavailable or unsafe")
    body = json.loads(DESCRIPTOR.read_bytes())
    release = Release.model_validate(body["release"])
    claims = body["claims"]
    binding = body["binding"]
    if (
        body["account"] != os.environ.get("JUPYTERHUB_USER")
        or body["account"] != claims["username"]
        or claims.get("kind") != "dashboard"
        or claims["uid"] != os.getuid()
        or binding["app"] != release.app
        or not re.fullmatch(r"[0-9a-f]{32}", binding["release"])
        or not re.fullmatch(r"[0-9a-f]{32}", claims["session_id"])
        or type(binding["version"]) is not int
        or binding["version"] < 1
    ):
        raise WorkspaceError("dashboard viewer or release binding differs from the controller")
    return body, claims, release
