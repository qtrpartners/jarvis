"""Small, owner-approved collaboration identities and bounded notebook sources."""

from __future__ import annotations

import json

import nbformat
from pydantic import Field

from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.models import Model, Name
from jobs.common.workspaces.models import WorkspaceError

MAX_BYTES = 4_000_000


class Document(Model):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    hub: Name
    owner: Name
    uid: int = Field(ge=100001, le=2000000000)
    policy_id: Name
    filename: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}\.ipynb$")
    epoch: int = Field(default=1, ge=1)

    @property
    def username(self) -> str:
        return "rtc_" + self.id


def notebook(raw: bytes) -> bytes:
    if not raw or len(raw) > MAX_BYTES:
        raise WorkspaceError("collaboration source exceeds its byte limit")
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or value.get("nbformat") != 4 or len(value["cells"]) > 1000:
            raise ValueError
        nbformat.validate(value, version=4)
        # A shared editor has no execution authority. Preserve only source and
        # metadata; private execution produces its own outputs and provenance.
        for cell in value["cells"]:
            if isinstance(cell["source"], list):
                cell["source"] = "".join(cell["source"])
            # Jupyter injects this local UI/notary flag on reads and removes it
            # on saves. It is neither portable source nor retained provenance.
            cell["metadata"].pop("trusted", None)
            if cell["cell_type"] == "code":
                cell["outputs"] = []
                cell["execution_count"] = None
        body = canonical_json(value)
        if len(body) > MAX_BYTES:
            raise ValueError
        return body
    except (ValueError, TypeError, KeyError, nbformat.ValidationError):
        raise WorkspaceError("invalid collaboration notebook source") from None
