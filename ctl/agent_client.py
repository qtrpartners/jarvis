"""Private delegated credentials and one fixed, origin-bound agent transport."""

import hashlib
import json
import os
import stat
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

import httpx
from pydantic import field_validator, model_validator

from ctl.workspace import private_trace
from jobs.common.agents.action_models import AgentActionPrepare, AgentActionReceipt
from jobs.common.agents.models import Binding, Connection, Context, Mint, Policy, Source, credential
from jobs.common.data_access.models import Model
from jobs.common.private_files import assert_private
from jobs.common.projects.models import ObjectPage


class Intent(Model):
    """Prepared human issuance intent; its token is never sent to the human API."""

    schema_version: Literal[1] = 1
    origin: str
    token: str
    binding: Binding
    policy: Policy
    request: Mint

    @field_validator("origin")
    @classmethod
    def origin_valid(cls, value):
        return Connection.origin_valid(value)

    @field_validator("token")
    @classmethod
    def token_valid(cls, value):
        return credential(value)

    @model_validator(mode="after")
    def request_matches(self):
        import hashlib

        if (
            self.request.id != self.token.split(".")[1]
            or self.request.token_sha256 != hashlib.sha256(self.token.encode()).hexdigest()
            or self.request.binding_version != self.binding.version
            or self.request.policy != self.policy.id
        ):
            raise ValueError("agent issuance intent differs from its credential")
        return self


def private_directory(path, stack):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor, flags)
    stack.callback(os.close, directory)
    for part in path.parts[1:-1]:
        directory = os.open(part, flags, dir_fd=directory)
        stack.callback(os.close, directory)
    info = os.fstat(directory)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("use an owned private agent credential directory")
    return directory


def read_private(path, limit=128000):
    path = Path(path).expanduser().absolute()
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError("use a private regular agent credential file")
    assert_private(path)
    with ExitStack() as stack:
        if os.name == "posix":
            directory = private_directory(path, stack)
            descriptor = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            stream = stack.enter_context(os.fdopen(descriptor, "rb"))
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077
            ):
                raise ValueError("use an owned private regular agent credential file")
        else:
            stream = stack.enter_context(path.open("rb"))
            assert_private(path)
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("agent credential file exceeds its bound")
    return raw


def load(path, model=Connection):
    raw = read_private(path)
    try:
        return model.model_validate_json(raw)
    except (ValueError, TypeError):
        raise ValueError("invalid private agent credential file") from None


class Client:
    def __init__(self, path):
        self.path = Path(path)
        self.connection = load(self.path)

    def request(self, action, params=None):
        connection = load(self.path)
        if connection != self.connection:
            raise ValueError("agent credential changed; reconnect explicitly")
        if action not in {"context", "source", "evidence", "propose", "perform", "receipt"}:
            raise ValueError("unsupported agent operation")
        url = connection.origin + "/hub/api/agent/v1/" + action
        limit = 35 if action == "perform" else 10
        started = time.monotonic()
        try:
            with (
                httpx.Client(timeout=limit, trust_env=False, follow_redirects=False) as client,
                client.stream(
                    "GET" if action == "context" else "POST",
                    url,
                    headers={
                        "Authorization": "Bearer " + connection.token,
                        "Accept-Encoding": "identity",
                    },
                    json=params if action != "context" else None,
                    extensions={"trace": private_trace},
                ) as response,
            ):
                if response.status_code != 200:
                    raise ValueError("agent access denied, stale, bounded or unavailable")
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("unsupported agent response encoding")
                raw = bytearray()
                for chunk in response.iter_raw():
                    raw.extend(chunk)
                    if len(raw) > 512000 or time.monotonic() - started > limit + 5:
                        raise ValueError("agent response exceeds its bound")
            result = json.loads(raw)
            value: Context | Source | ObjectPage | AgentActionReceipt
            if action == "context":
                value = Context.model_validate(result)
                if (
                    value.grant.id != connection.grant.id
                    or value.grant.policy_sha256 != connection.grant.policy_sha256
                    or value.grant.binding != connection.grant.binding
                ):
                    raise ValueError
            elif action == "source":
                value = Source.model_validate(result)
                if (
                    value.binding != connection.grant.binding
                    or value.path != params["path"]
                    or hashlib.sha256(value.content.encode()).hexdigest() != value.view_sha256
                ):
                    raise ValueError
            elif action in {"propose", "perform", "receipt"}:
                value = AgentActionReceipt.model_validate(result)
                if value.id != params["id"] or value.grant != connection.grant.id:
                    raise ValueError
            else:
                value = ObjectPage.model_validate(result)
                binding = connection.grant.binding
                if (value.project.id, value.project.hub, value.project.environment) != (
                    binding.project,
                    binding.hub,
                    binding.environment,
                ):
                    raise ValueError
                if (value.object.kind, value.object.id, value.object.version) != (
                    params["kind"],
                    params["id"],
                    params["version"],
                ):
                    raise ValueError
            return value.model_dump(mode="json")
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            raise ValueError("agent context denied, stale, bounded or unavailable") from None

    def context(self):
        return self.request("context")

    def source(self, path):
        from jobs.common.agents.models import source_path

        return self.request("source", {"path": source_path(path)})

    def evidence(self, reference):
        return self.request("evidence", reference.model_dump(mode="json"))

    def propose(self, request):
        request = AgentActionPrepare.model_validate(request)
        if request.binding_version != self.connection.grant.binding.version:
            raise ValueError("source proposal belongs to another connection")
        return self.request("propose", request.model_dump(mode="json"))

    def perform(self, identifier):
        from jobs.common.agents.action_models import AgentActionID

        return self.request("perform", AgentActionID(id=identifier).model_dump(mode="json"))

    def receipt(self, identifier):
        from jobs.common.agents.action_models import AgentActionID

        return self.request("receipt", AgentActionID(id=identifier).model_dump(mode="json"))
