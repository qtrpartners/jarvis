"""Read-only authenticated Hub pages/API with bounded off-loop native operations."""

from __future__ import annotations

import html
import secrets
import threading
from typing import Any, cast
from urllib.parse import quote, urlencode

from jupyterhub.apihandlers.base import APIHandler
from jupyterhub.handlers.base import BaseHandler
from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from pydantic import ValidationError
from tornado import web
from tornado.httputil import HTTPServerRequest

from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
    Search,
)
from jobs.common.projects.service import Service, json_value
from jobs.common.workspaces import execution, work_limits

PROJECTS: Service | None = None
GATE = threading.BoundedSemaphore(8)
POOL: execution.Workers | None = None
POOL_LOCK = threading.Lock()
CLOSED = False


def configure(service: Service):
    global PROJECTS, POOL, CLOSED
    if POOL is not None:
        if POOL.snapshot()["admitted"]:
            raise ProjectError("Project workers must drain before reconfiguration")
        POOL.close()
        POOL = None
    CLOSED = False
    PROJECTS = service


def close():
    global CLOSED
    with POOL_LOCK:
        CLOSED = True
        if POOL is not None:
            POOL.close()


def actor(handler):
    current = handler.current_user
    if not isinstance(current, User) or not has_scope(
        f"read:users!user={current.name}", handler.parsed_scopes, db=handler.db
    ):
        raise web.HTTPError(403)
    return current.name


async def read(operation, *args):
    global POOL
    # Every HTTP caller passes actor(handler), a maintained Hub identity, first.
    # Internal helpers without an actor share a finite system principal.
    principal = args[0] if args and isinstance(args[0], str) else "@system"
    module = getattr(operation, "__module__", "") or ""
    kind = "records" if module.startswith("jobs.common.studies") else "projects"
    request = args[-1] if args else None
    cleanup = (
        getattr(request, "action", None) == "grant" and getattr(request, "mode", None) == "revoke"
    ) or (
        getattr(request, "action", None) == "visibility"
        and getattr(request, "visibility", None) == "private"
    )
    pool = gate = None
    with POOL_LOCK:
        if CLOSED:
            raise web.HTTPError(503, "Project admission closed")
        if not cleanup:
            if POOL is None:
                POOL = execution.Workers(
                    8, 30, "projects", quotas=work_limits.Quotas(2, 8, 8, 20), principal_workers=2
                )
            pool, gate = POOL, GATE
    if gate is not None and not gate.acquire(blocking=False):
        raise web.HTTPError(429, "Project discovery capacity is busy")
    released = False

    def release():
        nonlocal released
        with POOL_LOCK:
            if not released:
                released = True
                if gate is not None:
                    gate.release()

    try:
        if cleanup:
            with work_limits.scope(principal, kind, lane="control"):
                return await execution.run(operation, *args)
        assert pool is not None
        return await pool.run(
            operation,
            *args,
            identity=work_limits.Identity(work_limits.PROJECT, work_limits.HUB, principal, kind),
            _on_released=release,
        )
    except (work_limits.Limited, execution.Busy):
        release()
        raise web.HTTPError(429, "Project discovery capacity is busy") from None
    except execution.Unavailable:
        raise web.HTTPError(503, "Project registry unavailable") from None
    except (ValidationError, ValueError):
        raise web.HTTPError(400, "Invalid project request") from None
    except ProjectUnavailable:
        raise web.HTTPError(404, "Project or reference unavailable") from None
    except ProjectCapacity:
        raise web.HTTPError(429, "Approved research capacity is full") from None
    except ProjectForbidden:
        raise web.HTTPError(403, "This operation is unavailable in this context") from None
    except ProjectConflict:
        raise web.HTTPError(409, "The resource changed; refresh before retrying") from None
    except ProjectError:
        raise web.HTTPError(503, "Project registry unavailable") from None


def service():
    if PROJECTS is None:
        raise web.HTTPError(503, "Project registry unavailable")
    return PROJECTS


def search(handler):
    try:
        return Search(
            q=handler.get_query_argument("q", ""),
            limit=int(handler.get_query_argument("limit", "50")),
            kind=handler.get_query_argument("kind", None) or None,
        )
    except (ValidationError, ValueError):
        raise web.HTTPError(400, "Invalid project search") from None


def location(project, reference=None):
    url = "/hub/projects/" + quote(project.id, safe="")
    if reference is not None:
        url += "/objects/" + reference.kind + "/" + quote(reference.id, safe="")
        url += "?" + urlencode({"version": reference.version})
    return url


def report_location(project, reference, format):
    return (
        "/hub/projects/"
        + quote(project.id, safe="")
        + "/reports/"
        + quote(reference.id, safe="")
        + "/"
        + format
        + "?"
        + urlencode({"version": reference.version})
    )


def workspace_location(project, reference):
    return (
        "/hub/projects/"
        + quote(project.id, safe="")
        + "/workspaces/"
        + quote(reference.id, safe="")
        + "/open?"
        + urlencode({"version": reference.version})
    )


def dashboard_location(project, reference):
    return (
        "/hub/projects/"
        + quote(project.id, safe="")
        + "/dashboards/"
        + quote(reference.id, safe="")
        + "/open?"
        + urlencode({"version": reference.version})
    )


def document_location(project, reference):
    return (
        "/hub/projects/"
        + quote(project.id, safe="")
        + "/documents/"
        + quote(reference.id, safe="")
        + "/source?"
        + urlencode({"version": reference.version})
    )


def page_html(value, nonce, query="", kind=None, records=False):
    escape = html.escape
    body = '<header><a href="/hub/projects">Jarvis projects</a></header>'
    if hasattr(value, "items"):
        body += "<h1>Your projects</h1><main>"
        for project in value.items:
            body += (
                '<article><span class="tag">'
                + escape(project.environment)
                + '</span><h2><a href="'
                + escape(location(project), quote=True)
                + '">'
                + escape(project.title)
                + "</a></h2><p>"
                + escape(project.description)
                + "</p></article>"
            )
        if not value.items:
            body += "<p>No projects are available in this Hub context.</p>"
    else:
        project = value.project
        body += (
            '<span class="tag">'
            + escape(project.environment)
            + "</span><h1>"
            + escape(project.title)
            + "</h1><p>"
            + escape(project.description)
            + "</p><p>Team: "
            + escape(project.team)
            + " · Owner: "
            + escape(project.owner)
            + " · Registry version: "
            + str(project.version)
            + "</p>"
        )
        if project.repository:
            body += "<p>Repository: " + escape(project.repository) + "</p>"
        body += "<main>"
        if records:
            body += (
                '<p><a href="'
                + escape(location(project), quote=True)
                + '/records">Research records</a></p>'
            )
        if hasattr(value, "objects"):
            body += (
                '<form method="get" action="'
                + escape(location(project), quote=True)
                + '"><label for="q">Find datasets, workspaces, checkpoints, runs, reports'
                + ", dashboards, documents or source commits</label>"
                + '<div><input id="q" name="q" maxlength="200" value="'
                + escape(query, quote=True)
                + '"><label for="kind">Type</label><select id="kind" name="kind">'
                + "".join(
                    '<option value="'
                    + name
                    + ('" selected>' if kind == name else '">')
                    + (name or "All")
                    + "</option>"
                    for name in (
                        "",
                        "dataset",
                        "checkpoint",
                        "workspace",
                        "run",
                        "report",
                        "dashboard",
                        "document",
                        "repository",
                        "study",
                    )
                    if name != "study" or records
                )
                + '</select><button type="submit">Search</button></div></form>'
            )
            for reference in value.objects:
                body += (
                    '<article><span class="tag">'
                    + escape(reference.kind)
                    + '</span><h2><a href="'
                    + escape(location(project, reference), quote=True)
                    + '">'
                    + escape(reference.title)
                    + "</a></h2><p>"
                    + escape(reference.description)
                    + "</p><small>"
                    + escape(reference.state)
                    + " · Version "
                    + escape(reference.version[:12])
                    + "</small></article>"
                )
            if not value.objects:
                body += "<p>No available references match this search.</p>"
            if value.truncated:
                body += "<p>Showing a bounded result set; refine your search.</p>"
        else:
            reference = value.object
            body += (
                "<article><h2>"
                + escape(reference.title)
                + "</h2><p>"
                + escape(reference.description)
                + "</p><dl><dt>Kind</dt><dd>"
                + escape(reference.kind)
                + "</dd><dt>Identity</dt><dd>"
                + escape(reference.id)
                + "</dd><dt>Exact version</dt><dd><code>"
                + escape(reference.version)
                + "</code></dd><dt>State</dt><dd>"
                + escape(reference.state)
                + "</dd></dl></article>"
            )
            if reference.kind == "report":
                for format in ("html", "pdf"):
                    body += (
                        '<p><a href="'
                        + escape(report_location(project, reference, format), quote=True)
                        + '">Open '
                        + format.upper()
                        + " report</a></p>"
                    )
            if reference.kind == "study":
                body += (
                    '<p><a href="'
                    + escape(location(project).split("/objects/")[0], quote=True)
                    + "/records/"
                    + escape(reference.id, quote=True)
                    + "?"
                    + escape(urlencode({"version": reference.version}), quote=True)
                    + '">Open exact research record</a></p>'
                )
            if value.dashboard is not None:
                dashboard = value.dashboard
                body += (
                    "<section><h2>Dashboard " + escape(dashboard.app) + "</h2>"
                    "<p>Release: "
                    + escape(dashboard.release)
                    + " · Deployment: "
                    + str(dashboard.generation)
                    + " · Status: "
                    + escape(dashboard.status)
                    + " · Recorded viewer state: "
                    + escape(dashboard.viewer_state)
                    + "</p>"
                    + "<p>"
                    + escape(dashboard.data_disclosure)
                    + "</p>"
                    + "<p>"
                    + escape(dashboard.state_notice)
                    + "</p>"
                    + '<p><a href="'
                    + escape(dashboard_location(project, reference), quote=True)
                    + '">Open exact dashboard</a></p></section>'
                )
            if value.document is not None:
                document = value.document
                body += (
                    "<section><h2>Shared notebook</h2><p>Document: "
                    + escape(document.document)
                    + " · Snapshot: "
                    + escape(document.snapshot)
                    + " · Epoch: "
                    + str(document.epoch)
                    + " · Current access: "
                    + escape(document.mode)
                    + "</p><p>Source SHA-256: <code>"
                    + escape(document.sha256)
                    + '</code></p><p><a href="'
                    + escape(document_location(project, reference), quote=True)
                    + '">Open exact source snapshot</a></p>'
                    + "<p>Source opens as inert text; no editor or kernel starts.</p></section>"
                )
            if value.repository is not None:
                source = value.repository
                body += (
                    "<section><h2>Retained research source</h2><p>Commit: <code>"
                    + escape(source.commit)
                    + "</code></p><p>Code tree hash: <code>"
                    + escape(source.code_tree_hash)
                    + "</code></p>"
                    + "<p>Verified against the retained report and source closure. "
                    + "The project repository name is operator metadata; "
                    + "Git hosting access and remote commit availability "
                    + "are not checked.</p></section>"
                )
            if value.run is not None:
                run = value.run
                body += (
                    "<section><h2>Retained completed run</h2><p>Started: "
                    + escape(run.started_at.isoformat())
                    + " · Completed: "
                    + escape(run.completed_at.isoformat())
                    + "</p><p>Source commit: <code>"
                    + escape(run.commit)
                    + "</code></p><p>Runtime hash: <code>"
                    + escape(run.runtime_hash)
                    + "</code></p></section>"
                )
                if not value.related:
                    body += (
                        "<p>No authorized reviewed report is retained for this exact manifest.</p>"
                    )
            if value.workspace is not None:
                snapshot = value.workspace
                body += (
                    "<section><h2>Workspace</h2><p>Profile: "
                    + escape(snapshot.profile)
                    + " · Resource: "
                    + escape(snapshot.resource)
                    + "</p>"
                )
                if snapshot.session is not None:
                    body += (
                        "<p>Recorded session state: "
                        + escape(snapshot.session.status)
                        + " · Deadline: "
                        + escape(snapshot.session.deadline.isoformat())
                        + "</p>"
                    )
                else:
                    body += "<p>No previous session is recorded.</p>"
                if snapshot.latest_checkpoint is not None:
                    body += (
                        '<p>Latest checkpoint: <a href="'
                        + escape(location(project, snapshot.latest_checkpoint), quote=True)
                        + '">'
                        + escape(snapshot.latest_checkpoint.id)
                        + "</a></p>"
                    )
                else:
                    body += "<p>Latest checkpoint: " + escape(snapshot.checkpoint_state) + "</p>"
                if snapshot.can_open:
                    body += (
                        '<p><a href="'
                        + escape(workspace_location(project, reference), quote=True)
                        + '">Open notebook</a></p>'
                    )
                else:
                    body += "<p>Notebook opening is unavailable in this context.</p>"
                    if reference.state == "unavailable":
                        body += (
                            "<p>This session is expired or uses an older workspace policy. "
                            "Refresh after the managed workspace updates.</p>"
                        )
                body += "</section>"
            for related in () if value.workspace is not None else value.related:
                body += (
                    '<p><a href="'
                    + escape(location(project, related), quote=True)
                    + '">'
                    + escape(related.title)
                    + "</a></p>"
                )
            if reference.kind in {"dataset", "checkpoint"}:
                body += (
                    "<p>This reference grants no data read, download or workspace execution.</p>"
                )
    style = (
        "body{font:16px system-ui;background:#f4f6f9;color:#172133;"
        "max-width:900px;margin:40px auto;"
        "padding:0 24px}a{color:#165da8}header{margin-bottom:28px}h1{font-size:32px}"
        "article,form{background:white;border:1px solid #d7dfe8;border-radius:10px;padding:20px;"
        "margin:18px 0}h2{font-size:20px;margin:10px 0}.tag,small{color:#526176}"
        "input,button{font:inherit;padding:10px;margin:10px 8px 0 0}input{max-width:70%}"
        "code{overflow-wrap:anywhere}dt{font-weight:600;margin-top:12px}dd{margin:4px 0}"
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Jarvis projects</title><style nonce="'
        + escape(nonce, quote=True)
        + '">'
        + style
        + "</style></head><body>"
        + body
        + "</main></body></html>"
    )


def private_headers(handler: web.RequestHandler):
    handler.set_header("Cache-Control", "no-store")
    handler.set_header("Vary", "Cookie, Authorization")
    handler.set_header("Referrer-Policy", "no-referrer")
    handler.set_header("X-Content-Type-Options", "nosniff")


class PrivateProjectLog:
    request: HTTPServerRequest

    def _request_summary(self):
        return self.request.method + " " + self.request.path

    def log_exception(self, typ, value, tb):
        original = self.request.uri
        self.request.uri = self.request.path
        try:
            cast(Any, super()).log_exception(typ, value, tb)
        finally:
            self.request.uri = original

    def _log(self):
        original = self.request.uri
        self.request.uri = self.request.path
        try:
            cast(Any, super())._log()
        finally:
            self.request.uri = original


class ProjectAPI(PrivateProjectLog, APIHandler):
    def set_default_headers(self):
        super().set_default_headers()
        private_headers(self)

    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier=None, kind=None, object_id=None):
        person = actor(self)
        native = service()
        if object_id is not None:
            value = await read(
                native.object,
                person,
                identifier,
                kind,
                object_id,
                self.get_query_argument("version"),
            )
        elif identifier is not None:
            value = await read(native.page, person, identifier, search(self))
        else:
            value = await read(native.list, person)
        self.finish(json_value(value))


class ProjectPage(PrivateProjectLog, BaseHandler):
    def set_default_headers(self):
        super().set_default_headers()
        private_headers(self)

    @web.authenticated
    async def get(self, identifier=None, kind=None, object_id=None):
        person = actor(self)
        native = service()
        selection = search(self)
        if object_id is not None:
            value = await read(
                native.object,
                person,
                identifier,
                kind,
                object_id,
                self.get_query_argument("version"),
            )
        elif identifier is not None:
            value = await read(native.page, person, identifier, selection)
        else:
            value = await read(native.list, person)
        nonce = secrets.token_urlsafe(24)
        self.set_header("Content-Type", "text/html; charset=UTF-8")
        self.set_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'nonce-" + nonce + "'; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'",
        )
        self.finish(
            page_html(
                value, nonce, selection.q, selection.kind, records=native.config.research_records
            )
        )


async def send_report(handler, identifier, report_id, format):
    artifact = await read(
        service().report,
        actor(handler),
        identifier,
        report_id,
        handler.get_query_argument("version"),
        format,
    )
    handler.set_header("Content-Type", artifact.media_type)
    handler.set_header("Content-Disposition", 'inline; filename="' + artifact.filename + '"')
    handler.set_header("X-Jarvis-Report-Version", artifact.version)
    handler.set_header("X-Content-SHA256", artifact.sha256)
    handler.set_header("Cross-Origin-Resource-Policy", "same-origin")
    handler.set_header(
        "Content-Security-Policy",
        "sandbox; default-src 'none'; style-src 'unsafe-inline'; "
        "form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
    )
    handler.finish(artifact.body)


class ReportAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier, report_id, format):
        await send_report(self, identifier, report_id, format)


class ReportPage(ProjectPage):
    @web.authenticated
    async def get(self, identifier, report_id, format):
        await send_report(self, identifier, report_id, format)


async def workspace_handoff(handler, identifier, username):
    return await read(
        service().workspace_open,
        actor(handler),
        identifier,
        username,
        handler.get_query_argument("version"),
    )


class WorkspaceOpenAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier, username):
        self.finish(json_value(await workspace_handoff(self, identifier, username)))


class WorkspaceOpenPage(ProjectPage):
    @web.authenticated
    async def get(self, identifier, username):
        value = await workspace_handoff(self, identifier, username)
        self.redirect(value.url, status=302)


async def dashboard_handoff(handler, identifier, release):
    return await read(
        service().dashboard_open,
        actor(handler),
        identifier,
        release,
        handler.get_query_argument("version"),
    )


class DashboardOpenAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier, release):
        self.finish(json_value(await dashboard_handoff(self, identifier, release)))


class DashboardOpenPage(ProjectPage):
    @web.authenticated
    async def get(self, identifier, release):
        value = await dashboard_handoff(self, identifier, release)
        self.redirect(value.url, status=302)


async def document_source(handler, identifier, snapshot):
    value = await read(
        service().document_source,
        actor(handler),
        identifier,
        snapshot,
        handler.get_query_argument("version"),
    )
    handler.set_header("Content-Type", value.media_type)
    handler.set_header(
        "Content-Security-Policy", "sandbox; default-src 'none'; frame-ancestors 'none'"
    )
    handler.set_header("Content-Disposition", 'inline; filename="' + value.filename + '.txt"')
    handler.set_header("X-Jarvis-Document-Version", value.version)
    handler.set_header("X-Jarvis-Document-SHA256", value.sha256)
    handler.finish(value.body)


class DocumentSourceAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier, snapshot):
        await document_source(self, identifier, snapshot)


class DocumentSourcePage(ProjectPage):
    @web.authenticated
    async def get(self, identifier, snapshot):
        await document_source(self, identifier, snapshot)


def routes():
    project = r"([A-Za-z_][A-Za-z0-9_]{0,62})"
    reference = (
        r"/(dataset|checkpoint|run|report|workspace|dashboard|document|repository|study)"
        r"/([A-Za-z0-9_][A-Za-z0-9_-]{0,127})"
    )
    report = r"/reports/([0-9a-f]{32})/(html|pdf)"
    workspace = r"/workspaces/([a-z][a-z0-9_]{0,62})/open"
    dashboard = r"/dashboards/([0-9a-f]{32})/open"
    document = r"/documents/([0-9a-f]{32})/source"
    return [
        (r"/api/projects", ProjectAPI),
        (r"/api/projects/" + project, ProjectAPI),
        (r"/api/projects/" + project + r"/objects" + reference, ProjectAPI),
        (r"/projects", ProjectPage),
        (r"/projects/" + project, ProjectPage),
        (r"/projects/" + project + r"/objects" + reference, ProjectPage),
        (r"/api/projects/" + project + report, ReportAPI),
        (r"/projects/" + project + report, ReportPage),
        (r"/api/projects/" + project + workspace, WorkspaceOpenAPI),
        (r"/projects/" + project + workspace, WorkspaceOpenPage),
        (r"/api/projects/" + project + dashboard, DashboardOpenAPI),
        (r"/projects/" + project + dashboard, DashboardOpenPage),
        (r"/api/projects/" + project + document, DocumentSourceAPI),
        (r"/projects/" + project + document, DocumentSourcePage),
    ]
