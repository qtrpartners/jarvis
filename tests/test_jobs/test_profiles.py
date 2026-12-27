"""Profile drift, accelerator admission and bounded interactive lifecycle contracts."""

from __future__ import annotations

import hashlib
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from jobs.common import managed_compute, profiles
from jobs.common.resources import Admission, AdmissionConfig, ResourceError, cost_labels


def identity(profile="core", **updates):
    packages = {name: "1" for name in profiles.POLICY["profiles"][profile]["required"]}
    return profiles.ProfileIdentity.model_validate(
        dict(
            profile=profile,
            cloud="gcp",
            architecture="amd64",
            policy_hash=profiles.digest(profiles.POLICY),
            lock_hash="a" * 64,
            inventory=packages,
            inventory_hash=profiles.digest(packages),
        )
        | updates
    )


def test_profile_identity_rejects_drift_and_unsupported_targets(tmp_path, monkeypatch):
    for change in ({"policy_hash": "b" * 64}, {"inventory_hash": "c" * 64}, {"inventory": {}}):
        with pytest.raises((profiles.ProfileError, ValidationError)):
            identity(**change)
    for change in ({"cloud": "aws"}, {"cloud": "azure"}, {"architecture": "arm64"}):
        with pytest.raises((profiles.ProfileError, ValidationError)):
            identity("gpu", **change)
    pinned = identity(lock_hash=hashlib.sha256(b"locked").hexdigest())
    (tmp_path / "runtime-profile.json").write_text(pinned.model_dump_json())
    (tmp_path / "uv.lock").write_bytes(b"locked")
    monkeypatch.setattr(profiles, "architecture", lambda: "amd64")
    monkeypatch.setattr(profiles.platform, "system", lambda: "Linux")
    monkeypatch.setattr(profiles, "inventory", lambda: pinned.inventory)
    profiles.verify(pinned, root=tmp_path)
    (tmp_path / "uv.lock").write_bytes(b"changed")
    with pytest.raises(profiles.ProfileError, match="lock"):
        profiles.verify(pinned, root=tmp_path)
    (tmp_path / "uv.lock").write_bytes(b"locked")
    monkeypatch.setattr(profiles, "inventory", lambda: pinned.inventory | {"unexpected": "1"})
    with pytest.raises(profiles.ProfileError, match="installed"):
        profiles.verify(pinned, root=tmp_path)


def test_gpu_allocation_cannot_fall_back_to_cpu():
    identity("gpu").allows("gpu-l4")
    identity().allows("medium")
    for pinned, allocation in ((identity(), "gpu-l4"), (identity("gpu"), "medium")):
        with pytest.raises(profiles.ProfileError):
            pinned.allows(allocation)


def test_native_resource_visibility_never_infers_missing_limits(tmp_path, monkeypatch):
    from jobs.common.profile_qualification import allocation

    shape = {"cpu": 4, "memory_gib": 16}
    with pytest.raises(ValueError, match="unavailable"):
        allocation(shape, tmp_path)
    monkeypatch.setenv("CLOUD_RUN_JOB", "owned-qualification")
    assert allocation(shape, tmp_path) == {
        "kind": "cloud_run_execution_readback_required",
        "cpu": None,
        "memory_gib": None,
    }
    (tmp_path / "cpu.max").write_text("400000 100000")
    (tmp_path / "memory.max").write_text(str(16 * 1024**3))
    assert allocation(shape, tmp_path)["kind"] == "cgroup-v2"
    monkeypatch.delenv("CLOUD_RUN_JOB")
    (tmp_path / "cpu.max").write_text("200000 100000")
    with pytest.raises(ValueError, match="CPU limit"):
        allocation(shape, tmp_path)

    monkeypatch.setenv("CLOUD_RUN_JOB", "owned-qualification")
    (tmp_path / "cpu.max").write_text("372100 100000")
    observed = allocation(shape, tmp_path)
    assert observed["cpu"] == 3.721
    assert observed["kind"] == "cloud_run_cgroup_with_reserved_cpu_readback_required"


@pytest.mark.parametrize("profile", ["core", "quant", "ml"])
def test_profile_designated_result(profile):
    if profile != "core":
        pytest.importorskip("statsmodels")
    if profile == "ml":
        pytest.importorskip("sklearn")
    result = profiles.workload(profile)
    assert result["sum_squares"] == 204
    if profile != "core":
        assert result["slope"] == pytest.approx(2.0, abs=1e-10)
    if profile == "ml":
        assert result["prediction"] == pytest.approx(21.0, abs=1e-10)


@pytest.fixture(params=["sqlite", "postgresql"])
def managed(request, tmp_path):
    if request.param == "postgresql":
        port = os.environ.get("JARVIS_TEST_POSTGRES_PORT")
        if not port:
            pytest.skip("requires disposable native PostgreSQL")
        state = dict(
            plugin="postgresql",
            host="127.0.0.1",
            port=int(port),
            database="jarvis_test",
            user="postgres",
            sslmode="disable",
            credential_env="JARVIS_RESOURCE_TEST_AUTH",
        )
        env = {"JARVIS_RESOURCE_TEST_AUTH": '{"password":"jarvis-test-only"}'}
    else:
        state, env = dict(plugin="sqlite", path=str(tmp_path / "ledger.sqlite")), {}
    config = AdmissionConfig.model_validate(dict(state=state, initialize=True, managed=True))
    owner = Admission(config, env)
    for table in ("resource_attempt", "resource_scope"):
        owner.store.execute("DELETE FROM " + table)
    owner.store.connection.commit()
    owner.close()
    return config.model_copy(update={"initialize": False}), env


def test_gpu_contention_and_persistent_failed_charge(managed):
    config, env = managed

    def acquire(index):
        store = Admission(config, env)
        try:
            return store.acquire(
                "gpu-l4", cost_labels("gpu-l4", {"RP_COST_OWNER": f"owner-{index}"})
            )
        except ResourceError:
            return None
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        attempts = [v for v in pool.map(acquire, range(6)) if v]
    assert len(attempts) == 1
    store = Admission(config, env)
    try:
        store.finish(attempts[0], "failed")
        for status in ("cancelled", "complete"):
            trial = store.acquire("gpu-l4", cost_labels("gpu-l4", {}))
            store.finish(trial, status)
        with pytest.raises(ResourceError, match="accelerator quota"):
            store.acquire("gpu-l4", cost_labels("gpu-l4", {}))
        rows = store.store.execute("SELECT cpu_seconds,status FROM resource_attempt").fetchall()
        assert len(rows) == 3 and sum(row[0] for row in rows) == 3 * 4 * 930
    finally:
        store.close()


def test_managed_owner_and_legacy_denial(managed):
    config, env = managed
    store = Admission(config, env)
    try:
        for _ in range(2):
            store.acquire("small", cost_labels("small", {}))
        with pytest.raises(ResourceError, match="owner concurrency"):
            store.acquire("small", cost_labels("small", {}))
        # Another owner still shares the same aggregate limits.
        store.acquire("small", cost_labels("small", {"RP_COST_OWNER": "other"}))
    finally:
        store.close()
    legacy = Admission(config.model_copy(update={"managed": False}), env)
    try:
        with pytest.raises(ResourceError, match="managed schema"):
            legacy.acquire("gpu-l4", cost_labels("gpu-l4", {}))
    finally:
        legacy.close()


def test_managed_policy_change_never_reuses_old_reservations(managed):
    config, env = managed
    ledger = Admission(config, env)
    try:
        attempt = ledger.acquire("gpu-l4", cost_labels("gpu-l4", {}))
        ledger.finish(attempt, "failed")
        ledger.store.execute(
            "UPDATE resource_scope SET revision='previous-geometry' WHERE scope=?",
            ("dev:managed",),
        )
        ledger.store.connection.commit()
        with pytest.raises(ResourceError, match="explicit migration"):
            ledger.acquire("gpu-l4", cost_labels("gpu-l4", {}))
        row = ledger.store.execute(
            "SELECT COUNT(*),SUM(cpu_seconds) FROM resource_attempt"
        ).fetchone()
        assert row == (1, 3720)
    finally:
        ledger.close()


def test_managed_policy_restore_preserves_gpu_charges(managed):
    from jobs.common.resource_recovery import COLUMNS, ResourceRecoveryError, reconcile_receipts
    from jobs.common.resources import CATALOG_DIGEST, MANAGED_DIGEST

    config, env = managed
    if config.state.plugin != "postgresql":
        pytest.skip("native PostgreSQL transaction replay")
    ledger = Admission(config, env)
    try:
        attempt = ledger.acquire("gpu-l4", cost_labels("gpu-l4", {}))
        ledger.finish(attempt, "cancelled")
        row = ledger.store.execute(
            "SELECT " + ",".join(COLUMNS) + " FROM resource_attempt WHERE id=?", (attempt,)
        ).fetchone()
        ledger.store.connection.commit()
        retained = dict(zip(COLUMNS, row, strict=True))
        with pytest.raises(ResourceRecoveryError, match="exact managed policy"):
            reconcile_receipts(
                ledger.store.connection, scope="dev", revision=CATALOG_DIGEST, receipts=[retained]
            )
        # Simulate an isolated restore losing its acknowledged terminal row, then replay twice.
        ledger.store.execute("DELETE FROM resource_attempt WHERE id=?", (attempt,))
        ledger.store.connection.commit()
        for expected in (1, 0):
            result = reconcile_receipts(
                ledger.store.connection,
                scope="dev",
                revision=CATALOG_DIGEST,
                managed_revision=MANAGED_DIGEST,
                receipts=[retained],
            )
            assert result["inserted"] == expected
        restored = ledger.store.execute(
            "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt WHERE id=?", (attempt,)
        ).fetchone()
        assert restored == (3720, 14880, "cancelled")
    finally:
        ledger.close()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux runtime /proc contract")
@pytest.mark.parametrize("busy,expected", [(False, "idle"), (True, "ttl")])
def test_idle_and_absolute_ttl_stop_interactive_process_tree(tmp_path, busy, expected):
    script = "while True: pass" if busy else "import time; time.sleep(60)"
    code, reason = managed_compute.supervise(
        [sys.executable, "-c", script], tmp_path, 0.8, 0.3, interval=0.02, grace=0.1
    )
    assert code == 124 and reason == expected


def test_missing_workspace_and_unbounded_lifetime_rejected(tmp_path):
    for ttl, idle, path in (
        (0, 1, tmp_path),
        (8000, 10, tmp_path),
        (10, 20, tmp_path),
        (10, 5, tmp_path / "missing"),
    ):
        with pytest.raises(ResourceError):
            managed_compute.supervise([sys.executable, "-c", "pass"], path, ttl, idle)
