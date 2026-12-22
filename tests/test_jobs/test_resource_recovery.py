import json
import os
from uuid import uuid4

import pytest

from jobs.common.resource_recovery import ResourceRecoveryError, reconcile_receipts
from jobs.common.resources import CATALOG_DIGEST, cost_labels


def receipt(**changes):
    return {
        "id": uuid4().hex,
        "scope": "stage",
        "class": "small",
        "day": "2026-12-22",
        "expires": 1797971430.0,
        "cpu": 1,
        "memory": 2,
        "cpu_seconds": 1830,
        "memory_seconds": 3660,
        "status": "complete",
        "labels": json.dumps(cost_labels("small", {"RP_ENV": "stage"}), sort_keys=True),
        **changes,
    }


@pytest.fixture
def database():
    import psycopg

    port = os.environ.get("JARVIS_RECOVERY_TEST_POSTGRES_PORT")
    if not port:
        pytest.skip("requires dedicated disposable recovery PostgreSQL")
    connection = psycopg.connect(
        host="127.0.0.1",
        port=int(port),
        dbname="admission_recovery_test",
        user="postgres",
        autocommit=True,
    )
    connection.execute("DROP TABLE IF EXISTS resource_attempt,resource_scope")
    connection.execute("CREATE TABLE resource_scope(scope TEXT PRIMARY KEY,revision TEXT NOT NULL)")
    connection.execute(
        "CREATE TABLE resource_attempt(id TEXT PRIMARY KEY,scope TEXT NOT NULL,"
        "class TEXT NOT NULL,day TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL,"
        "cpu INTEGER NOT NULL,"
        "memory INTEGER NOT NULL,cpu_seconds BIGINT NOT NULL,memory_seconds BIGINT NOT NULL,"
        "status TEXT NOT NULL,labels TEXT NOT NULL)"
    )
    try:
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize(
    "changes", [{"cpu_seconds": 1}, {"status": "running"}, {"expires": float("nan")}]
)
def test_invalid_envelopes_are_rejected_before_database_access(changes):
    with pytest.raises(ResourceRecoveryError, match="invalid terminal receipt"):
        reconcile_receipts(
            None, scope="stage", revision=CATALOG_DIGEST, receipts=[receipt(**changes)]
        )


def test_unknown_catalog_is_never_repaired():
    with pytest.raises(ResourceRecoveryError, match="explicit migration"):
        reconcile_receipts(None, scope="stage", revision="unknown", receipts=[])


def test_missing_charges_replay_once_without_removing_unknown_history(database):
    original, later, restored_only = receipt(), receipt(status="failed"), receipt()
    reconcile_receipts(
        database, scope="stage", revision=CATALOG_DIGEST, receipts=[original, restored_only]
    )
    result = reconcile_receipts(
        database, scope="stage", revision=CATALOG_DIGEST, receipts=[original, later]
    )
    assert result["inserted"] == 1
    assert result["charges_by_day"]["2026-12-22"] == {
        "cpu_seconds": 5490,
        "memory_gib_seconds": 10980,
    }
    again = reconcile_receipts(
        database, scope="stage", revision=CATALOG_DIGEST, receipts=[original, later]
    )
    assert again["inserted"] == 0 and again["charges_by_day"] == result["charges_by_day"]


def test_conflict_rolls_back_whole_batch_and_preserves_quota(database):
    original = receipt()
    reconcile_receipts(database, scope="stage", revision=CATALOG_DIGEST, receipts=[original])
    conflict = {**original, "status": "failed"}
    with pytest.raises(ResourceRecoveryError, match="status conflicts"):
        reconcile_receipts(
            database, scope="stage", revision=CATALOG_DIGEST, receipts=[receipt(), conflict]
        )
    assert database.execute(
        "SELECT COUNT(*),SUM(cpu_seconds) FROM resource_attempt"
    ).fetchone() == (1, 1830)


def test_terminal_acknowledgement_finishes_old_lease_without_refund(database):
    original = receipt()
    reconcile_receipts(database, scope="stage", revision=CATALOG_DIGEST, receipts=[original])
    database.execute("UPDATE resource_attempt SET status='running' WHERE id=%s", (original["id"],))
    result = reconcile_receipts(
        database, scope="stage", revision=CATALOG_DIGEST, receipts=[original]
    )
    assert result["completed"] == 1
    assert result["charges_by_day"]["2026-12-22"]["cpu_seconds"] == 1830


def test_corrupt_unknown_history_cannot_undercount_acknowledged_charges(database):
    old, acknowledged = receipt(), receipt()
    reconcile_receipts(database, scope="stage", revision=CATALOG_DIGEST, receipts=[old])
    database.execute("UPDATE resource_attempt SET cpu_seconds=-100000 WHERE id=%s", (old["id"],))
    with pytest.raises(ResourceRecoveryError, match="undercount"):
        reconcile_receipts(
            database, scope="stage", revision=CATALOG_DIGEST, receipts=[acknowledged]
        )
    assert database.execute("SELECT COUNT(*) FROM resource_attempt").fetchone()[0] == 1


def test_restored_policy_revision_is_never_overwritten(database):
    database.execute("INSERT INTO resource_scope VALUES ('stage','old-policy')")
    with pytest.raises(ResourceRecoveryError, match="explicit migration"):
        reconcile_receipts(database, scope="stage", revision=CATALOG_DIGEST, receipts=[receipt()])
    assert database.execute("SELECT revision FROM resource_scope").fetchone()[0] == "old-policy"
