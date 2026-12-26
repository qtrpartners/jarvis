import configparser
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text

from services.tracking import backup, retention, runtime


def config():
    return {
        "environment": "stage",
        "mode": "primary",
        "connection_name": "qtr-jarvis-stage:us-central1:research-stage-tracking-db",
        "database_port": 5432,
        "artifact_bucket": "qtr-jarvis-stage-mlflow-artifacts",
        "backup_bucket": "qtr-jarvis-stage-mlflow-backups",
        "runtime_secret_version": (
            "projects/qtr-jarvis-stage/secrets/jarvis-stage-tracking-runtime/versions/1"
        ),
    }


@pytest.mark.parametrize(
    "fault",
    [
        "environment",
        "artifact_bucket",
        "connection_name",
        "runtime_secret_version",
        "database_port",
        "http_port",
    ],
)
def test_wrong_environment_or_storage_is_rejected(tmp_path, fault):
    value = config()
    value[fault] = "wrong-boundary"
    p = tmp_path / "config.json"
    p.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        runtime.settings(p)


def test_restore_requires_both_separate_boundaries_and_listener(tmp_path):
    value = config()
    value["mode"] = "restore"
    p = tmp_path / "config.json"
    p.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        runtime.settings(p)
    value.update(
        {
            "connection_name": "qtr-jarvis-stage:us-central1:jpr021-restore-abcd1234",
            "artifact_bucket": "qtr-jarvis-stage-mlflow-restore-abcd1234",
            "database_port": 55432,
            "http_port": 15500,
        }
    )
    p.write_text(json.dumps(value))
    assert runtime.settings(p)["mode"] == "restore"
    with pytest.raises(ValueError):
        backup.capture(value)
    with pytest.raises(ValueError):
        retention.collect(value)
    with pytest.raises(ValueError):
        backup.restore(config(), "manifests/test.json", "0" * 64)


def test_auth_defaults_deny_and_bootstrap_secret_is_removed_after_initialization(
    tmp_path, monkeypatch
):
    database_url = "sqlite:///" + str(tmp_path / "auth.db")
    engine = create_engine(database_url)
    monkeypatch.setattr("sqlalchemy.create_engine", lambda *a, **k: create_engine(database_url))
    values = {
        "database_password": "pw%with:special@symbols",
        "admin_password": "admin%secret",
        "csrf_secret": "test-only",
    }
    env = runtime.configure(config(), values, tmp_path)
    parser = configparser.ConfigParser()
    parser.read(tmp_path / "auth.ini")
    assert parser["mlflow"]["default_permission"] == "NO_PERMISSIONS"
    assert parser["mlflow"]["admin_password"] == values["admin_password"]
    assert parser["mlflow"]["database_uri"] == runtime.database_uri(config(), values, "mlflow_auth")
    assert "admin_password" not in env and env["MLFLOW_BASIC_AUTH_FAIL_CLOSED"] == "true"
    with engine.begin() as c:
        c.execute(text("CREATE TABLE users(username TEXT, is_admin BOOLEAN)"))
        c.execute(text("INSERT INTO users VALUES ('jarvis-stage-admin', true)"))
    runtime.configure(config(), values, tmp_path)
    parser = configparser.ConfigParser()
    parser.read(tmp_path / "auth.ini")
    assert "admin_password" not in parser["mlflow"]


def test_retention_excludes_active_recent_held_and_registered_model_runs():
    engine = create_engine("sqlite://")
    now = datetime.now(UTC)
    old = int((now - timedelta(days=31)).timestamp() * 1000)
    recent = int(now.timestamp() * 1000)
    with engine.begin() as c:
        c.execute(
            text("CREATE TABLE runs(run_uuid TEXT, lifecycle_stage TEXT, deleted_time BIGINT)")
        )
        c.execute(text("CREATE TABLE tags(run_uuid TEXT, key TEXT, value TEXT)"))
        c.execute(text("CREATE TABLE model_versions(run_id TEXT)"))
        for name, stage, when in [
            ("eligible", "deleted", old),
            ("active", "active", old),
            ("recent", "deleted", recent),
            ("held", "deleted", old),
            ("model", "deleted", old),
        ]:
            c.execute(
                text("INSERT INTO runs VALUES(:id,:stage,:time)"),
                {"id": name, "stage": stage, "time": when},
            )
        c.execute(text("INSERT INTO tags VALUES ('held','jarvis.retention_hold','true')"))
        c.execute(text("INSERT INTO model_versions VALUES ('model')"))
        assert retention.eligible(c, int((now - timedelta(days=30)).timestamp() * 1000)) == [
            "eligible"
        ]
