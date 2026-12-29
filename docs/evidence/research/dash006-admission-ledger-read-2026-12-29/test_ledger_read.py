"""Read-only quota evidence without allocation, initialization or label export."""

import hashlib
import json
from decimal import Decimal
from types import SimpleNamespace

import pytest
from jobs.common.resources import (
    CATALOG_DIGEST,
    Admission,
    AdmissionConfig,
    cost_labels,
)

import execute_read as executor
import read_ledger as reader


@pytest.fixture
def charged(tmp_path):
    path = tmp_path / "admission.sqlite"
    config = AdmissionConfig.model_validate(
        {"state": {"plugin": "sqlite", "path": str(path)}, "initialize": True}
    )
    ledger = Admission(config)
    labels = cost_labels(
        "small",
        {
            "RP_ENV": "stage",
            "RP_COST_PROJECT": "private_project_fixture",
            "RP_COST_OWNER": "private_owner_fixture",
        },
    )
    for _ in range(94):
        attempt = ledger.acquire("small", labels)
        ledger.finish(attempt, "failed")
    ledger.store.execute("UPDATE resource_attempt SET day='2026-12-29'")
    ledger.store.connection.commit()
    ledger.close()
    return config, path


def test_real_exhausted_ledger_read_preserves_database_and_excludes_labels(
    charged, tmp_path
):
    config, path = charged
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    value = reader.read(config, {}, tmp_path)
    assert value["dec29_charged_cpu_seconds"] == 172020
    assert value["next_small_reservation_cpu_seconds"] == 1830
    assert value["daily_cpu_seconds_limit"] == 172800
    assert value["dec29_next_small_exceeds_daily_CPU"] is True
    assert value["current_unexpired_running_count"] == 0
    assert value["registered_catalogue_matches_runtime"] is True
    assert "private_owner_fixture" not in json.dumps(
        value
    ) and "private_project_fixture" not in json.dumps(value)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_postgres_path_disables_initialization_and_accepts_native_decimal_sums(
    monkeypatch,
):
    calls = []

    class Store:
        postgres = True
        connection = SimpleNamespace(rollback=lambda: calls.append("rollback"))

        def execute(self, sql, params=()):
            calls.append(sql)
            if sql.startswith("SET"):
                return None
            if "EXTRACT" in sql:
                return SimpleNamespace(fetchone=lambda: (Decimal(1798545600),))
            if "resource_scope" in sql:
                return SimpleNamespace(fetchone=lambda: (CATALOG_DIGEST,))
            if "GROUP BY" in sql:
                return SimpleNamespace(
                    fetchall=lambda: [
                        (
                            "2026-12-29",
                            "small",
                            94,
                            Decimal(172020),
                            Decimal(344040),
                            1798530000.0,
                            1798540000.0,
                        )
                    ]
                )
            return SimpleNamespace(fetchone=lambda: (0,))

    def admission(config, env):
        assert config.initialize is False
        return SimpleNamespace(store=Store(), close=lambda: calls.append("close"))

    monkeypatch.setattr(reader, "Admission", admission)
    # Fingerprint the real resource module even when the connection is substituted.
    admission.__module__ = Admission.__module__
    config = AdmissionConfig.model_validate(
        {
            "state": {
                "plugin": "postgresql",
                "host": "127.0.0.1",
                "database": "fixture",
                "user": "fixture",
                "credential_env": "FIXTURE",
            },
            "initialize": True,
        }
    )
    value = reader.read(config, {"FIXTURE": "{}"})
    assert calls[0] == "rollback" and calls[1] == "SET TRANSACTION READ ONLY"
    assert value["dec29_next_small_exceeds_daily_CPU"] is True and calls[-1] == "close"
    assert all(
        not sql.startswith(("INSERT", "UPDATE", "DELETE", "CREATE")) for sql in calls
    )


@pytest.mark.parametrize("kind", ["missing", "symlink", "backups"])
def test_unsafe_sqlite_state_is_not_opened(tmp_path, kind):
    source = tmp_path / "missing.sqlite"
    if kind == "symlink":
        target = tmp_path / "target"
        target.write_text("NEVEROPEN")
        source.symlink_to(target)
    elif kind == "backups":
        folder = tmp_path / "backups"
        folder.mkdir()
        source = folder / "not-opened.sqlite"
        source.write_text("NEVEROPEN")
    config = AdmissionConfig.model_validate(
        {"state": {"plugin": "sqlite", "path": str(source)}}
    )
    with pytest.raises(ValueError, match="UnsafeAdmissionStatePath"):
        reader.read(config, {}, tmp_path)


@pytest.mark.parametrize(
    "field",
    [None, "maximum_provider_seconds", "read_only_admission_and_session_aggregates"],
)
def test_exact_specific_receipt_is_required_before_any_cloud(
    tmp_path, monkeypatch, field
):
    monkeypatch.setattr(executor, "ROOT", tmp_path)
    if field is not None:
        value = executor.receipt("a" * 64)
        value[field] = 400 if field == "maximum_provider_seconds" else False
        (tmp_path / "owner-start.json").write_text(json.dumps(value))
    with pytest.raises(RuntimeError, match="OwnerLedgerReadStartRequired"):
        executor.require_owner("a" * 64)
    assert (
        not (tmp_path / "runs").exists()
        and not (tmp_path / "one-start-ledger.json").exists()
    )


def test_main_blocks_before_run_creation_without_new_approval(tmp_path, monkeypatch):
    m = tmp_path / "manifest.json"
    m.write_text("{}")
    monkeypatch.setattr(executor, "ROOT", tmp_path)
    monkeypatch.setattr(executor, "MANIFEST", m)
    monkeypatch.setattr(
        executor, "LedgerRead", lambda: pytest.fail("unapproved run constructed")
    )
    with pytest.raises(RuntimeError):
        executor.main()


def test_failed_session_census_is_read_only_and_does_not_export_account_names():
    from contextlib import nullcontext

    calls = []

    class DB:
        def execute(self, sql, params=()):
            calls.append(sql)
            if sql.startswith("SET"):
                return None
            assert params[1] in {"private_alice_account", "private_bob_account"}
            return SimpleNamespace(fetchall=lambda: [("failed", False, 1)])

    w = {
        "config": {"hub": "fixture"},
        "accounts": {
            "alice": {"username": "private_alice_account"},
            "bob": {"username": "private_bob_account"},
        },
    }
    result = reader.read_failure_sessions(
        w, lambda _: nullcontext(DB()), "start", "end"
    )
    assert calls[0] == "SET TRANSACTION READ ONLY"
    assert len(result["aggregates"]) == 2 and "private_" not in json.dumps(result)
    assert all(
        not sql.startswith(("INSERT", "UPDATE", "DELETE", "CREATE")) for sql in calls
    )
