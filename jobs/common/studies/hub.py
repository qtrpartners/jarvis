"""Existing Hub login/scopes/XSRF with inert, bounded research-record forms."""

from __future__ import annotations

import html
import secrets
import uuid
from urllib.parse import urlencode

from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from pydantic import ValidationError
from tornado import web

from jobs.common.projects.hub import ProjectAPI, ProjectPage, read, search
from jobs.common.studies.models import (
    MAX_BYTES,
    Access,
    Body,
    Evidence,
    Save,
    TemplateChange,
    TemplatePin,
)
from jobs.common.workspaces import work_limits
from jobs.common.workspaces.ingress import json_body

STUDIES = None


def configure(service):
    global STUDIES
    STUDIES = service


def service():
    if STUDIES is None:
        raise web.HTTPError(503, "Research records unavailable")
    return STUDIES


def actor(handler):
    person = handler.current_user
    scope = "read:users" if handler.request.method in {"GET", "HEAD"} else "servers"
    if not isinstance(person, User) or not has_scope(
        f"{scope}!user={person.name}", handler.parsed_scopes, db=handler.db
    ):
        raise web.HTTPError(403)
    return person.name


def body(handler, model):
    if len(handler.request.body) > MAX_BYTES:
        raise web.HTTPError(413, "Research record request exceeds its limit")
    try:
        # APIHandler.get_json_body logs malformed body text at debug level.
        # Product content never passes through that parser/logging path.
        with work_limits.scope(actor(handler), "records"):
            return model.model_validate(json_body(handler, MAX_BYTES))
    except (ValueError, TypeError, RecursionError):
        raise web.HTTPError(400, "Invalid research record request") from None


async def get_value(handler, project, identifier=None, action=None, revision=None):
    native, person = service(), actor(handler)
    if action == "options":
        return await read(native.options, person, project)
    if action == "history":
        try:
            before = handler.get_query_argument("before", None)
            limit = int(handler.get_query_argument("limit", "20"))
            before = int(before) if before else None
        except ValueError:
            raise web.HTTPError(400, "Invalid revision window") from None
        return await read(native.history, person, project, identifier, before, limit)
    if action == "grants":
        return await read(native.sharing, person, project, identifier)
    if identifier:
        return await read(
            native.read,
            person,
            project,
            identifier,
            int(revision) if revision else None,
            handler.get_query_argument("version", None),
        )
    return await read(native.list, person, project, search(handler))


class RecordsAPI(ProjectAPI):
    @needs_scope("read:users", post_filter=True)
    async def get(self, project, identifier=None, action=None, revision=None, template=None):
        if template is not None:
            number = self.get_query_argument("revision", None)
            digest = self.get_query_argument("version", None)
            try:
                pin = (
                    TemplatePin(id=template, revision=int(number), sha256=digest)
                    if number and digest
                    else None
                )
                if bool(number) != bool(digest):
                    raise ValueError("partial template pin")
            except ValueError:
                raise web.HTTPError(400, "Invalid template version") from None
            value = await read(service().template_page, actor(self), project, template, pin)
            return self.finish(value.model_dump(mode="json"))
        self.finish(
            (await get_value(self, project, identifier, action, revision)).model_dump(mode="json")
        )

    @needs_scope("servers", post_filter=True)
    async def post(self, project, identifier=None, action=None, template=None):
        if template is not None:
            value = await read(
                service().publish_template,
                actor(self),
                project,
                template,
                body(self, TemplateChange),
            )
            return self.finish(value.model_dump(mode="json"))
        if identifier is None or action not in {None, "grants"}:
            raise web.HTTPError(405)
        native, person = service(), actor(self)
        if action == "grants":
            value = await read(native.access, person, project, identifier, body(self, Access))
        elif action is None:
            value = await read(native.save, person, project, identifier, body(self, Save))
        else:
            raise web.HTTPError(405)
        self.finish(value.model_dump(mode="json"))


def root(project):
    return "/hub/projects/" + project + "/records"


def exact(project, identifier, revision, digest):
    return (
        root(project)
        + "/"
        + identifier
        + "/revisions/"
        + str(revision)
        + "?"
        + urlencode({"version": digest})
    )


def render(handler, title, content):
    nonce = secrets.token_urlsafe(24)
    handler.set_header(
        "Content-Security-Policy",
        "default-src 'none'; style-src 'nonce-" + nonce + "'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'",
    )
    handler.set_header("Content-Type", "text/html; charset=UTF-8")
    handler.finish(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + html.escape(title)
        + '</title><style nonce="'
        + nonce
        + '">'
        "body{font:16px system-ui;max-width:980px;margin:32px auto;padding:0 24px;color:#172133}"
        "a{color:#165da8}article,section,form{border:1px solid #ddd;padding:18px;margin:18px 0}"
        "label{display:block;margin-top:12px;font-weight:600}input,select,textarea,button{font:inherit}"
        "input,textarea{box-sizing:border-box;width:100%;padding:8px}textarea{min-height:110px}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}code{overflow-wrap:anywhere}"
        '</style><body><nav><a href="/hub/projects">Projects</a></nav><h1>'
        + html.escape(title)
        + "</h1>"
        + content
        + "</body></html>"
    )


def link(url, title):
    return '<a href="' + html.escape(url, quote=True) + '">' + html.escape(title) + "</a>"


class RecordsPage(ProjectPage):
    @web.authenticated
    async def get(self, project, identifier=None, action=None, revision=None):
        if action in {"new", "edit"}:
            return await self.form(project, identifier)
        if action == "grants":
            return await self.sharing_form(project, identifier)
        value = await get_value(self, project, identifier, action, revision)
        if action == "options":
            return self.finish(value.model_dump(mode="json"))
        if action == "history":
            content = "<p>" + link(root(project) + "/" + identifier, "Current record") + "</p>"
            for item in value.revisions:
                content += (
                    "<p>"
                    + link(
                        exact(project, identifier, item.revision, item.sha256),
                        "Revision " + str(item.revision),
                    )
                    + " · "
                    + html.escape(item.author)
                    + " · "
                    + html.escape(item.created_at.isoformat())
                    + "</p>"
                )
            if value.truncated:
                content += (
                    "<p>"
                    + link(
                        root(project)
                        + "/"
                        + identifier
                        + "/history?"
                        + urlencode({"before": value.revisions[-1].revision}),
                        "Older revisions",
                    )
                    + "</p>"
                )
            return render(self, "Research record history", content)
        if identifier:
            content = "<p>Revision " + str(value.selected.revision) + " · <code>"
            content += html.escape(value.selected.sha256) + "</code></p><p>"
            content += (
                link(root(project) + "/" + identifier + "/history", "Revision history") + "</p>"
            )
            if value.head.can_edit:
                content += (
                    "<p>"
                    + link(root(project) + "/" + identifier + "/edit", "Create a new revision")
                    + "</p>"
                )
            if value.head.can_share:
                content += (
                    "<p>" + link(root(project) + "/" + identifier + "/grants", "Sharing") + "</p>"
                )
            if value.revision is None:
                return render(
                    self,
                    "Research record unavailable",
                    content + "<p>Retained content or exact evidence is unavailable. "
                    "Restore access or supply a complete new revision. "
                    "No newer source was substituted.</p>",
                )
            entry = value.revision
            content += (
                "<p>Template: "
                + html.escape(entry.template.id)
                + " / "
                + str(entry.template.revision)
            )
            content += " · Policy: " + html.escape(entry.policy) + "</p>"
            for field in ("question", "hypothesis", "protocol", "findings", "decisions", "status"):
                text = getattr(entry.content, field)
                if text:
                    content += (
                        "<section><h2>"
                        + field.capitalize()
                        + "</h2><pre>"
                        + html.escape(text)
                        + "</pre></section>"
                    )
            for key, text in entry.content.custom.items():
                content += "<section><h2>" + html.escape(key) + "</h2><pre>"
                content += html.escape(str(text)) + "</pre></section>"
            if value.evidence:
                content += "<section><h2>Exact evidence</h2>"
                for ref in value.evidence:
                    url = (
                        "/hub/projects/"
                        + project
                        + "/objects/"
                        + ref.kind
                        + "/"
                        + ref.id
                        + "?"
                        + urlencode({"version": ref.version})
                    )
                    content += (
                        "<p>"
                        + link(url, ref.title)
                        + " · <code>"
                        + html.escape(ref.version)
                        + "</code></p>"
                    )
                content += "</section>"
            return render(self, entry.content.title, content)
        content = "<p>" + link(root(project) + "/new", "Create a research record") + "</p>"
        content += (
            '<form method="get"><label for="q">Find records</label>'
            '<input id="q" name="q" maxlength="200" value="'
        )
        content += (
            html.escape(self.get_query_argument("q", ""), quote=True)
            + '"><button>Search</button></form>'
        )
        for item in value.records:
            title = item.revision.content.title if item.revision else "Research record unavailable"
            content += (
                "<article><h2>"
                + link(
                    exact(project, item.head.id, item.selected.revision, item.selected.sha256),
                    title,
                )
                + "</h2><p>Revision "
                + str(item.selected.revision)
                + " · "
                + html.escape(item.head.visibility)
                + "</p></article>"
            )
        if not value.records:
            content += "<p>No available research records match this search.</p>"
        if value.truncated:
            content += "<p>Refine your search to see more records.</p>"
        return render(self, "Research records", content)

    async def form(self, project, identifier=None):
        native, person = service(), actor(self)
        options = await read(native.options, person, project)
        record = await read(native.read, person, project, identifier) if identifier else None
        if record and not record.head.can_edit:
            raise web.HTTPError(403)
        policy_id = record.head.policy if record else self.get_query_argument("policy", "")
        policy = next((p for p in options.policies if p.id == policy_id), None)
        if record is None:
            policy = policy or next(iter(options.policies), None)
        available = [
            t for t in options.templates if policy and t.pin.id in policy.templates and t.enabled
        ]
        requested = self.get_query_argument("template", "")
        template = next((t for t in available if t.pin.id == requested), None) or next(
            iter(available), None
        )
        # Preserve the exact pinned schema when editing an existing revision.
        if (
            record
            and record.revision
            and not requested
            and any(t.pin.id == record.revision.template.id for t in available)
        ):
            template = await read(native.template_view, person, project, record.revision.template)
        if policy is None or template is None:
            return render(
                self, "Research records", "<p>No approved record policy/template is available.</p>"
            )
        initial = (
            record.revision.content
            if record and record.revision
            else Body(title="Untitled research record")
        )
        identifier = identifier or uuid.uuid4().hex
        content = (
            "<p>All research text fields are optional. Records start private; "
            "sharing is explicit.</p>"
        )
        if record and record.revision is None:
            content += (
                "<p>Previous content is unavailable. This form appends a complete "
                "new revision; older history is retained.</p>"
            )
        content += (
            '<form method="get"><label for="policy">Policy</label>'
            '<select id="policy" name="policy">'
        )
        for item in (policy,) if record else options.policies:
            content += '<option value="' + html.escape(item.id, quote=True) + '"'
            content += (
                (" selected" if item.id == policy.id else "")
                + ">"
                + html.escape(item.id)
                + "</option>"
            )
        content += (
            '</select><label for="template">Template</label><select id="template" name="template">'
        )
        for item in available:
            content += '<option value="' + html.escape(item.pin.id, quote=True) + '"'
            content += (
                (" selected" if item.pin.id == template.pin.id else "")
                + ">"
                + html.escape(item.definition.title)
                + "</option>"
            )
        content += "</select><button>Use selected template</button></form>"
        content += '<form method="post" action="' + root(project) + "/" + identifier + '">'
        content += self.xsrf_form_html()
        hidden = {
            "operation": uuid.uuid4().hex,
            "policy": policy.id,
            "template": template.pin.id,
            "template_revision": str(template.pin.revision),
            "template_sha256": template.pin.sha256,
            "expected_revision": str(record.head.revision if record else 0),
            "expected_etag": record.head.etag if record else "",
        }
        for key, value in hidden.items():
            content += (
                '<input type="hidden" name="'
                + key
                + '" value="'
                + html.escape(value, quote=True)
                + '">'
            )
        content += (
            '<label for="title">Title</label>'
            '<input id="title" name="title" maxlength="160" required value="'
            + html.escape(initial.title, quote=True)
            + '">'
        )
        for field in ("question", "hypothesis", "protocol", "findings", "decisions"):
            content += (
                '<label for="'
                + field
                + '">'
                + field.capitalize()
                + '</label><textarea maxlength="12000" id="'
                + field
                + '" name="'
                + field
                + '">'
            )
            content += html.escape(getattr(initial, field)) + "</textarea>"
        content += (
            '<label for="status">Status</label><select id="status" name="status"'
            + (" required" if template.definition.require_status else "")
            + '><option value="">No status</option>'
        )
        for state in template.definition.statuses:
            content += '<option value="' + html.escape(state, quote=True) + '"'
            content += (
                (" selected" if initial.status == state else "")
                + ">"
                + html.escape(state)
                + "</option>"
            )
        content += "</select>"
        for field in template.definition.fields:
            content += (
                '<label for="custom.'
                + field.key
                + '">'
                + html.escape(field.label)
                + "</label><p>"
                + html.escape(field.help)
                + "</p>"
            )
            value = initial.custom.get(field.key, "")
            if field.kind in {"choice", "boolean"}:
                choices = field.choices if field.kind == "choice" else ("true", "false")
                content += (
                    '<select id="custom.'
                    + field.key
                    + '" name="custom.'
                    + field.key
                    + '"'
                    + (" required" if field.required else "")
                    + '><option value=""></option>'
                )
                for choice in choices:
                    selected = str(value).lower() if type(value) is bool else str(value)
                    content += '<option value="' + html.escape(choice, quote=True) + '"'
                    content += (
                        (" selected" if selected == choice else "")
                        + ">"
                        + html.escape(choice)
                        + "</option>"
                    )
                content += "</select>"
            else:
                content += (
                    '<input maxlength="4000" id="custom.'
                    + field.key
                    + '" name="custom.'
                    + field.key
                    + '"'
                    + (" required" if field.required else "")
                    + ' value="'
                    + html.escape(str(value), quote=True)
                    + '">'
                )
        content += (
            '<label for="evidence">Exact evidence</label><p>One reference per line: '
            "kind identifier version-digest. Up to eight.</p>"
        )
        content += (
            '<textarea id="evidence" name="evidence">'
            + html.escape(
                "\n".join(e.kind + " " + e.id + " " + e.version for e in initial.evidence)
            )
            + '</textarea><button type="submit">Save immutable revision</button></form>'
        )
        return render(
            self, "Revise research record" if record else "Create research record", content
        )

    async def sharing_form(self, project, identifier):
        value = await read(service().sharing, actor(self), project, identifier)
        content = "<p>Current visibility: " + html.escape(value.head.visibility) + "</p>"
        for grant in value.grants:
            content += (
                "<p>" + html.escape(grant.username) + " · " + html.escape(grant.mode) + "</p>"
            )
        for action in ("grant", "visibility"):
            content += (
                '<form method="post" action="'
                + root(project)
                + "/"
                + identifier
                + '/grants">'
                + self.xsrf_form_html()
            )
            for key, val in {
                "operation": uuid.uuid4().hex,
                "expected_revision": str(value.head.revision),
                "expected_etag": value.head.etag,
                "action": action,
            }.items():
                content += (
                    '<input type="hidden" name="'
                    + key
                    + '" value="'
                    + html.escape(val, quote=True)
                    + '">'
                )
            if action == "grant":
                content += (
                    '<label>Project member</label><input name="username" required maxlength="63">'
                )
                content += (
                    '<label>Access</label><select name="mode"><option>view</option>'
                    "<option>edit</option><option>revoke</option></select>"
                )
            else:
                content += (
                    '<label>Visibility</label><select name="visibility">'
                    "<option>private</option><option>project</option></select>"
                )
            content += "<button>Update sharing</button></form>"
        return render(self, "Research record sharing", content)

    @web.authenticated
    async def post(self, project, identifier=None, action=None):
        if identifier is None or action not in {None, "grants"}:
            raise web.HTTPError(405)
        if len(self.request.body) > MAX_BYTES:
            raise web.HTTPError(413)
        native, person = service(), actor(self)
        try:
            common = {
                "operation": self.get_body_argument("operation"),
                "expected_revision": int(self.get_body_argument("expected_revision")),
                "expected_etag": self.get_body_argument("expected_etag") or None,
            }
            if action == "grants":
                method = self.get_body_argument("action")
                access_request = Access(
                    **common,
                    action=method,
                    **(
                        {
                            "username": self.get_body_argument("username"),
                            "mode": self.get_body_argument("mode"),
                        }
                        if method == "grant"
                        else {"visibility": self.get_body_argument("visibility")}
                    ),
                )
                receipt = await read(native.access, person, project, identifier, access_request)
            else:
                pin = TemplatePin(
                    id=self.get_body_argument("template"),
                    revision=int(self.get_body_argument("template_revision")),
                    sha256=self.get_body_argument("template_sha256"),
                )
                template = (await read(native.template_view, person, project, pin)).definition
                custom = {}
                for field in template.fields:
                    value = self.get_body_argument("custom." + field.key, "")
                    if value != "":
                        if field.kind == "boolean" and value not in {"true", "false"}:
                            raise ValueError("invalid boolean field")
                        custom[field.key] = (
                            int(value)
                            if field.kind == "integer"
                            else float(value)
                            if field.kind == "number"
                            else value == "true"
                            if field.kind == "boolean"
                            else value
                        )
                evidence = []
                for line in self.get_body_argument("evidence", "").splitlines():
                    if line.strip():
                        kind, key, version = line.split()
                        evidence.append(Evidence(kind=kind, id=key, version=version))
                content = Body(
                    title=self.get_body_argument("title"),
                    **{
                        f: self.get_body_argument(f, "")
                        for f in ("question", "hypothesis", "protocol", "findings", "decisions")
                    },
                    status=self.get_body_argument("status", "") or None,
                    custom=custom,
                    evidence=tuple(evidence),
                )
                request = Save(
                    **common, policy=self.get_body_argument("policy"), template=pin, content=content
                )
                try:
                    receipt = await read(native.save, person, project, identifier, request)
                except web.HTTPError as error:
                    if error.status_code != 409:
                        raise
                    self.set_status(409)
                    return render(
                        self,
                        "Research record changed",
                        "<p>Your revision was not saved. Review the current record before "
                        "preparing another revision. "
                        "Your submitted content is preserved below.</p><p>"
                        + link(root(project) + "/" + identifier, "Current record")
                        + '</p><textarea readonly aria-label="Your unsaved research content">'
                        + html.escape(content.model_dump_json(indent=2))
                        + "</textarea>",
                    )
        except (ValueError, TypeError, ValidationError):
            raise web.HTTPError(400, "Invalid research record form") from None
        self.redirect(exact(project, identifier, receipt.revision, receipt.sha256), status=303)


def routes():
    project = r"(?P<project>[A-Za-z_][A-Za-z0-9_]{0,62})"
    record = r"(?P<identifier>[0-9a-f]{32})"
    result = []
    # Route keyword captures avoid ambiguity between a history action and revision.
    for prefix, handler in (("/api/projects/", RecordsAPI), ("/projects/", RecordsPage)):
        result.extend(
            [
                (prefix + project + "/records", handler),
                (prefix + project + r"/records/(?P<action>options)", handler),
                (prefix + project + "/records/" + record, handler),
                (prefix + project + "/records/" + record + r"/(?P<action>history)", handler),
                (prefix + project + "/records/" + record + r"/(?P<action>grants)", handler),
                (
                    prefix
                    + project
                    + "/records/"
                    + record
                    + r"/revisions/(?P<revision>[1-9][0-9]{0,15})",
                    handler,
                ),
            ]
        )
    result += [
        (
            "/api/projects/"
            + project
            + r"/records/templates/(?P<template>[A-Za-z_][A-Za-z0-9_]{0,62})",
            RecordsAPI,
        ),
        ("/projects/" + project + r"/records/(?P<action>new)", RecordsPage),
        ("/projects/" + project + "/records/" + record + r"/(?P<action>edit)", RecordsPage),
    ]
    return result
