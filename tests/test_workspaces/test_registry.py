"""Native owner facts, concurrency, immutable recovery and explicit sharing."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from jobs.common.data_access.contracts import canonical_json
from jobs.common.resources import Admission, cost_labels
from jobs.common.workspaces import admin
from jobs.common.workspaces.archive import capture, decode
from jobs.common.workspaces.models import WorkspaceConcurrencyError, WorkspaceError
from jobs.common.workspaces.store import Registry, policy_hash

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def registry(f):
    return Registry(f["config"], f["controller_env"])


def body_for(f, tmp_path, actor, session):
    root = tmp_path / actor
    root.mkdir(exist_ok=True)
    (root / "study.py").write_text("answer = 42\n")
    (root / "private.txt").write_text("private synthetic note")
    return capture(root, actor, session, policy_hash(f["workspace_policy"]))


def test_controller_native_authority_quotas_and_immutable_owner_facts(workspace):
    f = workspace
    with registry(f) as store:
        assert store.user("alice")[0].analysis.principal == "alice"
        with pytest.raises(WorkspaceError):
            store.user("unknown")

    def claim(_):
        try:
            with registry(f) as store:
                return store.claim("alice")
        except WorkspaceError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, range(2)))
    assert sum(x is not None for x in results) == 1
    with registry(f) as store:
        store.claim("bob")
        assert len(store.sessions()) == 2
        with pytest.raises(WorkspaceConcurrencyError) as busy:
            store.claim("alice")
        assert busy.value.same_account
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            store.db.execute("UPDATE workspace_user SET uid=uid+1")
    with pytest.raises(WorkspaceError, match="cannot be replaced"):
        admin.policy(f["owner"], f["workspace_policy"].model_copy(update={"max_cpu": 3}))
    for actor in ("alice", "bob"):
        source = f["policies"][actor].governance.authority
        with (
            psycopg.connect(
                host=source.host,
                port=source.port,
                dbname=source.database,
                user=source.user,
                password="test-only-" + actor,
            ) as connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
        ):
            connection.execute("SELECT * FROM workspace_checkpoint")
    f["owner"].execute("UPDATE workspace_controller SET enabled=FALSE")
    f["owner"].commit()
    with pytest.raises(WorkspaceError), registry(f):
        pass


def test_checkpoints_native_isolation_restore_metadata_and_retention(workspace, tmp_path):
    f = workspace
    with registry(f) as store:
        session = store.claim("alice")
        body = body_for(f, tmp_path, "alice", session["id"])
        cid = store.checkpoint("alice", session["id"], body)
        assert store.latest("alice")["id"] == cid and store.payload("alice", cid) == body
        with pytest.raises(WorkspaceError):
            store.payload("bob", cid)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            store.db.execute("DELETE FROM workspace_checkpoint")
    row = (
        f["owner"]
        .execute(
            "SELECT p.lifecycle,p.sha256,p.payload FROM workspace_checkpoint c "
            "JOIN publication_record p ON p.id=c.publication_id WHERE c.id=%s",
            (cid,),
        )
        .fetchone()
    )
    f["owner"].commit()
    assert row == ("active", hashlib.sha256(body).hexdigest(), body)
    # Runtime controller cannot replace a snapshot or approved identity.
    with registry(f) as store, pytest.raises(psycopg.errors.InsufficientPrivilege):
        store.db.execute("UPDATE publication_record SET payload=NULL")
    f["owner"].execute(
        "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    with registry(f) as store, pytest.raises(WorkspaceError):
        store.user("alice")


def test_owner_approved_read_write_shares_are_scoped_and_versioned(workspace, tmp_path):
    f = workspace
    with registry(f) as store:
        session = store.claim("alice")
        raw = body_for(f, tmp_path, "alice", session["id"])
        cid = store.checkpoint("alice", session["id"], raw)
        value = json.loads(raw)
        value["files"] = {"study.py": value["files"]["study.py"]}
        selected = canonical_json(value)
        version = store.db.execute(
            "SELECT workspace_share_put(%s,%s,%s,%s,%s,%s)",
            ("rex006", "alice", "team_notes", 0, cid, selected),
        ).fetchone()[0]
        store.db.commit()
        assert version == 1
        with pytest.raises(psycopg.Error):
            store.db.execute("SELECT workspace_share_get('rex006','bob','team_notes')")
    admin.share_grant(f["owner"], "team_notes", "bob", "read")
    f["owner"].commit()
    with registry(f) as store:
        shared = bytes(
            store.db.execute("SELECT workspace_share_get('rex006','bob','team_notes')").fetchone()[
                0
            ]
        )
        store.db.commit()
        assert set(decode(shared, "alice")) == {"study.py"}
        bob = store.claim("bob")
        braw = body_for(f, tmp_path, "bob", bob["id"])
        bcid = store.checkpoint("bob", bob["id"], braw)
        with pytest.raises(psycopg.Error):
            store.db.execute(
                "SELECT workspace_share_put(%s,%s,%s,%s,%s,%s)",
                ("rex006", "bob", "team_notes", 1, bcid, braw),
            )
    admin.share_grant(f["owner"], "team_notes", "bob", "write")
    f["owner"].commit()
    with registry(f) as store:
        assert (
            store.db.execute(
                "SELECT workspace_share_put(%s,%s,%s,%s,%s,%s)",
                ("rex006", "bob", "team_notes", 1, bcid, braw),
            ).fetchone()[0]
            == 2
        )
        store.db.commit()
        with pytest.raises(psycopg.Error):
            store.db.execute(
                "SELECT workspace_share_put(%s,%s,%s,%s,%s,%s)",
                ("rex006", "bob", "team_notes", 1, bcid, braw),
            )
    admin.share_grant(f["owner"], "team_notes", "bob", "revoke")
    f["owner"].commit()
    with registry(f) as store, pytest.raises(psycopg.Error):
        store.db.execute("SELECT workspace_share_get('rex006','bob','team_notes')")


def test_policy_assignment_preserves_identity_and_cannot_change_active_workspace(workspace):
    f = workspace
    changed = f["workspace_policy"].model_copy(update={"id": "workspace_v2", "ttl_seconds": 120})
    admin.policy(f["owner"], changed)
    admin.assign_policy(f["owner"], "alice", changed.id)
    f["owner"].commit()
    with registry(f) as store:
        user, selected = store.user("alice")
        assert user.uid == 100001 and user.policy_id == selected.id == "workspace_v2"
        session = store.claim("alice")
        assert session["policy_id"] == changed.id
    with pytest.raises(WorkspaceError, match="stop"):
        admin.assign_policy(f["owner"], "alice", "workspace_v1")
    f["owner"].rollback()


def test_controller_admits_real_reservation_without_charge_update_permission(workspace):
    f = workspace
    admission = Admission(f["config"].admission, f["controller_env"])
    try:
        attempt = admission.acquire(
            "small",
            cost_labels(
                "small",
                {"RP_ENV": "dev", "RP_COST_PROJECT": "test_project", "RP_COST_OWNER": "alice"},
            ),
        )
        admission.finish(attempt, "cancelled")
        row = admission.store.execute(
            "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt WHERE id=?", (attempt,)
        ).fetchone()
        assert row[0] > 0 and row[1] > 0 and row[2] == "cancelled"
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            admission.store.execute(
                "UPDATE resource_attempt SET cpu_seconds=0 WHERE id=?", (attempt,)
            )
    finally:
        admission.close()


def test_native_identity_and_json_binding_must_remain_identical(workspace):
    f = workspace
    with pytest.raises(psycopg.errors.CheckViolation):
        f["owner"].execute(
            "UPDATE workspace_user SET binding=jsonb_set(binding,'{uid}','100002') "
            "WHERE username='alice'"
        )
    f["owner"].rollback()
    f["owner"].execute(
        "UPDATE workspace_user SET binding=jsonb_set(binding,'{uid}','100002'), "
        "binding_exact=jsonb_set(binding,'{uid}','100002')::text "
        "WHERE username='alice'"
    )
    f["owner"].commit()
    with registry(f) as store, pytest.raises(WorkspaceError, match="drift"):
        store.user("alice")
    with registry(f) as store:
        assert store.user("bob")[0].uid == 100002


def test_roundtrip_preserves_exact_approved_mapping_and_reads_native_source(workspace):
    from datetime import UTC, date, datetime

    from jobs.common.analysis import client

    f = workspace
    with registry(f) as store:
        restored, _ = store.user("alice")
    expected = f["workspace_users"]["alice"].analysis
    assert restored.analysis.model_dump_json() == expected.model_dump_json()
    env = f["env"] | {"RP_ENV": "dev", "RP_ANALYSIS_CONFIG": restored.analysis.model_dump_json()}
    table, proof = client(env).read_partition(
        "ohlcv_hourly",
        date(2026, 12, 20),
        snapshot="bars1",
        as_of=datetime(2026, 12, 20, 23, 59, tzinfo=UTC),
    )
    assert table.num_rows == 3 and proof["contract_validation"]["verified"]


def test_projection_cannot_include_an_unbound_controller_or_extra_secret(workspace):
    from pydantic import ValidationError

    from jobs.common.workspaces.models import WorkspaceUser

    value = workspace["workspace_users"]["alice"].model_dump(mode="json")
    value["secret_refs"]["REX006_CONTROLLER"] = "unbound/controller"
    with pytest.raises(ValidationError, match="extraneous"):
        WorkspaceUser.model_validate(value)


def test_revocation_requires_operator_and_preserves_other_user(workspace):
    f = workspace
    with registry(f) as store:
        store.claim("alice")
        store.claim("bob")
        with pytest.raises(psycopg.Error):
            store.revoke("bob", "alice")
    with registry(f) as store:
        store.revoke("alice", "bob")
        with pytest.raises(WorkspaceError):
            store.user("bob")
    with registry(f) as store:
        assert store.user("alice")[0].username == "alice"
        assert (
            len(store.sessions()) == 2
        )  # controller subsequently stops the revoked container; no quota refund.


def test_native_finish_lock_prevents_concurrent_stop_and_reconcile_cleanup(workspace):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from jobs.common.workspaces.broker import Broker
    from jobs.common.workspaces.store import Registry

    f = workspace
    username = f["workspace_users"]["alice"].username
    with Registry(f["config"], f["controller_env"]) as registry:
        session = registry.claim(username)
    entered, release = threading.Event(), threading.Event()
    calls = []

    class Finisher(Broker):
        def _finish_owned(self, actual, reason, *, checkpoint=True):
            calls.append((actual["id"], reason))
            entered.set()
            assert release.wait(timeout=10)
            with self.registry() as registry:
                registry.update(actual["id"], status=reason)

    service = Finisher.__new__(Finisher)
    service.config, service.env = f["config"], f["controller_env"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.finish, session, "revoked")
        assert entered.wait(timeout=10)
        assert service.finish(session, "failed") is False
        release.set()
        assert first.result(timeout=10) is True
    assert calls == [(session["id"], "revoked")]
    # A terminal marker proves cleanup finished. A stale snapshot cannot remove
    # the already destroyed network/home a second time.
    assert service.finish(session, "failed") is True
    assert calls == [(session["id"], "revoked")]


def test_native_checkpoint_and_stop_share_one_session_lock(workspace):
    import threading

    from jobs.common.workspaces.broker import Broker

    f = workspace
    username = f["workspace_users"]["alice"].username
    with registry(f) as store:
        session = store.claim(username)
        store.update(session["id"], status="running")
    entered, release = threading.Event(), threading.Event()
    stopped = []

    class Service(Broker):
        def _checkpoint_owned(self, actor, sid):
            entered.set()
            assert release.wait(timeout=10)
            return "owned-checkpoint"

        def _finish_owned(self, actual, reason, *, checkpoint=True):
            stopped.append(actual["id"])

    service = Service.__new__(Service)
    service.config, service.env = f["config"], f["controller_env"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        saving = pool.submit(service.checkpoint, username, session["id"])
        assert entered.wait(timeout=10)
        try:
            assert service.finish(session, "revoked", checkpoint=False) is False
            assert not stopped
        finally:
            release.set()
        assert saving.result(timeout=10) == "owned-checkpoint"
    assert service.finish(session, "revoked", checkpoint=False)
    assert stopped == [session["id"]]
    with pytest.raises(WorkspaceError, match="not running"):
        service.checkpoint(username, session["id"])


@pytest.mark.parametrize("stopped_while_waiting", [False, True])
def test_checkpoint_joins_periodic_lock_and_rechecks_session(workspace, stopped_while_waiting):
    import time

    from jobs.common.workspaces.broker import Broker

    f = workspace
    username = f["workspace_users"]["alice"].username
    with registry(f) as store:
        session = store.claim(username)
        store.update(session["id"], status="running")
    effects = []

    class Service(Broker):
        def _checkpoint_owned(self, actor, sid):
            effects.append((actor, sid))
            return "joined-checkpoint"

    service = Service.__new__(Service)
    service.config, service.env = f["config"], f["controller_env"]
    with ThreadPoolExecutor(max_workers=1) as pool, registry(f) as holder:
        holder.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("workspace_finish/" + service.config.hub + "/" + session["id"],),
        )
        saving = pool.submit(service.checkpoint, username, session["id"])
        end = time.monotonic() + 3
        while time.monotonic() < end:
            waiting = f["owner"].execute(
                "SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' "
                "AND NOT granted AND database=(SELECT oid FROM pg_database "
                "WHERE datname=current_database()))"
            ).fetchone()[0]
            f["owner"].commit()
            if waiting:
                break
            time.sleep(0.01)
        assert waiting and not saving.done() and effects == []
        if stopped_while_waiting:
            holder.update(session["id"], status="stopped")
        else:
            holder.db.commit()
        if stopped_while_waiting:
            with pytest.raises(WorkspaceError, match="not running"):
                saving.result(timeout=5)
            assert effects == []
        else:
            assert saving.result(timeout=5) == "joined-checkpoint"
            assert effects == [(username, session["id"])]


def test_checkpoint_lock_wait_stays_bounded(workspace):
    from contextlib import contextmanager

    from jobs.common.workspaces.broker import Broker

    f = workspace
    username = f["workspace_users"]["alice"].username
    with registry(f) as store:
        session = store.claim(username)
        store.update(session["id"], status="running")

    class Service(Broker):
        @contextmanager
        def registry(self):
            with registry(f) as store:
                store.db.execute("SET lock_timeout='100ms'")
                yield store

        def _checkpoint_owned(self, *_):
            pytest.fail("contended checkpoint must not touch the filesystem")

    service = Service.__new__(Service)
    service.config, service.env = f["config"], f["controller_env"]
    with registry(f) as holder:
        holder.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("workspace_finish/" + service.config.hub + "/" + session["id"],),
        )
        with pytest.raises(WorkspaceError, match="checkpoint is busy"):
            service.checkpoint(username, session["id"])


def test_revocation_between_reconcile_checks_preserves_healthy_peer(workspace):
    from types import SimpleNamespace

    from jobs.common.workspaces.broker import Broker

    f = workspace
    users = f["workspace_users"]
    sessions = []
    with registry(f) as store:
        for user in users.values():
            session = store.claim(user.username)
            store.update(session["id"], status="running", container=user.username)
            sessions.append(session)
    removed, finished, reads = [], [], {}
    containers = {
        user.username: SimpleNamespace(
            reload=lambda: None,
            attrs={"State": {"Running": True}},
            labels={"jarvis.workspace.kind": "server"},
            remove=lambda force, name=user.username: removed.append(name),
        )
        for user in users.values()
    }

    class Service(Broker):
        def identity(self, username):
            reads[username] = reads.get(username, 0) + 1
            if username == users["bob"].username and reads[username] == 2:
                f["owner"].execute(
                    "UPDATE workspace_user SET enabled=FALSE WHERE username=%s", (username,)
                )
                f["owner"].commit()
            return super().identity(username)

        def checkpoint(self, username, sid):
            return None

        def _finish_owned(self, actual, reason, *, checkpoint=True):
            finished.append((actual["username"], reason))

    service = Service.__new__(Service)
    service.config, service.env = f["config"], f["controller_env"]
    service.client = SimpleNamespace(
        containers=SimpleNamespace(get=containers.__getitem__, list=lambda **_: containers.values())
    )
    service.homes = SimpleNamespace(inspect=lambda *_: None)
    service.reconcile()
    assert finished == [(users["bob"].username, "revoked")]
    assert not removed
    with registry(f) as store:
        remaining = store.sessions()
    assert [session["username"] for session in remaining] == [users["alice"].username]
