"""Published OpenAPI contract generated from the actual response models."""

from __future__ import annotations

import json
from typing import Any

from jobs.common.projects.models import (
    DashboardHandoff,
    ObjectPage,
    Page,
    Projects,
    WorkspaceHandoff,
)


def contract() -> dict[str, Any]:
    components = {}
    for model in (Projects, Page, ObjectPage, WorkspaceHandoff, DashboardHandoff):
        schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
        components.update(schema.pop("$defs", {}))
        components[model.__name__] = schema

    def response(name):
        return {
            "description": "Current authorized metadata; no data-read or execution capability",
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
    return {
        "openapi": "3.1.0",
        "info": {"title": "Jarvis project discovery", "version": "1.5.0"},
        "paths": paths,
        "components": {
            "schemas": components,
            "securitySchemes": {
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
