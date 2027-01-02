"""Explicit human issuance and a credential-limited local agent connection."""

import hashlib
import json
import os
import secrets
import sys
import uuid
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated

import typer

from ctl.agent_client import Client, Intent, load, private_directory
from ctl.agent_mcp import serve as mcp_serve
from ctl.startup.context import StartupError
from jobs.common.agents.models import Connection, Grant, Mint, Options, source_path
from jobs.common.private_files import secure_file

app = typer.Typer(no_args_is_help=True, help=__doc__)


def emit(value):
    typer.echo(json.dumps(value, sort_keys=True))


def selected(project):
    from ctl.projects import context_error, path, selection

    client = selection()
    try:
        client.request("GET", path(project))
    except StartupError as error:
        context_error(error)
    return client


def human_request(client, method, endpoint, body=None):
    from ctl import workspace
    from ctl.projects import context_error

    try:
        if client.remote:
            return client.remote.request(method, endpoint, body)
        return workspace.request(method, endpoint, body)
    except StartupError as error:
        context_error(error)


def options_for(client, project):
    from ctl.projects import path

    value = Options.model_validate(human_request(client, "GET", path(project) + "/agents/options"))
    if value.binding.project != project:
        raise ValueError("agent project differs from selected context")
    if client.remote:
        target = client.remote.target
        if (
            value.binding.project,
            value.binding.environment,
            value.binding.hub,
            value.binding.profile.profile,
            value.binding.image,
        ) != (
            target.project,
            target.environment,
            target.hub,
            target.profile,
            target.image,
        ):
            raise ValueError("agent binding differs from installed target")
    return value


def write_private(path, value):
    path = path.expanduser().absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("use an unlinked private agent file")
    raw = value.model_dump_json(indent=2).encode() + b"\n"
    if len(raw) > 128000:
        raise ValueError("agent credential exceeds its bound")
    with ExitStack() as stack:
        directory = private_directory(path, stack) if os.name == "posix" else None
        descriptor = os.open(
            path.name if directory is not None else path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
            dir_fd=directory,
        )
        try:
            if directory is not None:
                os.fchmod(descriptor, 0o600)
            else:
                secure_file(path)
            with os.fdopen(descriptor, "wb") as stream:
                descriptor = -1
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if directory is not None:
                os.fsync(directory)
        except Exception:
            if descriptor >= 0:
                os.close(descriptor)
            os.unlink(path.name if directory is not None else path, dir_fd=directory)
            raise
    return path


@app.command("options")
def options(project: str):
    emit(options_for(selected(project), project).model_dump(mode="json"))


@app.command("prepare")
def prepare(project: str, destination: Path, policy: Annotated[str, typer.Option()]):
    """Prepare a private, retryable issuance intent after current human authorization."""
    client = selected(project)
    current = options_for(client, project)
    approved = next((p for p in current.policies if p.id == policy), None)
    if approved is None:
        raise ValueError("choose a current approved synthetic agent policy")
    identifier = uuid.uuid4().hex
    token = "jarvis-agent-v1." + identifier + "." + secrets.token_urlsafe(32)
    request = Mint(
        id=identifier,
        policy=approved.id,
        token_sha256=hashlib.sha256(token.encode()).hexdigest(),
        binding_version=current.binding.version,
        seconds=approved.max_seconds,
    )
    intent = Intent(
        origin=client.origin(),
        token=token,
        binding=current.binding,
        policy=approved,
        request=request,
    )
    path = write_private(destination, intent)
    emit({"state": "prepared", "id": identifier, "path": str(path)})


@app.command("connect")
def connect(project: str, intent: Path, destination: Path):
    """Issue one exact capability, preserving the original intent for uncertain retries."""
    from ctl.projects import path

    prepared = load(intent, Intent)
    client = selected(project)
    current = options_for(client, project)
    if (
        current.binding != prepared.binding
        or client.origin() != prepared.origin
        or prepared.binding.project != project
    ):
        raise ValueError("agent intent is stale or belongs to another approved context")
    if destination.expanduser().absolute().exists():
        raise ValueError("agent connection destination already exists")
    value = Grant.model_validate(
        human_request(
            client,
            "POST",
            path(project) + "/agents/grants/" + prepared.request.id,
            prepared.request.model_dump(mode="json"),
        )
    )
    if (
        value.id != prepared.request.id
        or value.binding != prepared.binding
        or value.policy != prepared.policy
    ):
        raise ValueError("agent issuance receipt differs from its exact intent")
    saved = write_private(
        destination,
        Connection(origin=prepared.origin, token=prepared.token, grant=value),
    )
    emit(
        {
            "state": "connected",
            "id": value.id,
            "expires_at": str(value.expires_at),
            "path": str(saved),
        }
    )


@app.command("status")
def status(connection: Path):
    emit(Client(connection).context())


@app.command("source")
def source(connection: Path, path: str):
    emit(Client(connection).source(source_path(path)))


@app.command("revoke")
def revoke(project: str, connection: Path):
    from ctl.projects import path

    value = load(connection)
    client = selected(project)
    if (
        value.origin != client.origin()
        or value.grant.binding.project != project
        or (client.remote and value.grant.binding.hub != client.remote.target.hub)
    ):
        raise ValueError("agent connection differs from selected human context")
    emit(
        human_request(
            client,
            "POST",
            path(project) + "/agents/grants/" + value.grant.id + "/revoke",
            {},
        )
    )


@app.command("serve")
def serve(connection: Path):
    """Run bounded stdio MCP using only the delegated private credential file."""
    mcp_serve(connection)


@app.command("config")
def config(connection: Path):
    """Print a Codex MCP configuration fragment; never change global user settings."""
    load(connection)
    arguments = [
        "-m",
        "ctl.main",
        "projects",
        "agents",
        "serve",
        str(connection.expanduser().absolute()),
    ]
    typer.echo(
        "[mcp_servers.jarvis_agent]\ncommand = "
        + json.dumps(sys.executable)
        + "\nargs = "
        + json.dumps(arguments)
        + "\nenv_vars = []"
    )


@app.command("prepare-edit")
def prepare_edit(connection: Path, path: str, content: Path, destination: Path):
    """Save a private exact edit intent before any API submission; reuse it on retries."""
    from ctl.agent_client import read_private
    from jobs.common.agents.action_models import AgentActionPrepare, AgentFileEdit

    client = Client(connection)
    if "source.write" not in client.connection.grant.policy.capabilities:
        raise ValueError("this grant has no source editing capability")
    original = client.source(source_path(path))
    raw = read_private(content, limit=100000).decode("utf-8")
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=client.connection.grant.binding.version,
        data=AgentFileEdit(path=path, expected_sha256=original["source_sha256"], content=raw),
    )
    saved = write_private(destination, request)
    emit({"state": "prepared", "id": request.id, "path": str(saved)})


@app.command("propose-edit")
def propose_edit(connection: Path, intent: Path):
    from jobs.common.agents.action_models import AgentActionPrepare

    emit(Client(connection).propose(load(intent, AgentActionPrepare)))


@app.command("perform-edit")
def perform_edit(connection: Path, identifier: str):
    """Apply an already human-approved operation; never generate a retry ID."""
    emit(Client(connection).perform(identifier))


@app.command("edit-receipt")
def edit_receipt(connection: Path, identifier: str):
    emit(Client(connection).receipt(identifier))


def action_path(project, identifier, action=None):
    from ctl.projects import path
    from jobs.common.agents.action_models import AgentActionID

    identifier = AgentActionID(id=identifier).id
    return path(project) + "/agents/actions/" + identifier + ("/" + action if action else "")


@app.command("review-edit")
def review_edit(project: str, identifier: str):
    """Human-only exact retained proposal and stable receipt, including after source change."""
    emit(human_request(selected(project), "GET", action_path(project, identifier)))


@app.command("approve-edit")
def approve_edit(project: str, identifier: str, request_sha256: Annotated[str, typer.Option()]):
    from jobs.common.agents.action_models import AgentActionApproval

    request = AgentActionApproval(request_sha256=request_sha256)
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "approve"),
            request.model_dump(mode="json"),
        )
    )


@app.command("reject-edit")
def reject_edit(project: str, identifier: str, request_sha256: Annotated[str, typer.Option()]):
    from jobs.common.agents.action_models import AgentActionApproval

    request = AgentActionApproval(request_sha256=request_sha256)
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "reject"),
            request.model_dump(mode="json"),
        )
    )


@app.command("observe-edit")
def observe_edit(project: str, identifier: str):
    """Human-only observation of an unresolved file; does not replay the edit."""
    emit(human_request(selected(project), "GET", action_path(project, identifier, "observe")))


@app.command("reconcile-edit")
def reconcile_edit(
    project: str,
    identifier: str,
    request_sha256: Annotated[str, typer.Option()],
    observed_sha256: Annotated[str, typer.Option()],
):
    """Retain actual observed source and resolve an unknown outcome without replay."""
    from jobs.common.agents.action_models import AgentActionReconcile

    request = AgentActionReconcile(request_sha256=request_sha256, observed_sha256=observed_sha256)
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "reconcile"),
            request.model_dump(mode="json"),
        )
    )


@app.command("prepare-kernel")
def prepare_kernel(
    connection: Path,
    path: str,
    destination: Path,
    cell: Annotated[int | None, typer.Option()] = None,
    seconds: Annotated[int, typer.Option()] = 10,
):
    """Prepare exact code for one owner-designated dedicated kernel; no execution."""
    from jobs.common.agents.action_models import AgentActionPrepare, AgentKernelExecution
    from jobs.common.agents.kernel import approved_code

    client = Client(connection)
    policy = client.connection.grant.policy
    if "kernel.execute" not in policy.capabilities or policy.kernel is None:
        raise ValueError("this connection has no designated kernel capability")
    source = client.source(source_path(path))
    code = approved_code(source["content"].encode(), path, cell)
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=client.connection.grant.binding.version,
        data=AgentKernelExecution(
            path=path,
            source_sha256=source["source_sha256"],
            cell=cell,
            kernel=policy.kernel.id,
            code=code,
            seconds=seconds,
        ),
    )
    saved = write_private(destination, request)
    emit({"state": "prepared", "id": request.id, "path": str(saved)})


@app.command("propose-kernel")
def propose_kernel(connection: Path, intent: Path):
    from jobs.common.agents.action_models import AgentActionPrepare, AgentKernelExecution

    request = load(intent, AgentActionPrepare)
    if not isinstance(request.data, AgentKernelExecution):
        raise ValueError("choose an exact designated kernel intent")
    emit(Client(connection).propose(request))


@app.command("perform-kernel")
def perform_kernel(connection: Path, identifier: str):
    emit(Client(connection).perform(identifier))


@app.command("resolve-kernel")
def resolve_kernel(
    project: str,
    identifier: str,
    request_sha256: Annotated[str, typer.Option()],
    confirm_stopped_session: Annotated[bool, typer.Option()] = False,
):
    """Human-only resolution after the dedicated workspace is natively stopped."""
    from jobs.common.agents.action_models import AgentKernelReconcile

    request = AgentKernelReconcile.model_validate(
        {
            "request_sha256": request_sha256,
            "confirm_stopped_session": confirm_stopped_session,
        }
    )
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "resolve-kernel"),
            request.model_dump(mode="json"),
        )
    )


app.command("review-action")(review_edit)
app.command("approve-action")(approve_edit)
app.command("reject-action")(reject_edit)
app.command("action-receipt")(edit_receipt)


@app.command("prepare-run")
def prepare_run(connection: Path, approval: str, destination: Path):
    """Retain a stable local intent for one exact owner-allowlisted research request."""
    from jobs.common.agents.action_models import AgentActionPrepare, AgentRunSubmission

    client = Client(connection)
    policy = client.connection.grant.policy
    selected_approval = next((a for a in policy.runs if a.id == approval), None)
    if "run.submit" not in policy.capabilities or selected_approval is None:
        raise ValueError("choose one exact approved synthetic run")
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=client.connection.grant.binding.version,
        data=AgentRunSubmission(approval=approval, request=selected_approval.request),
    )
    saved = write_private(destination, request)
    emit({"state": "prepared", "id": request.id, "path": str(saved)})


@app.command("propose-run")
def propose_run(connection: Path, intent: Path):
    from jobs.common.agents.action_models import AgentActionPrepare, AgentRunSubmission

    request = load(intent, AgentActionPrepare)
    if not isinstance(request.data, AgentRunSubmission):
        raise ValueError("choose an exact durable run intent")
    emit(Client(connection).propose(request))


@app.command("perform-run")
def perform_run(connection: Path, identifier: str):
    emit(Client(connection).perform(identifier))


@app.command("resolve-run")
def resolve_run(
    project: str,
    identifier: str,
    request_sha256: Annotated[str, typer.Option()],
    execution: Annotated[str, typer.Option()],
):
    """Human-only exact provider readback; never retry or cancel a submission."""
    from jobs.common.agents.action_models import AgentRunReconcile

    request = AgentRunReconcile(request_sha256=request_sha256, execution=execution)
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "resolve-run"),
            request.model_dump(mode="json"),
        )
    )


@app.command("prepare-repository")
def prepare_repository(connection: Path, metadata: Path, destination: Path):
    """Prepare exact retained source exports for one approved repository/path set."""
    from jobs.common.agents.action_models import (
        AgentActionPrepare,
        AgentRepositoryFile,
        AgentRepositoryMetadata,
        AgentRepositoryProposal,
    )

    client = Client(connection)
    scope = client.connection.grant.policy.repository
    if "repo.propose" not in client.connection.grant.policy.capabilities or scope is None:
        raise ValueError("choose an explicitly approved synthetic repository connection")
    draft = load(metadata, AgentRepositoryMetadata)
    pins = {p.path: p for p in scope.paths}
    files = []
    for path in draft.paths:
        pin = pins.get(path)
        if pin is None:
            raise ValueError("repository path is outside its approved scope")
        source = client.source(pin.source_path)
        files.append(
            AgentRepositoryFile.model_validate(
                pin.model_dump(mode="json")
                | {
                    "source_sha256": source["source_sha256"],
                    "content": source["content"],
                }
            )
        )
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=client.connection.grant.binding.version,
        data=AgentRepositoryProposal(
            repository=scope.repository,
            base_commit=scope.base_commit,
            title=draft.title,
            description=draft.description,
            files=tuple(files),
        ),
    )
    saved = write_private(destination, request)
    emit({"state": "prepared", "id": request.id, "path": str(saved)})


@app.command("propose-repository")
def propose_repository(connection: Path, intent: Path):
    from jobs.common.agents.action_models import AgentActionPrepare, AgentRepositoryProposal

    request = load(intent, AgentActionPrepare)
    if not isinstance(request.data, AgentRepositoryProposal):
        raise ValueError("choose an exact scoped repository intent")
    emit(Client(connection).propose(request))


@app.command("perform-repository")
def perform_repository(connection: Path, identifier: str):
    emit(Client(connection).perform(identifier))


@app.command("resolve-repository")
def resolve_repository(
    project: str,
    identifier: str,
    request_sha256: Annotated[str, typer.Option()],
    pull_request: Annotated[int, typer.Option()],
):
    """Human-only readback of one existing exact draft; no retry or compensating writes."""
    from jobs.common.agents.action_models import AgentRepositoryReconcile

    request = AgentRepositoryReconcile(request_sha256=request_sha256, pull_request=pull_request)
    emit(
        human_request(
            selected(project),
            "POST",
            action_path(project, identifier, "resolve-repository"),
            request.model_dump(mode="json"),
        )
    )
