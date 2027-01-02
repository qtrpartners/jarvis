"""Private draft files and exact revisions through the existing project context."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

import typer
from pydantic import Field, TypeAdapter

from ctl.startup.context import StartupError
from jobs.common.data_access.models import Model, Name
from jobs.common.private_files import assert_private, secure_file
from jobs.common.projects.models import Digest
from jobs.common.studies.models import (
    ID,
    MAX_BYTES,
    Access,
    Body,
    Options,
    Receipt,
    Record,
    Save,
    TemplateChange,
    TemplateReceipt,
)

app = typer.Typer(no_args_is_help=True, help=__doc__)


class Draft(Model):
    schema_version: int = Field(default=1, ge=1, le=1)
    project: Name
    environment: str
    hub: Name
    origin: str
    id: ID
    request: Save


def client():
    from ctl.projects import selection

    return selection()


def endpoint(project, identifier=None):
    TypeAdapter(Name).validate_python(project)
    result = "projects/" + project + "/records"
    if identifier is not None:
        TypeAdapter(ID).validate_python(identifier)
        result += "/" + identifier
    return result


def request(path):
    from ctl.projects import request as project_request

    return project_request("GET", path)


def emit(value):
    typer.echo(json.dumps(value, sort_keys=True))


def private_json(path, model):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("use an unlinked private content file")
    assert_private(path)
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("research record file exceeds its byte limit")
    try:
        return model.model_validate_json(raw)
    except ValueError:
        raise ValueError("invalid research record file") from None


@app.command("options")
def options(project: str):
    emit(request(endpoint(project) + "/options"))


@app.command("list")
def list_records(project: str, query: str = "", limit: int = 50):
    from jobs.common.projects.models import Search

    selected = Search(q=query, limit=limit)
    emit(request(endpoint(project) + "?" + urlencode({"q": selected.q, "limit": selected.limit})))


@app.command("show")
def show(project: str, identifier: str, version: str | None = None, revision: int | None = None):
    path = endpoint(project, identifier)
    if version is not None:
        TypeAdapter(Digest).validate_python(version)
        if revision is not None:
            if not 1 <= revision <= 9007199254740991:
                raise ValueError("invalid revision")
            path += "/revisions/" + str(revision)
        path += "?" + urlencode({"version": version})
    elif revision is not None:
        raise ValueError("exact revisions require their digest")
    emit(request(path))


@app.command("history")
def history(project: str, identifier: str, before: int | None = None, limit: int = 20):
    if not 1 <= limit <= 50 or (before is not None and not 1 <= before <= 9007199254740991):
        raise ValueError("invalid history window")
    params = {"limit": limit}
    if before is not None:
        params["before"] = before
    emit(request(endpoint(project, identifier) + "/history?" + urlencode(params)))


@app.command("prepare")
def prepare(
    project: str,
    destination: Path,
    content: Annotated[Path, typer.Option()],
    policy: str | None = None,
    template: str | None = None,
    record: str | None = None,
):
    """Observe a revision/context and create a private, retryable write draft."""
    body = private_json(content, Body)
    value = Options.model_validate(request(endpoint(project) + "/options"))
    if value.project.id != project:
        raise ValueError("project context differs from the requested project")
    previous = Record.model_validate(request(endpoint(project, record))) if record else None
    if previous and not previous.head.can_edit:
        raise ValueError("the record is view only")
    policy_id = policy or (previous.head.policy if previous else None)
    approved = next((p for p in value.policies if p.id == policy_id), None)
    if approved is None:
        raise ValueError("choose a current approved record policy")
    if previous and approved.id != previous.head.policy:
        raise ValueError("a record's approved policy is immutable")
    selected = next(
        (t for t in value.templates if t.pin.id == (template or approved.templates[0])), None
    )
    if previous and previous.revision and template is None:
        pin = previous.revision.template
    elif selected and selected.pin.id in approved.templates:
        pin = selected.pin
        body.validate_template(selected.definition)
    else:
        raise ValueError("choose an approved template")
    draft = Draft(
        project=project,
        environment=value.project.environment,
        hub=value.project.hub,
        origin=client().origin(),
        id=record or uuid.uuid4().hex,
        request=Save(
            operation=uuid.uuid4().hex,
            expected_revision=previous.head.revision if previous else 0,
            expected_etag=previous.head.etag if previous else None,
            policy=approved.id,
            template=pin,
            content=body,
        ),
    )
    destination = destination.expanduser().absolute()
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError("use an unlinked private draft path")
    raw = draft.model_dump_json(indent=2).encode() + b"\n"
    if len(raw) > MAX_BYTES:
        raise ValueError("research draft exceeds its byte limit")
    descriptor = os.open(
        destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600
    )
    try:
        secure_file(destination)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(raw)
    except Exception:
        if descriptor >= 0:
            os.close(descriptor)
        destination.unlink(missing_ok=True)
        raise
    emit(
        {
            "id": draft.id,
            "operation": draft.request.operation,
            "path": str(destination),
            "project": project,
            "environment": draft.environment,
        }
    )


@app.command("save")
def save(project: str, draft: Path):
    value = private_json(draft, Draft)
    if value.project != project:
        raise ValueError("draft project differs from the selected project")
    options = Options.model_validate(request(endpoint(project) + "/options"))
    if (value.project, value.environment, value.hub, value.origin) != (
        options.project.id,
        options.project.environment,
        options.project.hub,
        client().origin(),
    ):
        raise ValueError("draft belongs to another Hub/environment context")
    from ctl.projects import context_error

    try:
        receipt = Receipt.model_validate(
            client().mutate_record(
                endpoint(project, value.id), value.request.model_dump(mode="json")
            )
        )
    except StartupError as error:
        context_error(error)
    if (receipt.project.id, receipt.id, receipt.revision) != (
        project,
        value.id,
        value.request.expected_revision + 1,
    ):
        raise ValueError("invalid research revision receipt")
    emit(receipt.model_dump(mode="json"))


@app.command("sharing")
def sharing(project: str, identifier: str):
    emit(request(endpoint(project, identifier) + "/grants"))


@app.command("access")
def access(project: str, identifier: str, change: Path):
    value = private_json(change, Access)
    from ctl.projects import context_error

    try:
        receipt = Receipt.model_validate(
            client().mutate_record(
                endpoint(project, identifier) + "/grants", value.model_dump(mode="json")
            )
        )
    except StartupError as error:
        context_error(error)
    if (receipt.project.id, receipt.id, receipt.revision) != (
        project,
        identifier,
        value.expected_revision,
    ):
        raise ValueError("invalid research sharing receipt")
    emit(receipt.model_dump(mode="json"))


@app.command("template")
def template(project: str, family: str, revision: int | None = None, version: str | None = None):
    TypeAdapter(Name).validate_python(family)
    path = endpoint(project) + "/templates/" + family
    if revision is not None or version is not None:
        if revision is None or version is None or revision < 1:
            raise ValueError("exact templates require revision and digest")
        TypeAdapter(Digest).validate_python(version)
        path += "?" + urlencode({"revision": revision, "version": version})
    emit(request(path))


@app.command("publish-template")
def publish_template(project: str, family: str, change: Path):
    TypeAdapter(Name).validate_python(family)
    value = private_json(change, TemplateChange)
    if value.definition.id != family:
        raise ValueError("template family differs from its route")
    from ctl.projects import context_error

    try:
        receipt = TemplateReceipt.model_validate(
            client().mutate_record(
                endpoint(project) + "/templates/" + family, value.model_dump(mode="json")
            )
        )
    except StartupError as error:
        context_error(error)
    if (receipt.project.id, receipt.pin.id, receipt.pin.revision) != (
        project,
        family,
        value.expected_revision + 1,
    ):
        raise ValueError("invalid template publication receipt")
    emit(receipt.model_dump(mode="json"))
