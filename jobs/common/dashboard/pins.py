"""Exact native deployment pins and immutable per-session run-mode URL prefixes."""

import re
from urllib.parse import urlencode

from pydantic import Field

from jobs.common.data_access.models import Model
from jobs.common.research.models import Digest


class ReleasePin(Model):
    release: str = Field(pattern=r"^[0-9a-f]{32}$")
    generation: int = Field(ge=1, le=9007199254740991)
    sha256: Digest

    def query(self):
        return urlencode(self.model_dump())


def session_prefix(identifier):
    if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier):
        raise ValueError("dashboard session unavailable")
    return "/dashboard/sessions/" + identifier


def runtime_relative(path, identifier):
    """A versioned request must match this backend before any proxying."""
    prefix = session_prefix(identifier)
    if path.startswith("/dashboard/sessions/"):
        if not path.startswith(prefix + "/"):
            raise ValueError("dashboard session changed")
        return "/dashboard/" + path[len(prefix) + 1 :]
    return path
