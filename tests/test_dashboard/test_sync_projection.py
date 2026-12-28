"""Real Hub ORM projection preserves peer grants and rejects privilege drift."""

import pytest
from jupyterhub import orm, roles

from jobs.common.dashboard.hub import apply_synchronization
from jobs.common.workspaces.models import WorkspaceError


class Users:
    def __getitem__(self, person):
        return person


@pytest.fixture
def projection(tmp_path):
    db = orm.new_session_factory("sqlite:///" + str(tmp_path / "hub.sqlite"))()
    for spec in roles.get_default_roles():
        roles.create_role(db, spec)
    for i in range(10):
        db.add(orm.User(name="human-" + str(i)))
    db.commit()
    records = [("app-" + str(i), "human-" + str(i), True) for i in range(10)]
    apply_synchronization(db, Users(), records)
    yield db, records
    db.close()


def test_repeated_projection_retains_scoped_roles_and_applies_only_current_membership(projection):
    db, records = projection
    for _ in range(3):
        apply_synchronization(db, Users(), records)
    updated = [(app, human, app != "app-4") for app, human, _ in records]
    apply_synchronization(db, Users(), updated)
    for i in range(10):
        group = orm.Group.find(db, "dash-app-" + str(i))
        assert [person.name for person in group.users] == ([] if i == 4 else ["human-" + str(i)])
        assert len(group.roles) == 1
        assert group.roles[0].scopes == ["access:servers!server=app-" + str(i) + "/"]
    apply_synchronization(db, Users(), records)
    assert [p.name for p in orm.Group.find(db, "dash-app-4").users] == ["human-4"]


@pytest.mark.parametrize("drift", ["admin", "group", "role", "group_role"])
def test_projection_rejects_privilege_drift_without_committing_partial_revocation(
    projection, drift
):
    db, records = projection
    bot = orm.User.find(db, "app-9")
    if drift == "admin":
        bot.admin = True
    elif drift == "group":
        group = orm.Group(name="unexpected")
        db.add(group)
        bot.groups.append(group)
    elif drift == "role":
        roles.grant_role(db, bot, "admin", commit=False)
    else:
        roles.grant_role(db, orm.Group.find(db, "dash-app-9"), "admin", commit=False)
    db.commit()
    updated = [(app, human, False) for app, human, _ in records]
    with pytest.raises(WorkspaceError, match="privilege drift"):
        apply_synchronization(db, Users(), updated)
    assert [p.name for p in orm.Group.find(db, "dash-app-0").users] == ["human-0"]


def test_projection_restricts_widened_access_role_and_handles_missing_human(projection):
    db, records = projection
    role = orm.Role.find(db, "dash-app-3-access")
    role.scopes = ["access:servers"]
    db.delete(orm.User.find(db, "human-5"))
    db.commit()
    apply_synchronization(db, Users(), records)
    assert orm.Role.find(db, "dash-app-3-access").scopes == ["access:servers!server=app-3/"]
    assert not orm.Group.find(db, "dash-app-5").users
