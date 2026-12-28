"""Destroy and independently restore only the owned synthetic authority database."""

import hashlib
import json
import shutil
import subprocess
import time

from jobs.common.dashboard import admin
from jobs.common.dashboard.broker import DashboardBroker
from jobs.common.dashboard.lifecycle import Lifecycle


def restore(f, broker, evidence):
    container = "jarvis-dashboard-db"
    assert f["database"].startswith("rex004_")
    info = subprocess.run(
        ["docker", "inspect", container], capture_output=True, check=True, timeout=10
    )
    labels = json.loads(info.stdout)[0]["Config"]["Labels"]
    assert labels.get("com.jarvis.task") == "rex008-dashboard"
    f["owner"].commit()
    started = time.monotonic()
    snapshot = subprocess.run(
        [
            "docker",
            "exec",
            container,
            "pg_dump",
            "--username=postgres",
            "--format=custom",
            "--dbname=" + f["database"],
        ],
        capture_output=True,
        check=True,
        timeout=30,
    ).stdout
    assert 0 < len(snapshot) <= 4_000_000
    before = (
        f["owner"]
        .execute("SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt")
        .fetchone()
    )
    f["owner"].commit()
    # This independent backup predates a group revocation. A replacement must
    # reconcile the retained desired change before serving, even after restore.
    admin.member(
        f["owner"], f["app"].hub, "demo_group", f["workspace_users"]["bob"].username, enabled=False
    )
    f["owner"].commit()
    f["owner"].execute("DROP SCHEMA public CASCADE")
    f["owner"].execute("CREATE SCHEMA public")
    f["owner"].commit()
    restored = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            container,
            "pg_restore",
            "--username=postgres",
            "--clean",
            "--if-exists",
            "--no-owner",
            "--exit-on-error",
            "--dbname=" + f["database"],
        ],
        input=snapshot,
        capture_output=True,
        timeout=60,
    )
    assert restored.returncode == 0, "owned isolated registry restore failed"
    admin.recovery_block(f["owner"], f["app"].hub, f["app"].id)
    f["owner"].commit()
    status = Lifecycle(broker).status(f["app"].owner, f["app"].id)
    assert status["state"] == "recovery_blocked"
    assert f["controller"](
        "SELECT dashboard_allowed(%s,%s,%s)",
        (f["app"].hub, f["workspace_users"]["bob"].username, f["app"].id),
    ) == (False,)
    assert (
        f["owner"]
        .execute("SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt")
        .fetchone()
        == before
    )
    f["owner"].commit()
    admin.member(
        f["owner"], f["app"].hub, "demo_group", f["workspace_users"]["bob"].username, enabled=False
    )
    version = admin.recovery_reconcile(f["owner"], f["app"].hub, f["app"].id)
    f["owner"].commit()
    shutil.rmtree(broker.config.root)
    root = broker.config.root.with_name("replacement-dashboard-host")
    root.mkdir(mode=0o700)
    replacement = DashboardBroker(
        broker.config.model_copy(update={"root": root}), f["dashboard_env"]
    )
    evidence["registry_restore"] = {
        "scope": "owned PostgreSQL registry loss and replacement controller root",
        "backup_sha256": hashlib.sha256(snapshot).hexdigest(),
        "backup_bytes": len(snapshot),
        "old_grants_blocked_before_reconciliation": True,
        "retained_admission_counts_and_charges": True,
        "elapsed_before_readiness_seconds": time.monotonic() - started,
    }
    return replacement, version, started
