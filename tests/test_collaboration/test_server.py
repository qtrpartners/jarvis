"""Source bounds, protocol identities and the authoritative update barrier."""

import asyncio
import json

import nbformat
import pytest

from jobs.common.collaboration.models import notebook
from jobs.common.workspaces.models import WorkspaceError


@pytest.mark.parametrize("raw", [b"[]", b"null", b"{}", b"broken", b"x" * 4_000_001])
def test_invalid_or_oversized_source_fails_closed(raw):
    with pytest.raises(WorkspaceError):
        notebook(raw)


def test_source_normalizes_disk_and_crdt_representation_without_execution_outputs():
    model = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(
                "answer=42\n",
                execution_count=1,
                outputs=[nbformat.v4.new_output("stream", name="stdout", text="private output")],
            )
        ]
    )
    raw = notebook(json.dumps(model).encode())
    model.cells[0].source = ["answer=42", "\n"]
    model.cells[0].metadata.trusted = True
    assert notebook(json.dumps(model).encode()) == raw
    value = json.loads(raw)
    assert value["cells"][0]["execution_count"] is None
    assert value["cells"][0]["outputs"] == []


def test_actual_contents_save_roundtrip_and_file_boundary(tmp_path, monkeypatch):
    pytest.importorskip("jupyter_server_ydoc")
    from nbformat.sign import NotebookNotary
    from tornado.web import HTTPError

    from jobs.common.collaboration.server import SingleNotebookContents

    for key, value in {
        "RP_COLLABORATION_ID": "study",
        "RP_COLLABORATION_EPOCH": "1",
        "RP_COLLABORATION_FILENAME": "study.ipynb",
        "JUPYTERHUB_USER": "rtc_study",
    }.items():
        monkeypatch.setenv(key, value)
    source = tmp_path / "source"
    source.mkdir()
    raw = notebook(
        json.dumps(
            nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("answer=42\n")])
        ).encode()
    )
    (source / "study.ipynb").write_bytes(raw)
    manager = SingleNotebookContents(root_dir=str(source))
    (tmp_path / "notary").mkdir()
    manager.notary = NotebookNotary(data_dir=str(tmp_path / "notary"))

    async def run():
        loaded = await manager.get("study.ipynb")
        assert notebook(json.dumps(loaded["content"]).encode()) == raw
        await manager.save(loaded, "study.ipynb")
        assert notebook((source / "study.ipynb").read_bytes()) == raw
        listing = await manager.get("")
        assert [f["path"] for f in listing["content"]] == ["study.ipynb"]
        for path in ("../state/updates.db", ".secret", "other.ipynb"):
            with pytest.raises(HTTPError):
                await manager.get(path)

    asyncio.run(run())


def test_presence_uses_authenticated_identity_and_rejects_peer_client_id():
    pytest.importorskip("jupyter_server_ydoc")
    from pycrdt import Decoder, Encoder, create_awareness_message, read_message

    from jobs.common.collaboration.server import presence

    encoder = Encoder()
    for value in (1, 123, 1):
        encoder.write_var_uint(value)
    encoder.write_var_string(json.dumps({"user": {"name": "forged_owner"}}))
    wire = create_awareness_message(encoder.to_bytes())
    owners = {}
    connection = object()
    verified = presence(wire, "bob", connection, owners)
    decoded = Decoder(read_message(verified[1:]))
    assert [decoded.read_var_uint() for _ in range(3)] == [1, 123, 1]
    assert json.loads(decoded.read_var_string())["user"]["name"] == "bob"
    with pytest.raises(ValueError, match="collision"):
        presence(wire, "alice", object(), owners)


def test_barrier_waits_for_prior_updates_and_blocks_later_updates(monkeypatch):
    pytest.importorskip("jupyter_server_ydoc")
    from jobs.common.collaboration import server

    async def permit(_):
        return {"actor": "alice"}

    monkeypatch.setattr(server, "permit", permit)

    async def run():
        socket = object.__new__(server.GuardedSocket)
        socket._message_queue = asyncio.Queue()
        barrier = server.Barrier()
        await socket._message_queue.put(b"earlier")
        await socket._message_queue.put(barrier)
        await socket._message_queue.put(b"later")
        assert await socket.__anext__() == b"earlier"
        next_message = asyncio.create_task(socket.__anext__())
        await asyncio.wait_for(barrier.reached.wait(), timeout=1)
        assert not next_message.done()
        barrier.release.set()
        assert await asyncio.wait_for(next_message, timeout=1) == b"later"

    asyncio.run(run())


def test_room_handler_preserves_normal_individual_authentication(monkeypatch):
    pytest.importorskip("jupyterhub")
    from types import SimpleNamespace

    from jupyterhub.apihandlers.base import APIHandler

    from jobs.common.collaboration.hub import CollaborationHandler

    called = []

    async def ordinary(self, user, force=False):
        called.append((user.name, force))
        return user

    monkeypatch.setattr(APIHandler, "refresh_auth", ordinary)
    handler = object.__new__(CollaborationHandler)
    user = SimpleNamespace(name="alice")
    assert asyncio.run(handler.refresh_auth(user, force=True)) is user
    assert called == [("alice", True)]


def test_room_log_filter_drops_freeform_source_and_exception_text():
    pytest.importorskip("jupyter_server_ydoc")
    import logging

    from jobs.common.collaboration.server import RoomLogFilter

    record = logging.LogRecord(
        "rtc",
        logging.ERROR,
        __file__,
        1,
        "unsafe %s",
        ("SOURCE_SENTINEL",),
        (RuntimeError, RuntimeError("EXCEPTION_SENTINEL"), None),
    )
    assert RoomLogFilter().filter(record)
    text = logging.Formatter().format(record)
    assert "SENTINEL" not in text and "RuntimeError" in text
