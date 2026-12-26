from datetime import UTC, datetime, timedelta

from ctl.research.scaffold import initialize
from jobs.common.analysis import catalog
from jobs.common.research.catalog import window
from jobs.common.research.fixture import seed


def test_catalog_exposes_declared_governance_and_immutable_snapshot_metadata(tmp_path, monkeypatch):
    root = tmp_path / "project"
    initialize(root, "alpha", "alice")
    environment = seed(tmp_path / "fixture", "alpha", "alice")
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    entry = catalog()["prices"]
    assert entry["metadata_status"] == "declared"
    assert entry["documentation"]["owner"] and entry["documentation"]["license"]
    assert entry["documentation"]["quality"] == "validated"
    assert entry["documentation"]["classification"] == "unknown"
    assert entry["freshness"]["state"] == "unknown"
    day = datetime(2026, 12, 20, tzinfo=UTC).date()
    view = window("prices", day, day + timedelta(days=1))
    assert view["snapshots"][0]["snapshot_id"] and view["snapshots"][0]["checksum"]
    assert "close" not in view["snapshots"][0]
    assert view["window"]["end_exclusive"] == (day + timedelta(days=1)).isoformat()
    assert view["freshness"]["state"] == "unknown"
