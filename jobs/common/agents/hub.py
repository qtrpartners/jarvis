"""Human-controlled delegation and isolated stateless agent bearer routes."""

import json
from typing import Any

import psycopg
from jupyterhub.scopes import needs_scope
from tornado import web

from jobs.common.agents.models import AgentSourceRequest, Mint, credential
from jobs.common.data_access.models import Model
from jobs.common.projects.hub import PrivateProjectLog, ProjectAPI, private_headers
from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectUnavailable,
)
from jobs.common.studies.hub import actor
from jobs.common.studies.hub import body as json_body
from jobs.common.studies.models import Evidence
from jobs.common.workspaces.execution import run
from jobs.common.workspaces.models import WorkspaceError

AGENTS: Any = None


def configure(service):
    global AGENTS
    AGENTS = service


def service():
    if AGENTS is None:
        raise web.HTTPError(503, "Agent connection unavailable")
    return AGENTS


async def operation(function, *args):
    try:
        return await run(function, *args)
    except (ProjectUnavailable, ValueError, TypeError):
        raise web.HTTPError(404, "Agent context unavailable") from None
    except ProjectConflict:
        raise web.HTTPError(409, "Agent context changed") from None
    except ProjectCapacity:
        raise web.HTTPError(429, "Agent capacity exhausted") from None
    except (ProjectError, WorkspaceError, psycopg.Error):
        raise web.HTTPError(503, "Agent authority unavailable") from None


class HumanAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, project, identifier=None, action=None):
        if action != "options" or identifier is not None:
            raise web.HTTPError(405)
        value = await operation(service().options, actor(self), project)
        self.finish(value.model_dump(mode="json"))

    @needs_scope("servers", post_filter=True)
    async def post(self, project, identifier=None, action=None):
        person = actor(self)
        if action == "revoke" and identifier:
            if json_body(self, Empty).model_dump() != {}:
                raise web.HTTPError(400)
            result = await operation(service().revoke, person, project, identifier)
        elif action is None and identifier:
            request = json_body(self, Mint)
            if request.id != identifier:
                raise web.HTTPError(400)
            value = await operation(service().grant, person, project, request)
            result = value.model_dump(mode="json")
            self.set_status(201)
        else:
            raise web.HTTPError(405)
        self.finish(result)


class Empty(Model):
    pass


class AgentAPI(PrivateProjectLog, web.RequestHandler):
    """An agent credential has no Hub user, cookie, server or administrative scope."""

    def set_default_headers(self):
        private_headers(self)
        self.set_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.set_header("Content-Type", "application/json; charset=UTF-8")

    def write_error(self, status_code, **kwargs):
        self.finish(json.dumps({"error": "agent_request_unavailable", "status": status_code}))

    def token(self):
        authorization = self.request.headers.get("Authorization", "")
        try:
            if not authorization.startswith("Bearer "):
                raise ValueError
            token = credential(authorization[7:])
        except ValueError:
            raise web.HTTPError(401, "Agent credential required") from None
        return token

    def check_xsrf_cookie(self):
        # This endpoint accepts no Hub cookie/session authority. A syntactically
        # valid bearer still needs current native grant authority in the worker.
        self.token()

    async def get(self, action):
        if action != "context":
            raise web.HTTPError(405)
        await self.read_action(action)

    async def post(self, action):
        if action not in {"source", "evidence"}:
            raise web.HTTPError(405)
        await self.read_action(action)

    async def read_action(self, action):
        token, native = self.token(), service()
        if self.request.query_arguments:
            raise web.HTTPError(400, "Invalid agent arguments")
        if action == "context":
            result = await operation(native.context, token)
        elif action == "source":
            request = json_body(self, AgentSourceRequest)
            result = await operation(native.source, token, request.path)
        else:
            try:
                reference = json_body(self, Evidence)
            except ValueError:
                raise web.HTTPError(400, "Invalid exact evidence") from None
            result = await operation(native.evidence, token, reference)
        raw = result.model_dump_json().encode()
        if len(raw) > 512000:
            raise web.HTTPError(413, "Agent reply exceeds its bound")
        self.finish(raw)


def routes():
    project = r"(?P<project>[A-Za-z_][A-Za-z0-9_]{0,62})"
    identifier = r"(?P<identifier>[0-9a-f]{32})"
    return [
        ("/api/projects/" + project + r"/agents/(?P<action>options)", HumanAPI),
        ("/api/projects/" + project + "/agents/grants/" + identifier, HumanAPI),
        (
            "/api/projects/" + project + "/agents/grants/" + identifier + r"/(?P<action>revoke)",
            HumanAPI,
        ),
        (r"/api/agent/v1/(?P<action>context|source|evidence)", AgentAPI),
    ]
