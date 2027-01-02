"""Batch Hub ORM projections on the Hub thread, using plain native records."""

from jobs.common.workspaces.models import WorkspaceError


def apply(db, users, records):
    """Project fresh native grants without repeated ORM expiration on the Hub loop."""
    from jupyterhub import orm, roles
    from sqlalchemy.orm import selectinload

    names = {name for account, _, members in records for name in (account, *members)}
    group_names = {name for _, name, _ in records}
    try:
        people = {
            person.name: person
            for person in db.query(orm.User)
            .filter(orm.User.name.in_(names))
            .options(selectinload(orm.User.groups), selectinload(orm.User.roles))
            .populate_existing()
        }
        groups = {
            group.name: group
            for group in db.query(orm.Group)
            .filter(orm.Group.name.in_(group_names))
            .options(selectinload(orm.Group.roles), selectinload(orm.Group.users))
            .populate_existing()
        }
        access_roles = {
            role.name: role
            for role in db.query(orm.Role)
            .filter(orm.Role.name.in_({name + "-access" for name in group_names}))
            .populate_existing()
        }
        for account, group_name, members in records:
            bot = people.get(account)
            if bot is None:
                bot = orm.User(name=account)
                db.add(bot)
                db.flush()
                roles.assign_default_roles(db, bot)
                people[account] = bot
            if bot.admin or bot.groups or any(role.name != "user" for role in bot.roles):
                raise WorkspaceError("service account privilege drift")
            users[bot]
            group = groups.get(group_name)
            if group is None:
                group = orm.Group(name=group_name)
                db.add(group)
                db.flush()
            role_name = group_name + "-access"
            expected = [f"access:servers!server={account}/"]
            role = access_roles.get(role_name)
            if role is None or role.scopes != expected or role.description is not None:
                role = roles.create_role(db, {"name": role_name, "scopes": expected}, commit=False)
                db.flush()
            roles.grant_role(db, group, role, commit=False)
            if any(other.id != role.id for other in group.roles):
                raise WorkspaceError("service group privilege drift")
            desired = [people[name] for name in members if name in people]
            if {person.id for person in group.users} != {person.id for person in desired}:
                group.users = desired
        # Commit one projection of the current native records. Every HTTP and
        # socket permission check still reads native authority independently.
        db.commit()
    except Exception:
        db.rollback()
        raise
