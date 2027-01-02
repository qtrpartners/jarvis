"""Current native permissions on every delegated read; no ambient agent authority."""

import hashlib
import json
from contextlib import contextmanager
from typing import Literal

import psycopg
from psycopg.types.json import Jsonb

from jobs.common.agents.models import (
    Binding,
    Context,
    Grant,
    Mint,
    Options,
    Policy,
    Source,
    credential,
    policy_value,
    source_path,
)
from jobs.common.agents.store import Registry
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
)
from jobs.common.studies.models import Evidence
from jobs.common.studies.service import Service as EvidenceService
from jobs.common.workspaces import archive
from jobs.common.workspaces.models import WorkspaceError


def checked(model, value):
    try:
        return model.model_validate(value)
    except (ValueError, TypeError):
        raise ProjectError("agent contract unavailable") from None


def policy_hash(value):
    return hashlib.sha256(canonical_json(policy_value(value))).hexdigest()


class Service:
    def __init__(self, projects):
        self.projects = projects
        self.config, self.env = projects.config, projects.env

    @contextmanager
    def registry(self):
        if not self.config.agent_bridge:
            raise ProjectUnavailable("agent connection unavailable")
        try:
            with Registry(self.config, self.env) as native:
                yield native
        except psycopg.Error as error:
            if error.sqlstate in {"40001", "23505"}:
                raise ProjectConflict("agent context changed") from None
            if error.sqlstate == "P0002":
                raise ProjectUnavailable("agent context unavailable") from None
            if error.sqlstate == "42501":
                raise ProjectForbidden("current human approval required") from None
            raise ProjectError("agent authority unavailable") from None
        except WorkspaceError:
            raise ProjectError("agent authority unavailable") from None

    def options(self, actor, project):
        with self.registry() as native:
            self.projects._project(native, actor, project)
            row = native.call(
                "SELECT agent_options(%s,%s,%s)",
                (self.config.hub, actor, project),
            )
            policies = []
            for item in row["policies"]:
                policy = checked(Policy, item["definition"])
                if policy_hash(policy) != item["sha256"]:
                    raise ProjectError("agent policy integrity unavailable")
                policies.append(policy)
            self.projects._project(native, actor, project)
            return Options(binding=checked(Binding, row["binding"]), policies=tuple(policies))

    def grant(self, actor, project, request):
        request = Mint.model_validate(request)
        options = self.options(actor, project)
        policy = next((p for p in options.policies if p.id == request.policy), None)
        if policy is None:
            raise ProjectUnavailable("approved synthetic agent policy unavailable")
        with self.registry() as native:
            _, user = self.projects._project(native, actor, project)
            self._evidence(actor, project, policy, user)
            self._files(native, actor, options.binding, policy)
            value = native.call(
                "SELECT agent_create(%s,%s,%s,%s)",
                (self.config.hub, actor, project, Jsonb(request.model_dump(mode="json"))),
            )
            grant = self._checked_grant(value)
            self.projects._project(native, actor, project)
            return grant

    def revoke(self, actor, project, identifier):
        from pydantic import TypeAdapter

        from jobs.common.agents.models import ID

        TypeAdapter(ID).validate_python(identifier)
        with self.registry() as native:
            self.projects._project(native, actor, project)
            native.call(
                "SELECT agent_revoke(%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier),
            )
        return {"state": "revoked", "id": identifier}

    @staticmethod
    def _checked_grant(value):
        grant = checked(Grant, value)
        if policy_hash(grant.policy) != grant.policy_sha256 or (
            grant.binding.hub,
            grant.binding.project,
            grant.binding.human,
            grant.binding.environment,
        ) != (grant.policy.hub, grant.policy.project, grant.policy.human, grant.policy.environment):
            raise ProjectError("agent policy integrity unavailable")
        return grant

    def _guard(self, native, digest, capability=None, *, enter=False):
        function = "agent_enter" if enter else "agent_current"
        grant = self._checked_grant(
            native.call(
                "SELECT " + function + "(%s,%s,%s)",
                (self.config.hub, digest, capability),
            )
        )
        _, user = self.projects._project(native, grant.binding.human, grant.binding.project)
        return grant, user

    def _evidence(self, actor, project, policy, user):
        evidence = EvidenceService(self.projects).evidence(actor, project, policy.evidence, user)
        if policy.runs:
            from jobs.common.agents.runs import require_inputs

            for approval in policy.runs:
                require_inputs(self, user, approval.request)
        return evidence

    @staticmethod
    def _files(native, actor, binding, policy):
        raw = native.payload(actor, binding.checkpoint.id)
        if hashlib.sha256(raw).hexdigest() != binding.checkpoint.version:
            raise ProjectUnavailable("agent source unavailable")
        try:
            files = archive.decode(raw, actor)
        except (ValueError, TypeError, WorkspaceError):
            raise ProjectUnavailable("agent source unavailable") from None
        if any(
            path not in files or len(files[path]) > policy.max_source_bytes for path in policy.paths
        ):
            raise ProjectUnavailable("approved source set unavailable")
        return {path: files[path] for path in policy.paths}

    def context(self, token):
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        with self.registry() as native:
            grant, user = self._guard(native, digest, "inspect.context", enter=True)
            binding, policy = grant.binding, grant.policy
            evidence = self._evidence(binding.human, binding.project, policy, user)
            files = self._files(native, binding.human, binding, policy)
            self._evidence(binding.human, binding.project, policy, user)
            current, _ = self._guard(native, digest, "inspect.context")
            return Context(grant=current, source=tuple(files), evidence=evidence)

    def source(self, token, path):
        path = source_path(path)
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        with self.registry() as native:
            grant, user = self._guard(native, digest, "inspect.source", enter=True)
            binding, policy = grant.binding, grant.policy
            self._evidence(binding.human, binding.project, policy, user)
            if path not in policy.paths:
                raise ProjectUnavailable("agent source unavailable")
            raw = native.call("SELECT agent_source(%s,%s)", (self.config.hub, digest))
            raw = bytes(raw)
            if hashlib.sha256(raw).hexdigest() != binding.checkpoint.version:
                raise ProjectUnavailable("agent source integrity unavailable")
            try:
                data = archive.decode(raw, binding.human)[path]
                if len(data) > policy.max_source_bytes:
                    raise ProjectCapacity("agent source byte bound")
                source_digest = hashlib.sha256(data).hexdigest()
                content = data.decode("utf-8")
                view: Literal["text", "notebook_source"] = "text"
                if path.lower().endswith(".ipynb"):
                    value = json.loads(content)
                    if (
                        not isinstance(value, dict)
                        or value.get("nbformat") != 4
                        or not isinstance(value.get("cells"), list)
                        or len(value["cells"]) > 1000
                    ):
                        raise ValueError
                    # Expose source only, never arbitrary outputs, attachments,
                    # notebook metadata, kernelspec, credentials or UI trust flags.
                    value = {
                        "nbformat": 4,
                        "nbformat_minor": 5,
                        "metadata": {},
                        "cells": [
                            {
                                "cell_type": cell["cell_type"],
                                "id": "source_" + str(index),
                                "source": "".join(cell["source"]),
                                "metadata": {},
                                **(
                                    {"outputs": [], "execution_count": None}
                                    if cell["cell_type"] == "code"
                                    else {}
                                ),
                            }
                            for index, cell in enumerate(value["cells"])
                            if cell["cell_type"] in {"code", "markdown", "raw"}
                        ],
                    }
                    data = canonical_json(value)
                    content, view = data.decode("utf-8"), "notebook_source"
                if len(data) > policy.max_source_bytes:
                    raise ProjectCapacity("agent source view bound")
            except (ValueError, TypeError, KeyError, WorkspaceError, UnicodeError):
                raise ProjectUnavailable("agent source unavailable") from None
            self._evidence(binding.human, binding.project, policy, user)
            self._guard(native, digest, "inspect.source")
            return Source(
                binding=binding,
                path=path,
                source_sha256=source_digest,
                view_sha256=hashlib.sha256(data).hexdigest(),
                view=view,
                content=content,
            )

    def evidence(self, token, reference):
        reference = Evidence.model_validate(reference)
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        with self.registry() as native:
            grant, user = self._guard(native, digest, "inspect.evidence", enter=True)
            if reference not in grant.policy.evidence:
                raise ProjectUnavailable("agent evidence unavailable")
            self._evidence(grant.binding.human, grant.binding.project, grant.policy, user)
            result = self.projects.object(
                grant.binding.human,
                grant.binding.project,
                reference.kind,
                reference.id,
                reference.version,
            )
            self._evidence(grant.binding.human, grant.binding.project, grant.policy, user)
            self._guard(native, digest, "inspect.evidence")
            return result
