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


@pytest.mark.parametrize("component", ["generations", "1", "source", "state", "study.ipynb"])
def test_generation_cannot_follow_a_persisted_link_outside_its_home(tmp_path, component):
    from jobs.common.collaboration.broker import CollaborationBroker
    from jobs.common.collaboration.models import Document

    home = tmp_path / "home"
    home.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_bytes(b"unchanged")
    relative = {
        "generations": "generations",
        "1": "generations/1",
        "source": "generations/1/source",
        "state": "generations/1/state",
        "study.ipynb": "generations/1/source/study.ipynb",
    }[component]
    link = home / relative
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(sentinel if component == "study.ipynb" else outside)
    doc = Document(
        id="study", hub="test", owner="alice", uid=100101, policy_id="v1", filename="study.ipynb"
    )
    service = object.__new__(CollaborationBroker)
    with pytest.raises(WorkspaceError, match="unsafe collaboration generation"):
        service.initialize_generation(doc, home, b"{}")
    assert list(outside.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"unchanged"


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


def test_unchanged_snapshot_does_not_renew_source_idle_activity(tmp_path):
    pytest.importorskip("jupyter_server_ydoc")
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from jobs.common.collaboration.server import consistent_source

    model = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("answer=42\n")])
    raw = notebook(json.dumps(model).encode())
    path = tmp_path / "study.ipynb"
    path.write_bytes(raw)
    before = path.stat().st_mtime_ns
    save = AsyncMock(side_effect=AssertionError("unchanged source must not be rewritten"))
    room = SimpleNamespace(
        _document=SimpleNamespace(aget=AsyncMock(return_value=model)), _maybe_save_document=save
    )
    assert asyncio.run(consistent_source(room, path)) == raw
    assert path.stat().st_mtime_ns == before
    save.assert_not_called()


def test_presence_attributes_authentically_and_ignores_foreign_updates_and_relays():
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
    user = json.loads(decoded.read_var_string())["user"]
    assert user["name"] == user["username"] == "bob"
    relayed = presence(wire, "alice", object(), owners)
    assert Decoder(read_message(relayed[1:])).read_var_uint() == 0
    assert owners == {123: connection}


def test_origin_uses_trusted_public_url_across_the_private_proxy(monkeypatch):
    pytest.importorskip("jupyter_server_ydoc")
    from types import SimpleNamespace

    from jobs.common.collaboration import server

    monkeypatch.setenv("JUPYTERHUB_PUBLIC_URL", "https://rtc-study.example/user/rtc_study/")
    monkeypatch.setattr(server, "safe_event", lambda *_: None)
    socket = object.__new__(server.GuardedSocket)
    socket.request = SimpleNamespace(host="172.18.0.2:8888", protocol="http")
    assert socket.check_origin("https://rtc-study.example")
    assert not socket.check_origin("https://private-alice.example")
    assert not socket.check_origin("http://rtc-study.example")
    assert not socket.check_origin("https://forged@rtc-study.example")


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


def test_changed_snapshot_uses_maintained_manual_save_and_cancels_pending_debounce(tmp_path):
    from types import MethodType, SimpleNamespace

    from jupyter_server_ydoc.rooms import DocumentRoom

    from jobs.common.collaboration.server import consistent_source

    model = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("answer=43\n")])
    raw = notebook(json.dumps(model).encode())
    path = tmp_path / "study.ipynb"
    path.write_bytes(notebook(json.dumps(nbformat.v4.new_notebook()).encode()))

    async def run():
        old = asyncio.create_task(asyncio.sleep(30))
        await asyncio.sleep(0)

        async def get():
            return model

        async def flush(previous, save_now=False):
            assert previous is old and save_now
            previous.cancel()
            await asyncio.sleep(0)
            path.write_bytes(raw)

        room = SimpleNamespace(
            _document=SimpleNamespace(aget=get),
            _saving_document=old,
            _update_lock=asyncio.Lock(),
            _maybe_save_document=flush,
        )
        room._save_to_disc = MethodType(DocumentRoom._save_to_disc, room)
        assert await consistent_source(room, path) == raw
        assert old.cancelled()

    asyncio.run(run())
