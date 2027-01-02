"""Actual root Linux/ext4 controller edits and recovery; synthetic files only."""

import hashlib
import json
import os
import platform
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import psycopg
import pytest

from jobs.common.agents.action_models import AgentActionApproval, AgentActionReconcile
from jobs.common.agents.actions import Actions
from jobs.common.agents.executor import Executor
from jobs.common.agents.store import Registry as AgentRegistry
from jobs.common.projects.models import ProjectConflict, ProjectError
from jobs.common.workspaces import archive
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.storage import Homes
from jobs.common.workspaces.store import Registry
from tests.test_agents.test_actions import prepared

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_AGENT_LINUX") != "1",
        reason="explicit owned root Linux controller fixture required",
    ),
]


@pytest.fixture
def managed_home(agents):
    assert platform.system() == "Linux" and os.geteuid() == 0
    f = agents
    user = f["workspace_users"]["alice"]
    homes = Homes(f["config"].root)
    limit = f["workspace_policy"].home_bytes
    path, created = homes.ensure(user, limit)
    assert created
    try:
        archive.restore(f["source"], user.username, path, user.uid)
        yield f, path
    finally:
        homes.destroy_fixture(user, limit)
        assert not path.parent.exists()


def approve(f, receipt, actions):
    return actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )


@pytest.mark.parametrize("notebook", [False, True])
def test_actual_conditional_edit_retains_exact_checkpoint_and_receipt(managed_home, notebook):
    f, home = managed_home
    token, request, receipt, _, _ = prepared(f)
    actions = Actions(f["service"])
    if notebook:
        actions.reject(
            "alice",
            "test_project",
            receipt.id,
            AgentActionApproval(request_sha256=receipt.request_sha256),
        )
        source = f["service"].source(token, "study.ipynb")
        value = json.loads(source.content)
        value["cells"][0]["source"] = "answer = 43\n"
        import uuid

        request = request.model_copy(
            update={
                "id": uuid.uuid4().hex,
                "data": request.data.model_copy(
                    update={
                        "path": "study.ipynb",
                        "expected_sha256": source.source_sha256,
                        "content": json.dumps(value),
                    }
                ),
            }
        )
        receipt = actions.prepare(token, request)
    assert actions.prepare(token, request) == receipt
    assert (home / request.data.path).read_text() != request.data.content
    approve(f, receipt, actions)
    result = actions.perform(token, receipt.id)
    assert result.state == "complete"
    assert (home / request.data.path).read_text() == request.data.content
    with Registry(f["config"], f["controller_env"]) as native:
        raw = native.payload("alice", result.result["checkpoint_id"])
    assert hashlib.sha256(raw).hexdigest() == result.result["checkpoint_sha256"]
    assert archive.decode(raw, "alice")[request.data.path] == request.data.content.encode()
    assert actions.human("alice", "test_project", receipt.id).receipt == result
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert f["owner"].execute("SELECT count(*) FROM workspace_checkpoint").fetchone() == (2,)


@pytest.mark.parametrize("expired", [False, True])
def test_unknown_after_rename_requires_human_observation_and_never_replays(managed_home, expired):
    f, home = managed_home
    token, request, receipt, _, _ = prepared(f)

    class LostCheckpoint(Executor):
        def checkpoint(self, *args):
            raise OSError("synthetic failure after rename before checkpoint commit")

    actions = Actions(f["service"], executor=LostCheckpoint(f["service"]))
    approve(f, receipt, actions)
    result = actions.perform(token, receipt.id)
    assert result.state == "uncertain"
    assert (home / request.data.path).read_text() == request.data.content
    assert actions.perform(token, receipt.id).state == "uncertain"
    with (
        Registry(
            f["config"].model_copy(update={"agent_bridge": False}), f["controller_env"]
        ) as native,
        pytest.raises(WorkspaceError, match="reconciliation"),
    ):
        native.claim("alice")
    if expired:
        from tests.test_publication.test_native import store

        publication = (
            f["owner"]
            .execute("SELECT publication_id FROM agent_action WHERE id=%s", (receipt.id,))
            .fetchone()[0]
        )
        f["owner"].execute(
            "UPDATE publication_record SET expires_at=clock_timestamp()-interval '1 second' "
            "WHERE id=%s",
            (publication,),
        )
        f["owner"].execute(
            "UPDATE agent_grant SET expires_at=clock_timestamp()-interval '1 second'"
        )
        f["owner"].commit()
        with store(f, "ops") as operator:
            assert operator.purge(publication, dry_run=False) == "legal_hold"
    # Native insertion is fenced even without the Python claim helper.
    with (
        AgentRegistry(f["config"], f["controller_env"]) as native,
        pytest.raises(psycopg.errors.SerializationFailure),
    ):
        native.db.execute(
            "INSERT INTO workspace_session SELECT replace(gen_random_uuid()::text,'-',''),"
            "username,hub,policy_id,created_at,deadline,'starting',NULL,NULL,NULL,NULL "
            "FROM workspace_session WHERE id=%s",
            (f["session"]["id"],),
        )
    actions.executor = Executor(f["service"])
    observation = actions.observe("alice", "test_project", receipt.id)
    with pytest.raises(ProjectConflict):
        actions.reconcile(
            "alice",
            "test_project",
            receipt.id,
            AgentActionReconcile(request_sha256=receipt.request_sha256, observed_sha256="a" * 64),
        )
    recovered = actions.reconcile(
        "alice",
        "test_project",
        receipt.id,
        AgentActionReconcile(
            request_sha256=receipt.request_sha256, observed_sha256=observation.observed_sha256
        ),
    )
    assert recovered.state == "complete"
    assert recovered.result["code"] == "human_confirmed_edit"
    assert (home / request.data.path).read_text() == request.data.content
    assert f["owner"].execute("SELECT count(*) FROM workspace_checkpoint").fetchone() == (2,)
    with Registry(f["config"], f["controller_env"]) as native:
        assert native.claim("alice")["status"] == "starting"


def test_live_file_conflict_is_failed_without_overwrite(managed_home):
    f, home = managed_home
    token, request, receipt, _, _ = prepared(f)
    actions = Actions(f["service"])
    approve(f, receipt, actions)
    other = "# Synthetic independent human change.\nanswer = 99\n"
    (home / request.data.path).write_text(other)
    result = actions.perform(token, receipt.id)
    assert result.state == "failed" and result.result["code"] == "precondition_changed"
    assert (home / request.data.path).read_text() == other
    assert f["owner"].execute("SELECT count(*) FROM workspace_checkpoint").fetchone() == (1,)


def test_lost_success_reply_keeps_committed_checkpoint_and_receipt(managed_home):
    f, home = managed_home
    token, request, receipt, _, _ = prepared(f)

    class LostReply(Executor):
        def perform(self, *args, **kwargs):
            super().perform(*args, **kwargs)
            raise TimeoutError("synthetic response loss after committed success")

    actions = Actions(f["service"], executor=LostReply(f["service"]))
    approve(f, receipt, actions)
    with pytest.raises(ProjectConflict):
        actions.perform(token, receipt.id)
    retained = actions.human("alice", "test_project", receipt.id).receipt
    assert retained.state == "complete"
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert (home / request.data.path).read_text() == request.data.content
    assert f["owner"].execute("SELECT count(*) FROM workspace_checkpoint").fetchone() == (2,)


def test_recovery_waits_for_worker_fence_and_cannot_clear_a_future_write(managed_home):
    f, home = managed_home
    token, request, receipt, _, _ = prepared(f)
    entered, release = Event(), Event()

    class DelayedCheckpoint(Executor):
        def checkpoint(self, *args):
            entered.set()
            assert release.wait(10)
            return super().checkpoint(*args)

    actions = Actions(f["service"], executor=DelayedCheckpoint(f["service"]))
    approve(f, receipt, actions)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            running = pool.submit(actions.perform, token, receipt.id)
            assert entered.wait(10)
            recovery = pool.submit(
                Actions(f["service"]).observe, "alice", "test_project", receipt.id
            )
            release.set()
            assert running.result(15).state == "complete"
            with pytest.raises(ProjectConflict):
                recovery.result(15)
    finally:
        release.set()
    assert (home / request.data.path).read_text() == request.data.content
    assert f["owner"].execute("SELECT count(*) FROM workspace_checkpoint").fetchone() == (2,)


def test_packaged_human_edit_journey_uses_actual_linux_filesystem(
    managed_home, monkeypatch, tmp_path
):
    import asyncio
    import sys
    import zipfile
    from pathlib import Path

    from jobs.common.agents.models import Connection
    from tests.test_agents.http_fixture import server

    directory = os.environ.get("JARVIS_TEST_AGENT_WHEEL_DIRECTORY")
    if not directory:
        pytest.skip("explicit built wheel required for packaged Linux journey")
    f, home = managed_home
    token, _, _, _, _ = prepared(f)
    grant = f["service"].context(token).grant
    wheels = tuple(Path(directory).resolve().glob("*.whl"))
    assert len(wheels) == 1
    extracted = tmp_path / "wheel"
    with zipfile.ZipFile(wheels[0]) as archive_file:
        archive_file.extractall(extracted)
    empty = tmp_path / "empty"
    empty.mkdir()
    human, connection, content, draft = [
        tmp_path / name for name in ["human.json", "connection.json", "proposed.py", "draft.json"]
    ]
    human.write_text("synthetic-packaged-human-edit")
    content.write_text("# Synthetic approved file edit.\nanswer = 45\n")
    for path in (human, content):
        path.chmod(0o600)
    script = """
import sys
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
import ctl
assert Path(ctl.__file__).resolve().is_relative_to(Path(sys.path[0]).resolve())
from ctl.main import main
main()
"""

    async def journey():
        async with server(f, monkeypatch, human_token=human.read_text()) as origin:
            connection.write_text(
                Connection(origin=origin, token=token, grant=grant).model_dump_json()
            )
            connection.chmod(0o600)
            env = dict(os.environ) | {
                "RP_WORKSPACE_URL": origin,
                "RP_WORKSPACE_TOKEN_FILE": str(human),
            }

            async def invoke(*args):
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-I",
                    "-c",
                    script,
                    str(extracted),
                    "projects",
                    "agents",
                    *args,
                    cwd=empty,
                    env=env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), 35)
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
                assert process.returncode == 0, stderr.decode()
                assert (
                    token.encode() not in stdout + stderr
                    and human.read_bytes() not in stdout + stderr
                )
                return json.loads(stdout)

            intent = await invoke(
                "prepare-edit", str(connection), "study.py", str(content), str(draft)
            )
            proposal = await invoke("propose-edit", str(connection), str(draft))
            review = await invoke("review-edit", "test_project", intent["id"])
            assert review["proposal"]["data"]["content"] == content.read_text()
            await invoke(
                "approve-edit",
                "test_project",
                intent["id"],
                "--request-sha256",
                proposal["request_sha256"],
            )
            complete = await invoke("perform-edit", str(connection), intent["id"])
            assert complete["state"] == "complete"
            assert (home / "study.py").read_bytes() == content.read_bytes()
            receipt = await invoke("review-edit", "test_project", intent["id"])
            assert receipt["receipt"] == complete

    asyncio.run(journey())
