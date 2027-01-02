"""Approved installed remote targets for read-only project discovery."""

from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from pydantic import TypeAdapter

from ctl import workspace
from ctl.startup import context
from ctl.startup.context import StartupError, Target
from ctl.startup.remote import Remote
from jobs.common.data_access.models import Name
from jobs.common.projects.models import Page, Project, Projects, Search


def check_project(value, target):
    project = Project.model_validate(value)
    if (project.id, project.environment, project.hub) != (
        target.project,
        target.environment,
        target.hub,
    ):
        raise StartupError(
            "context_mismatch",
            "Project metadata differs from the selected Hub context.",
            "Check the approved target bundle and Hub configuration.",
        )
    return project


def check_response(value, target, endpoint):
    if endpoint == "projects":
        result = Projects.model_validate(value)
        for project in result.items:
            check_project(project, target)
    else:
        check_project(value["project"], target)
    return value


@dataclass
class Selection:
    installed: bool = False
    environment: str | None = None
    project: str | None = None
    remote: Remote | None = None

    def request(self, method, endpoint):
        pieces = endpoint.split("?", 1)[0].split("/")
        if (
            method != "GET"
            or pieces[0] != "projects"
            or "#" in endpoint
            or len(endpoint) > 4096
            or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", p) for p in pieces)
        ):
            raise ValueError("project discovery is read-only")
        explicit = self.installed or self.environment is not None or self.project is not None
        if not explicit and "RP_WORKSPACE_URL" in os.environ:
            return workspace.request(method, endpoint)
        project = pieces[1:2]
        requested = project[0] if project else None
        if requested:
            TypeAdapter(Name).validate_python(requested)
        if self.project and requested and requested != self.project:
            raise StartupError(
                "context_mismatch",
                "The command project differs from the selected context.",
                "Use the same project in the command and --project selection.",
            )
        if self.remote is None:
            target = context.resolve(
                context.load(), self.environment or "dev", requested or self.project, kind="remote"
            )
            remote = Remote(target)
            remote.status()
            self.remote = remote
        elif requested and requested != self.remote.target.project:
            raise StartupError(
                "context_mismatch",
                "A project request cannot change the selected target.",
                "Run a separate command for the other project.",
            )
        try:
            return check_response(
                self.remote.request(method, endpoint), self.remote.target, endpoint
            )
        except (KeyError, TypeError, ValueError):
            raise StartupError(
                "context_mismatch",
                "The Hub returned invalid project metadata.",
                "Check the selected Hub and matching client contract.",
            ) from None

    def origin(self):
        if self.remote:
            return str(self.remote.target.origin)
        return os.environ["RP_WORKSPACE_URL"].rstrip("/")

    def mutate_record(self, endpoint, payload):
        match = re.fullmatch(
            r"projects/([A-Za-z_][A-Za-z0-9_]{0,62})/records/"
            r"(?:[0-9a-f]{32}(?:/grants)?|templates/[A-Za-z_][A-Za-z0-9_]{0,62})",
            endpoint,
        )
        if match is None:
            raise ValueError("only research-record mutations are supported")
        # Resolve/validate the selected realm before transmitting product content.
        self.request("GET", "projects/" + match[1] + "/records/options")
        if self.remote is None:
            return workspace.request("POST", endpoint, payload)
        value = self.remote.request("POST", endpoint, payload)
        return check_response(value, self.remote.target, endpoint)


def search_hubs(project, search: Search, environment=None):
    TypeAdapter(Name).validate_python(project)
    settings = context.load()
    normalized = context.ENVIRONMENTS.get(environment) if environment else None
    if environment and normalized is None:
        raise StartupError("unknown_environment", "Unknown environment.", "Use dev, stage or prod.")
    targets = sorted(
        (
            t
            for t in settings.targets
            if t.kind == "remote"
            and t.project == project
            and (normalized is None or t.environment == normalized)
        ),
        key=lambda t: t.key,
    )
    if not targets:
        raise StartupError(
            "target_unavailable",
            "No installed remote targets match this project/context.",
            "Import the approved target bundle with ctl setup.",
        )
    endpoint = (
        "projects/"
        + quote(project, safe="")
        + "?"
        + urlencode(search.model_dump(exclude_none=True))
    )

    def query(target: Target):
        result: dict[str, Any] = {
            "project": target.project,
            "environment": target.environment,
            "hub": target.hub,
            "origin": target.origin,
            "state": "unavailable",
            "actor": None,
            "page": None,
            "links": [],
            "error": None,
        }
        try:
            remote = Remote(target)
            status = remote.status()
            result["actor"] = status["username"]
            page = Page.model_validate(remote.request("GET", endpoint))
            check_project(page.project, target)
            result["page"] = page.model_dump(mode="json")
            result["state"] = "available"
            result["links"] = [
                str(target.origin)
                + "/hub/projects/"
                + quote(project, safe="")
                + "/objects/"
                + reference.kind
                + "/"
                + quote(reference.id, safe="")
                + "?"
                + urlencode({"version": reference.version})
                for reference in page.objects
            ]
        except StartupError as error:
            if error.code == "permission_denied":
                result["state"] = "denied"
            result["error"] = (
                error.code
                if error.code
                in {
                    "permission_denied",
                    "login_required",
                    "login_expired",
                    "context_mismatch",
                    "endpoint_unavailable",
                    "request_denied",
                    "capacity_unavailable",
                }
                else "unavailable"
            )
        except Exception:
            result["error"] = "unavailable"
        return result

    with ThreadPoolExecutor(max_workers=min(4, len(targets))) as pool:
        results = list(pool.map(query, targets))
    return {
        "schema_version": 1,
        "complete": all(r["state"] == "available" for r in results),
        "results": results,
    }
