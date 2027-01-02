"""Published OpenAPI contract generated from the actual response models."""

from __future__ import annotations

import json
from typing import Any

from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionID,
    AgentActionObservation,
    AgentActionPrepare,
    AgentActionReceipt,
    AgentActionReconcile,
    AgentActionView,
    AgentKernelReconcile,
    AgentRepositoryReconcile,
    AgentRunReconcile,
)
from jobs.common.agents.models import (
    AgentContext,
    AgentGrant,
    AgentMint,
    AgentOptions,
    AgentSource,
    AgentSourceRequest,
)
from jobs.common.projects.models import (
    DashboardHandoff,
    ObjectPage,
    Page,
    Projects,
    WorkspaceHandoff,
)
from jobs.common.studies.models import (
    Access,
    History,
    Options,
    Receipt,
    Record,
    Records,
    Save,
    Sharing,
    TemplateChange,
    TemplatePage,
    TemplateReceipt,
)


def contract() -> dict[str, Any]:
    components: dict[str, Any] = {}
    for model in (
        Projects,
        Page,
        ObjectPage,
        WorkspaceHandoff,
        DashboardHandoff,
        Access,
        History,
        Options,
        Receipt,
        Record,
        Records,
        Save,
        Sharing,
        TemplateChange,
        TemplatePage,
        TemplateReceipt,
        AgentContext,
        AgentGrant,
        AgentMint,
        AgentOptions,
        AgentSource,
        AgentSourceRequest,
        AgentActionApproval,
        AgentActionID,
        AgentActionPrepare,
        AgentActionReceipt,
        AgentActionView,
        AgentActionObservation,
        AgentActionReconcile,
        AgentKernelReconcile,
        AgentRunReconcile,
        AgentRepositoryReconcile,
    ):
        schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
        for name, definition in schema.pop("$defs", {}).items():
            if name in components and components[name] != definition:
                raise ValueError("conflicting published schema: " + name)
            components[name] = definition
        if model.__name__ in components and components[model.__name__] != schema:
            raise ValueError("conflicting published schema: " + model.__name__)
        components[model.__name__] = schema

    def response(name):
        return {
            "description": (
                "Exact approved synthetic source or retained human proposal"
                if name in {"AgentSource", "AgentActionView"}
                else "Current authorized metadata; no data-read or execution capability"
            ),
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/" + name}}},
        }

    def parameter(name, where, schema, required=True):
        return {"name": name, "in": where, "required": required, "schema": schema}

    project = parameter(
        "project", "path", {"type": "string", "pattern": "^[A-Za-z_][A-Za-z0-9_]{0,62}$"}
    )
    search = [
        parameter("q", "query", {"type": "string", "maxLength": 200}, False),
        parameter("limit", "query", {"type": "integer", "minimum": 1, "maximum": 100}, False),
        parameter(
            "kind",
            "query",
            {
                "type": "string",
                "enum": [
                    "dataset",
                    "checkpoint",
                    "workspace",
                    "run",
                    "report",
                    "dashboard",
                    "document",
                    "repository",
                    "study",
                ],
            },
            False,
        ),
    ]
    paths: dict[str, Any] = {}
    for path, name, parameters in [
        ("/hub/api/projects", "Projects", []),
        ("/hub/api/projects/{project}", "Page", [project, *search]),
        (
            "/hub/api/projects/{project}/objects/{kind}/{identifier}",
            "ObjectPage",
            [
                project,
                parameter(
                    "kind",
                    "path",
                    {
                        "type": "string",
                        "enum": [
                            "dataset",
                            "checkpoint",
                            "run",
                            "report",
                            "workspace",
                            "dashboard",
                            "document",
                            "repository",
                            "study",
                        ],
                    },
                ),
                parameter("identifier", "path", {"type": "string", "maxLength": 128}),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
        ),
    ]:
        paths[path] = {
            "get": {
                "parameters": parameters,
                "security": [{"hubToken": []}, {"hubCookie": []}, {"hubHostCookie": []}],
                "responses": {
                    "200": response(name),
                    **{
                        str(code): {"description": description}
                        for code, description in [
                            (400, "Invalid bounded request"),
                            (403, "Authentication/scope denied"),
                            (404, "Project or exact reference unavailable"),
                            (429, "Bounded discovery capacity exceeded"),
                            (503, "Registry unavailable; no stale fallback"),
                        ]
                    },
                },
            }
        }
    binary = "/hub/api/projects/{project}/reports/{identifier}/{format}"
    paths[binary] = {
        "get": {
            "parameters": [
                project,
                parameter("identifier", "path", {"type": "string", "pattern": "^[0-9a-f]{32}$"}),
                parameter("format", "path", {"type": "string", "enum": ["html", "pdf"]}),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
            "security": [{"hubToken": []}, {"hubCookie": []}, {"hubHostCookie": []}],
            "responses": {
                **{
                    code: value
                    for code, value in paths["/hub/api/projects"]["get"]["responses"].items()
                    if code != "200"
                },
                "200": {
                    "description": "Exact verified reviewed report; private sandboxed response",
                    "content": {
                        media: {"schema": {"type": "string", "format": "binary"}}
                        for media in ("text/html", "application/pdf")
                    },
                },
            },
        }
    }
    paths["/hub/api/projects/{project}/workspaces/{username}/open"] = {
        "get": {
            "parameters": [
                project,
                parameter(
                    "username", "path", {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,62}$"}
                ),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
            "security": [{"hubToken": []}, {"hubCookie": []}, {"hubHostCookie": []}],
            "responses": {
                **{
                    code: value
                    for code, value in paths["/hub/api/projects"]["get"]["responses"].items()
                    if code != "200"
                },
                "200": response("WorkspaceHandoff"),
                "409": {"description": "Native workspace state requires refresh/reconciliation"},
            },
        }
    }
    paths["/hub/api/projects/{project}/dashboards/{release}/open"] = {
        "get": {
            "parameters": [
                project,
                parameter("release", "path", {"type": "string", "pattern": "^[0-9a-f]{32}$"}),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
            "security": [{"hubToken": []}, {"hubCookie": []}, {"hubHostCookie": []}],
            "responses": {
                **{
                    code: value
                    for code, value in paths["/hub/api/projects"]["get"]["responses"].items()
                    if code != "200"
                },
                "200": response("DashboardHandoff"),
            },
        }
    }
    paths["/hub/api/projects/{project}/documents/{snapshot}/source"] = {
        "get": {
            "parameters": [
                project,
                parameter("snapshot", "path", {"type": "string", "pattern": "^[0-9a-f]{32}$"}),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
            "security": [{"hubToken": []}, {"hubCookie": []}, {"hubHostCookie": []}],
            "responses": {
                **{
                    code: value
                    for code, value in paths["/hub/api/projects"]["get"]["responses"].items()
                    if code != "200"
                },
                "200": {
                    "description": "Exact sanitized shared notebook source; inert private text",
                    "content": {"text/plain": {"schema": {"type": "string"}}},
                },
            },
        }
    }
    study_prefix = "/hub/api/projects/{project}/records"
    identifier = parameter("identifier", "path", {"type": "string", "pattern": "^[0-9a-f]{32}$"})
    errors = {
        code: value
        for code, value in paths["/hub/api/projects"]["get"]["responses"].items()
        if code != "200"
    } | {"409": {"description": "Observed revision/edit token or operation changed"}}
    security: list[dict[str, list[str]]] = [
        {"hubToken": []},
        {"hubCookie": []},
        {"hubHostCookie": []},
    ]
    for path, model_name, params in [
        (study_prefix, "Records", [project, *search[:2]]),
        (study_prefix + "/options", "Options", [project]),
        (
            study_prefix + "/{identifier}",
            "Record",
            [
                project,
                identifier,
                parameter(
                    "version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}, False
                ),
            ],
        ),
        (
            study_prefix + "/{identifier}/revisions/{revision}",
            "Record",
            [
                project,
                identifier,
                parameter("revision", "path", {"type": "integer", "minimum": 1}),
                parameter("version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}),
            ],
        ),
        (
            study_prefix + "/{identifier}/history",
            "History",
            [
                project,
                identifier,
                parameter("before", "query", {"type": "integer", "minimum": 1}, False),
                parameter(
                    "limit", "query", {"type": "integer", "minimum": 1, "maximum": 50}, False
                ),
            ],
        ),
        (study_prefix + "/{identifier}/grants", "Sharing", [project, identifier]),
        (
            study_prefix + "/templates/{family}",
            "TemplatePage",
            [
                project,
                parameter("family", "path", {"type": "string", "maxLength": 63}),
                parameter("revision", "query", {"type": "integer", "minimum": 1}, False),
                parameter(
                    "version", "query", {"type": "string", "pattern": "^[0-9a-f]{64}$"}, False
                ),
            ],
        ),
    ]:
        paths[path] = {
            "get": {
                "parameters": params,
                "security": security,
                "description": (
                    "Current own read:users scope and native project/record/evidence authority"
                ),
                "responses": {"200": response(model_name), **errors},
            }
        }
    for path, request_model, reply in [
        (study_prefix + "/{identifier}", "Save", "Receipt"),
        (study_prefix + "/{identifier}/grants", "Access", "Receipt"),
        (study_prefix + "/templates/{family}", "TemplateChange", "TemplateReceipt"),
    ]:
        paths[path]["post"] = {
            "parameters": [p for p in paths[path]["get"]["parameters"] if p["in"] == "path"],
            "security": security,
            "description": (
                "Own servers scope plus current native edit/owner authority; XSRF for cookies"
            ),
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/" + request_model}
                    }
                },
            },
            "responses": {
                "200": response(reply),
                **errors,
                "413": {"description": "Bounded product-content payload exceeded"},
            },
        }
    agent_root = "/hub/api/projects/{project}/agents"
    human_security: list[dict[str, list[str]]] = [
        {"hubToken": []},
        {"hubCookie": []},
        {"hubHostCookie": []},
    ]
    agent_errors = {
        str(code): {"description": description}
        for code, description in (
            (400, "Invalid bounded request"),
            (401, "Delegated bearer required"),
            (403, "Current human scope/XSRF denied"),
            (404, "Current exact agent context unavailable"),
            (409, "Binding or issuance operation changed"),
            (413, "Bounded payload/reply exceeded"),
            (429, "Approved grant/call bound exhausted"),
            (503, "Native authority unavailable"),
        )
    }
    grant_id = parameter("identifier", "path", {"type": "string", "pattern": "^[0-9a-f]{32}$"})
    paths[agent_root + "/options"] = {
        "get": {
            "parameters": [project],
            "security": human_security,
            "responses": {"200": response("AgentOptions"), **agent_errors},
        }
    }
    paths[agent_root + "/grants/{identifier}"] = {
        "post": {
            "parameters": [project, grant_id],
            "security": human_security,
            "description": "Current individual servers scope/XSRF; "
            "register a client-generated token hash.",
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "$ref": "#/components/schemas/AgentMint",
                        }
                    }
                },
            },
            "responses": {"201": response("AgentGrant"), **agent_errors},
        }
    }
    paths[agent_root + "/grants/{identifier}/revoke"] = {
        "post": {
            "parameters": [project, grant_id],
            "security": human_security,
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "additionalProperties": False,
                            "maxProperties": 0,
                        }
                    }
                },
            },
            "responses": {
                "200": {"description": "Own grant revoked; no token renewal."},
                **agent_errors,
            },
        }
    }
    for suffix, method, model_name, body_name in (
        ("context", "get", "AgentContext", None),
        ("source", "post", "AgentSource", "AgentSourceRequest"),
        ("evidence", "post", "ObjectPage", "Evidence"),
        ("propose", "post", "AgentActionReceipt", "AgentActionPrepare"),
        ("perform", "post", "AgentActionReceipt", "AgentActionID"),
        ("receipt", "post", "AgentActionReceipt", "AgentActionID"),
    ):
        endpoint: dict[str, Any] = {
            "security": [{"agentBearer": []}],
            "description": "Delegated capability with current native authority; "
            "source effects require exact prior human approval. "
            "No Hub cookie fallback. "
            "Source/evidence arguments use JSON bodies to keep them out of URL logs.",
            "responses": {"200": response(model_name), **agent_errors},
        }
        if body_name:
            endpoint["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/" + body_name},
                    }
                },
            }
        paths["/hub/api/agent/v1/" + suffix] = {method: endpoint}
    human_action = agent_root + "/actions/{identifier}"
    paths[human_action] = {
        "get": {
            "parameters": [project, grant_id],
            "security": human_security,
            "description": "Current human's exact retained proposal and operation receipt.",
            "responses": {"200": response("AgentActionView"), **agent_errors},
        }
    }
    paths[human_action + "/observe"] = {
        "get": {
            "parameters": [project, grant_id],
            "security": human_security,
            "description": "Human servers scope; fenced observation of an unresolved stopped home.",
            "responses": {"200": response("AgentActionObservation"), **agent_errors},
        }
    }
    for action, body_name in (
        ("approve", "AgentActionApproval"),
        ("reject", "AgentActionApproval"),
        ("reconcile", "AgentActionReconcile"),
        ("resolve-kernel", "AgentKernelReconcile"),
        ("resolve-run", "AgentRunReconcile"),
        ("resolve-repository", "AgentRepositoryReconcile"),
    ):
        paths[human_action + "/" + action] = {
            "post": {
                "parameters": [project, grant_id],
                "security": human_security,
                "description": "Human servers scope/XSRF, current native rights and exact digest. "
                "Reconciliation retains observed state and never replays an edit.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/" + body_name}
                        }
                    },
                },
                "responses": {"200": response("AgentActionReceipt"), **agent_errors},
            }
        }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Jarvis projects, research records and agent capabilities",
            "version": "1.11.0",
        },
        "paths": paths,
        "components": {
            "schemas": components,
            "securitySchemes": {
                "agentBearer": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "Private expiring jarvis-agent-v1 credential. "
                    "No Hub user-token authority.",
                },
                "hubToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "Authorization",
                    "description": "Existing individual Hub token, sent as token TOKEN",
                },
                "hubCookie": {"type": "apiKey", "in": "cookie", "name": "jupyterhub-hub-login"},
                "hubHostCookie": {
                    "type": "apiKey",
                    "in": "cookie",
                    "name": "__Host-jupyterhub-hub-login",
                },
            },
        },
    }


if __name__ == "__main__":
    print(json.dumps(contract(), indent=2, sort_keys=True))
