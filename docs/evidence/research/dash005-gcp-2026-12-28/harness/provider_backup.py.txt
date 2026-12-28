"""Immutable bounded backups and explicit owner reconciliation for one cohort."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from provider_runtime import ROOT, metadata, world

BUCKET = "qtr-jarvis-stage-dash005-20261228"
LIMIT = 10 * 1024**3


def bucket():
    from google.cloud import storage

    assert metadata("project/project-id") == "qtr-jarvis-stage"
    assert metadata("instance/name") == "dash005-20261228"
    return storage.Client(project="qtr-jarvis-stage").bucket(BUCKET)


def upload(path, name):
    b = bucket()
    objects = list(b.list_blobs(max_results=1001))
    assert (
        len(objects) <= 1000
        and sum(o.size or 0 for o in objects) + path.stat().st_size <= LIMIT
    )
    blob = b.blob(name)
    blob.upload_from_filename(
        str(path), if_generation_match=0, checksum="crc32c", timeout=120
    )
    return {
        "bucket": BUCKET,
        "name": name,
        "generation": str(blob.generation),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def snapshot():
    w = world()
    inspect = json.loads(
        subprocess.check_output(["docker", "inspect", "jarvis-dashboard-db"])
    )[0]
    assert inspect["Config"]["Labels"]["com.jarvis.task"] == "rex008-dashboard"
    started = datetime.now(UTC)
    result = subprocess.run(
        ["docker", "exec", "jarvis-dashboard-db", "pg_dumpall", "-U", "postgres"],
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert 0 < len(result.stdout) <= 50_000_000
    directory = ROOT / "backups"
    directory.mkdir(mode=0o700, exist_ok=True)
    identifier = uuid.uuid4().hex
    path = directory / (identifier + ".tar.gz")
    with tarfile.open(path, "w:gz", compresslevel=1) as archive:
        metadata_body = json.dumps(
            {
                "snapshot_started_at": started.isoformat(),
                "dump_completed_at": datetime.now(UTC).isoformat(),
                "instance_id": metadata("instance/id"),
                "source_revision": w["source_revision"],
                "release_id": w["release_id"],
            }
        ).encode()
        item = tarfile.TarInfo("snapshot-metadata.json")
        item.size = len(metadata_body)
        item.mode = 0o600
        archive.addfile(item, io.BytesIO(metadata_body))
        item = tarfile.TarInfo("cluster.sql")
        item.size = len(result.stdout)
        item.mode = 0o600
        archive.addfile(item, io.BytesIO(result.stdout))
        for name in ("world.json", "hub-config.json"):
            archive.add(ROOT / "provider" / name, arcname=name, recursive=False)
        cookie = Path(w["config"]["root"]) / "hub-cookie-secret"
        if cookie.exists():
            assert cookie.is_file() and not cookie.is_symlink()
            archive.add(cookie, arcname="hub-cookie-secret", recursive=False)
    proof = upload(path, "snapshots/" + identifier + ".tar.gz")
    proof.update(
        {
            "started_at": started.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "instance_id": metadata("instance/id"),
            "registry_database": w["registry_database"],
            "sql_dump_bytes": len(result.stdout),
            "hub_metadata": "native PostgreSQL, separate login/database",
            "source_revision": w["source_revision"],
        }
    )
    (ROOT / "last-backup.json").write_text(json.dumps(proof, indent=2) + "\n")
    # Remove only this local transient duplicate after immutable upload verifies.
    path.unlink()
    return proof


def revoke_bob():
    import psycopg
    from jobs.common.dashboard import admin

    w = world()
    with psycopg.connect(**w["params"], dbname=w["registry_database"]) as owner:
        admin.member(
            owner,
            w["config"]["hub"],
            "demo_group",
            w["users"]["bob"]["username"],
            enabled=False,
        )
    desired = {
        "operation": "revoke_group_member",
        "hub": w["config"]["hub"],
        "group": "demo_group",
        "username": w["users"]["bob"]["username"],
        "enabled": False,
        "committed_at": datetime.now(UTC).isoformat(),
    }
    path = ROOT / "desired-revocation.json"
    path.write_text(json.dumps(desired, indent=2) + "\n")
    proof = upload(path, "desired/" + uuid.uuid4().hex + ".json")
    (ROOT / "last-desired.json").write_text(json.dumps(proof, indent=2) + "\n")
    return proof


def reset_bob():
    """Explicit owner reset of the approved synthetic fault fixture."""
    import psycopg
    from jobs.common.dashboard import admin

    w = world()
    assert w["scope"] == "approved synthetic dashboard pilot only"
    with psycopg.connect(**w["params"], dbname=w["registry_database"]) as owner:
        admin.member(
            owner,
            w["config"]["hub"],
            "demo_group",
            w["users"]["bob"]["username"],
            enabled=True,
        )
    body = {
        "operation": "approved_synthetic_fixture_reset",
        "hub": w["config"]["hub"],
        "group": "demo_group",
        "username": w["users"]["bob"]["username"],
        "enabled": True,
        "committed_at": datetime.now(UTC).isoformat(),
    }
    path = ROOT / "fixture-reset.json"
    path.write_text(json.dumps(body, indent=2) + "\n")
    return upload(path, "desired/reset-" + uuid.uuid4().hex + ".json")


def download(reference, destination):
    assert reference["bucket"] == BUCKET
    assert reference["name"].startswith(
        ("snapshots/", "desired/", "base/", "operations/")
    )
    assert ".." not in Path(reference["name"]).parts and not reference[
        "name"
    ].startswith("/")
    b = bucket()
    blob = b.blob(reference["name"], generation=int(reference["generation"]))
    blob.download_to_filename(
        str(destination),
        if_generation_match=int(reference["generation"]),
        checksum="crc32c",
        timeout=120,
    )
    assert destination.stat().st_size == reference["bytes"]
    assert hashlib.sha256(destination.read_bytes()).hexdigest() == reference["sha256"]


def activate_restored():
    from jobs.common.analysis import AnalysisPolicy
    from jobs.common.dashboard.broker import DashboardBroker
    from jobs.common.dashboard.lifecycle import Lifecycle
    from jobs.common.dashboard.publication import DashboardStore
    from jobs.common.dashboard.store import Registry
    from jobs.common.workspaces.models import HubConfig

    w = world()
    config = HubConfig.model_validate(w["config"])
    service = Lifecycle(DashboardBroker(config, w["env"]))
    actor = w["users"]["alice"]["username"]
    status = service.status(actor, "demo")
    assert status["state"] == "unpublished"
    reviewer = w["publishers"]["ops"]
    with DashboardStore(
        AnalysisPolicy.model_validate(reviewer["policy"]), reviewer["env"]
    ) as store:
        review = store.review(w["release_id"])
    result = service.publish(actor, "demo", review, status["version"], uuid.uuid4().hex)
    with Registry(config, w["env"]) as registry:
        assert registry.allowed(actor, "demo")
        assert not registry.allowed(w["users"]["bob"]["username"], "demo")
    proof = json.loads((ROOT / "restoration-proof.json").read_text())
    proof.update(
        {
            "fresh_review_and_readiness_before_reactivation": True,
            "reactivated_at": datetime.now(UTC).isoformat(),
            "reactivated_version": result["version"],
            "bob_denied_under_current_authority": True,
        }
    )
    (ROOT / "restoration-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    return proof


def restore(manifest):
    import psycopg
    from jobs.common.dashboard import admin
    from jobs.common.dashboard.broker import DashboardBroker
    from jobs.common.dashboard.lifecycle import Lifecycle
    from jobs.common.workspaces.models import HubConfig

    assert not (ROOT / "provider").exists()
    directory = ROOT / "restore"
    directory.mkdir(mode=0o700, exist_ok=False)
    backup = directory / "registry.tar.gz"
    download(manifest["snapshot"], backup)
    with tarfile.open(backup, "r:gz") as archive:
        members = archive.getmembers()
        assert {m.name for m in members} <= {
            "cluster.sql",
            "world.json",
            "hub-config.json",
            "hub-cookie-secret",
            "snapshot-metadata.json",
        }
        assert all(m.isfile() and m.size <= 50_000_000 for m in members)
        archive.extractall(directory, filter="data")
    sql = (directory / "cluster.sql").read_bytes()
    # A fresh owned image creates exactly one bootstrap postgres role. Retain
    # its CREATE only once; subsequent ALTER statements restore original facts.
    line = b"CREATE ROLE postgres;\n"
    assert sql.count(line) == 1
    sql = sql.replace(line, b"-- existing owned bootstrap postgres role\n", 1)
    subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "jarvis-dashboard-db",
            "psql",
            "-U",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "postgres",
        ],
        input=sql,
        check=True,
        capture_output=True,
        timeout=60,
    )
    target = ROOT / "provider"
    target.mkdir(mode=0o700)
    for name in ("world.json", "hub-config.json"):
        (target / name).write_bytes((directory / name).read_bytes())
    w = world()
    config = HubConfig.model_validate(w["config"])
    config.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (directory / "hub-cookie-secret").exists():
        (config.root / "hub-cookie-secret").write_bytes(
            (directory / "hub-cookie-secret").read_bytes()
        )
    with psycopg.connect(**w["params"], dbname=w["registry_database"]) as owner:
        before = owner.execute(
            "SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt"
        ).fetchone()
        admin.recovery_block(owner, config.hub, "demo")
        owner.commit()
        service = Lifecycle(DashboardBroker(config, w["env"]))
        assert (
            service.status(w["users"]["alice"]["username"], "demo")["state"]
            == "recovery_blocked"
        )
        changes = []
        for index, reference in enumerate(manifest["desired"]):
            path = directory / ("desired-" + str(index) + ".json")
            download(reference, path)
            desired = json.loads(path.read_text())
            assert desired == {
                **desired,
                "operation": "revoke_group_member",
                "hub": config.hub,
                "group": "demo_group",
                "username": w["users"]["bob"]["username"],
                "enabled": False,
            }
            admin.member(
                owner, config.hub, "demo_group", desired["username"], enabled=False
            )
            changes.append(desired)
        assert changes
        version = admin.recovery_reconcile(owner, config.hub, "demo")
        owner.commit()
        after = owner.execute(
            "SELECT count(*),sum(cpu_seconds),sum(memory_seconds) FROM resource_attempt"
        ).fetchone()
        assert before == after
    # Missing old runtime containers are reconciled under current authority.
    broker = DashboardBroker(config, w["env"])
    broker.reconcile()
    proof = {
        "restored_at": datetime.now(UTC).isoformat(),
        "instance_id": metadata("instance/id"),
        "snapshot_sha256": manifest["snapshot"]["sha256"],
        "old_grants_blocked_before_reconciliation": True,
        "desired_revocations_reapplied": len(changes),
        "retained_admission_counts_and_charges": True,
        "reconciled_version": version,
        "service_acceptance": False,
    }
    (ROOT / "restoration-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    return activate_restored()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["snapshot", "revoke-bob", "reset-bob", "restore", "activate-restored"],
    )
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    value = (
        reset_bob()
        if args.action == "reset-bob"
        else activate_restored()
        if args.action == "activate-restored"
        else restore(json.loads(args.manifest.read_text()))
        if args.action == "restore"
        else snapshot()
        if args.action == "snapshot"
        else revoke_bob()
    )
    print(json.dumps(value))
