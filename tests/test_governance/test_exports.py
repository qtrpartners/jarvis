"""Real database grants and exclusive, approved artifact publication."""

from datetime import UTC, datetime, timedelta

import pyarrow.parquet as pq
import pytest

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access import Query
from jobs.common.research.exports import export
from jobs.common.research.governance import Controls, request_hash
from tests.test_governance.conftest import actor_environment

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def environment(f, actor="alice"):
    return actor_environment(f, actor)


def approve(f, query, destination, target):
    with Controls(f["policies"]["alice"], f["env"]) as controls:
        rule = controls.rule(query.dataset)
    f["owner"].execute(
        "INSERT INTO research_approval VALUES (%s,%s,%s,%s,%s,%s,FALSE,%s)",
        (
            query.approval_id,
            f["roles"]["alice"],
            request_hash(query, "export", str(destination), target),
            rule.digest,
            query.max_rows,
            datetime.now(UTC) + timedelta(minutes=5),
            "source_owner",
        ),
    )
    f["owner"].commit()


def test_export_is_real_parquet_private_and_cannot_overwrite(governed_native):
    f = governed_native
    root = f["tmp_path"] / "exports"
    root.mkdir(mode=0o700)
    destination = root / "approved.parquet"
    query = Query(dataset="ohlcv_hourly", max_rows=10)
    result = export(query, str(destination), "dev", environment(f))
    assert result["rows"] == pq.read_table(destination).num_rows == 3
    assert destination.stat().st_mode & 0o077 == 0
    original = destination.read_bytes()
    with pytest.raises(FileExistsError):
        export(query, str(destination), "dev", environment(f))
    assert destination.read_bytes() == original
    rows = (
        f["owner"]
        .execute(
            "SELECT event FROM research_governance_event WHERE "
            "operation='export' ORDER BY recorded_at"
        )
        .fetchall()
    )
    assert ("prepared",) in rows and ("completed",) in rows


def test_bulk_cross_environment_exact_approval_and_licensing(governed_native):
    f = governed_native
    root = f["tmp_path"] / "stage_exports"
    root.mkdir(mode=0o700)
    destination = root / "bulk.parquet"
    query = Query(dataset="ohlcv_hourly", max_rows=100, approval_id="approved_cross")
    with pytest.raises(AnalysisDenied):
        export(query, str(destination), "stage", environment(f))
    assert not destination.exists()
    approve(f, query, destination, "stage")
    with pytest.raises(AnalysisDenied):
        export(query, str(root / "different.parquet"), "stage", environment(f))
    assert export(query, str(destination), "stage", environment(f))["rows"] == 3
    f["owner"].execute("UPDATE research_dataset_policy SET restrictions='[\"no_export\"]'")
    f["owner"].commit()
    with pytest.raises(AnalysisDenied, match="license"):
        export(query, str(root / "forbidden.parquet"), "stage", environment(f))


def test_terminal_audit_failure_removes_only_owned_export(governed_native, monkeypatch):
    f = governed_native
    root = f["tmp_path"] / "exports"
    root.mkdir(mode=0o700)
    destination = root / "uncommitted.parquet"
    original = Controls.append

    def fail_terminal(self, attempt, query, operation, event, **kwargs):
        if operation == "export" and event == "completed":
            raise AnalysisDenied("test terminal audit outage")
        return original(self, attempt, query, operation, event, **kwargs)

    monkeypatch.setattr(Controls, "append", fail_terminal)
    with pytest.raises(AnalysisDenied, match="outage"):
        export(Query(dataset="ohlcv_hourly", max_rows=10), str(destination), "dev", environment(f))
    assert not destination.exists() and not list(root.iterdir())


def test_noncanonical_and_symlink_destinations_rejected(governed_native):
    f = governed_native
    root = f["tmp_path"] / "exports"
    root.mkdir(mode=0o700)
    outside = f["tmp_path"] / "outside"
    outside.mkdir(mode=0o700)
    (root / "link").symlink_to(outside, target_is_directory=True)
    query = Query(dataset="ohlcv_hourly", max_rows=10)
    for target in (root / "link" / "forbidden.parquet", root / ".." / "forbidden.parquet"):
        with pytest.raises(AnalysisDenied):
            export(query, str(target), "dev", environment(f))
    assert not list(outside.iterdir())
