import sqlite3
from datetime import date, datetime

import pytest

from ctl.research.scaffold import initialize
from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.contracts import publication_for_rows
from jobs.common.point_in_time.fixture import configure_project, seed


@pytest.fixture
def study(tmp_path, monkeypatch):
    project = tmp_path / "project"
    initialize(project, "pit", "joshua_myers")
    configure_project(project)
    env = seed(tmp_path / "fixture", "pit", "joshua_myers")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    from jobs.common.config import get_settings

    get_settings.cache_clear()
    return project, env


def replace_snapshot(env, dataset, snapshot, change):
    """Simulate a bad producer with a valid checksum, testing semantic rejection."""
    policy = AnalysisPolicy.model_validate_json(env["RP_ANALYSIS_CONFIG"])
    mapping = policy.data.datasets[dataset]
    contract = mapping.contract
    assert contract is not None
    path = policy.data.sources[mapping.source].path
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        records = [
            dict(r)
            for r in db.execute(f'SELECT * FROM "{dataset}" WHERE snapshot_id=?', (snapshot,))
        ]
        publication = dict(
            db.execute(
                "SELECT * FROM publications WHERE dataset=? AND snapshot_id=?", (dataset, snapshot)
            ).fetchone()
        )
        for row in records:
            for name, field in contract.columns.items():
                if row[name] is not None:
                    if field.dtype == "timestamp":
                        row[name] = datetime.fromisoformat(row[name])
                    elif field.dtype == "date":
                        row[name] = date.fromisoformat(row[name])
                    elif field.dtype == "bool":
                        row[name] = bool(row[name])
        change(records)
        records.sort(key=lambda row: tuple(row[key] for key in contract.order_by))
        db.execute(f'DELETE FROM "{dataset}" WHERE snapshot_id=?', (snapshot,))
        for row in records:
            values = [x.isoformat() if isinstance(x, (datetime, date)) else x for x in row.values()]
            db.execute(
                f'INSERT INTO "{dataset}" ('
                + ",".join('"' + k + '"' for k in row)
                + ") VALUES ("
                + ",".join("?" for _ in row)
                + ")",
                values,
            )
        manifest = publication_for_rows(
            contract,
            dataset,
            date.fromisoformat(publication["partition"]),
            snapshot,
            publication["source_revision"],
            records,
            datetime.fromisoformat(publication["published_at"]),
            is_current=bool(publication["is_current"]),
        )
        db.execute(
            "DELETE FROM publications WHERE dataset=? AND snapshot_id=?", (dataset, snapshot)
        )
        db.execute(
            "INSERT INTO publications ("
            + ",".join('"' + k + '"' for k in manifest)
            + ") VALUES ("
            + ",".join("?" for _ in manifest)
            + ")",
            [x.isoformat() if isinstance(x, (date, datetime)) else x for x in manifest.values()],
        )
