"""Measure the isolated warm Hub projection; requires the workspace extra."""

import cProfile
import json
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

from jupyterhub import orm, roles
from sqlalchemy import event

from jobs.common.dashboard.hub import apply_synchronization

temporary = tempfile.TemporaryDirectory(prefix="jarvis-dash005-orm-")
root = Path(temporary.name)
factory = orm.new_session_factory("sqlite:///" + str(root / "hub.sqlite"))
db = factory()
for spec in roles.get_default_roles():
    roles.create_role(db, spec)
for i in range(10):
    human = orm.User(name="profile-human-" + str(i))
    db.add(human)
db.commit()


class Users:
    def __getitem__(self, bot):
        return bot


records = [("profile-app-" + str(i), "profile-human-" + str(i), True) for i in range(10)]
users = Users()
apply_synchronization(db, users, records)
counts = Counter()


def statement(conn, cursor, query, parameters, context, executemany):
    counts[query.lstrip().split()[0].lower()] += 1


event.listen(db.bind, "before_cursor_execute", statement)
event.listen(db, "after_commit", lambda session: counts.update(["commits"]))
seconds = []
profiler = cProfile.Profile()
profiler.enable()
for _ in range(10):
    start = time.perf_counter()
    apply_synchronization(db, users, records)
    seconds.append(time.perf_counter() - start)
profiler.disable()
print(
    json.dumps(
        {
            "scope": "isolated warm ten-account Hub ORM only; not native service acceptance",
            "rounds": len(seconds),
            "seconds": seconds,
            "median_seconds": statistics.median(seconds),
            "maximum_seconds": max(seconds),
            "operations": counts,
        },
        indent=2,
    )
)
db.close()
factory.kw["bind"].dispose()
temporary.cleanup()
