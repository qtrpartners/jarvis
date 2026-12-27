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


def test_saved_experiment_manifest_resolves_only_unchanged_successful_publication(
    tmp_path, monkeypatch
):
    import json
    import os
    import subprocess
    import sys

    import pytest

    from jobs.common.config import get_settings
    from jobs.common.data_access.models import DataAccessError
    from jobs.common.research.api import prepare
    from jobs.common.research.catalog import resolve
    from jobs.common.research.project import source_contract

    project = tmp_path / "project"
    initialize(project, "catalog_fixture", "joshua_myers")
    env = seed(tmp_path / "fixture", "catalog_fixture", "joshua_myers")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    request = prepare(project, datetime(2026, 12, 20).date(), image_digest="sha256:" + "a" * 64)
    build_file = tmp_path / "build.json"
    build_file.write_text(source_contract(project).model_dump_json())
    worker = os.environ | {
        "RP_RESEARCH_REQUEST": request.model_dump_json(),
        "RP_IMAGE_DIGEST": request.image_digest,
        "RP_RESOURCE_CLASS": "medium",
        "RP_RESEARCH_PROJECT_ROOT": str(project),
        "RP_RESEARCH_BUILD_FILE": str(build_file),
        "RP_RESEARCH_PLATFORM_LOCK": str(project / "environment/uv.lock"),
        "RP_ANALYSIS_MODE": "governed",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            "2026-12-20",
            "--run-id",
            request.run_id,
        ],
        env=worker,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    path = __import__("pathlib").Path(env["RP_LOCAL_ROOT"]) / "artifacts/research" / request.run_id
    uri = str(path / "run-manifest.json")
    assert len(resolve(uri)["inputs"]) == 2
    original = json.loads((path / "run-manifest.json").read_text())
    original["metrics"]["mean_close"] = 999.0
    (path / "run-manifest.json").write_text(json.dumps(original))
    with pytest.raises(DataAccessError, match="manifest changed"):
        resolve(uri)
