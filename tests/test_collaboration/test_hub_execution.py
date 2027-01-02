"""Real Hub ORM projection stays on-loop and batches current editor membership."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

pytest.importorskip("oauthenticator")

from jupyterhub import orm, roles
from sqlalchemy import event

from jobs.common.collaboration import hub


def test_native_records_are_off_loop_but_hub_orm_projection_owns_its_thread_and_batches(
    tmp_path, monkeypatch, record_property
):
    main = threading.get_ident()
    db = orm.new_session_factory("sqlite:///" + str(tmp_path / "hub.sqlite"))()
    for spec in roles.get_default_roles():
        roles.create_role(db, spec)
    for name in ("alice", "bob"):
        db.add(orm.User(name=name))
    db.commit()
    records = [
        (SimpleNamespace(id="study" + str(i), username="room-" + str(i)), ["alice", "bob"])
        for i in range(20)
    ]
    reads, statements = [], []

    def native():
        assert threading.get_ident() != main
        reads.append(threading.get_ident())
        return [(doc, list(names)) for doc, names in records]

    def on_sql(conn, cursor, statement, parameters, context, many):
        assert threading.get_ident() == main, "Hub ORM connection escaped its owner"
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    class Users:
        def __getitem__(self, person):
            assert threading.get_ident() == main
            return person

    monkeypatch.setattr(hub, "synchronization_records", native)
    event.listen(db.bind, "before_cursor_execute", on_sql)
    try:
        asyncio.run(hub.synchronize(db, Users()))
        records = [(doc, ["alice"] if i != 5 else []) for i, (doc, _) in enumerate(records)]
        statements.clear()
        asyncio.run(hub.synchronize(db, Users()))
        twenty = len(statements)
        record_property("warm_projection_selects_for_20_rooms", twenty)
        records.extend(
            (SimpleNamespace(id="study" + str(i), username="room-" + str(i)), ["alice"])
            for i in range(20, 40)
        )
        asyncio.run(hub.synchronize(db, Users()))
        statements.clear()
        asyncio.run(hub.synchronize(db, Users()))
        forty = len(statements)
        record_property("warm_projection_selects_for_40_rooms", forty)
        # Include maintained ORM health/eager-loading queries. Doubling rooms
        # must not reintroduce a per-room SELECT/commit pattern.
        assert len(reads) == 4 and twenty <= 20 and forty <= twenty + 2
        for i in range(40):
            group = orm.Group.find(db, "rtc-study" + str(i))
            assert [person.name for person in group.users] == (["alice"] if i != 5 else [])
            assert len(group.roles) == 1
            assert group.roles[0].scopes == [f"access:servers!server=room-{i}/"]
    finally:
        event.remove(db.bind, "before_cursor_execute", on_sql)
        db.close()
