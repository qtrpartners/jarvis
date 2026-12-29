"""Native day, scope and full-journey quota are checked without admission writes."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from jobs.common.resources import Admission, AdmissionConfig

import admission_gate as gate


def test_fresh_day_reserves_full_two_browser_budget_without_history_reset():
    value = gate.require_budget("2026-12-30", 0, 0, 0, {"alice": 0, "bob": 0}, 2)
    assert value["minimum_CPU_seconds_required"] == 43920
    assert value["minimum_memory_GiB_seconds_required"] == 87840
    assert value["quota_and_history_unchanged"] is True


@pytest.mark.parametrize("day", ["2026-12-29", "2026-12-31"])
def test_exhausted_prior_day_cannot_be_relabelled_as_new_day(day):
    with pytest.raises(RuntimeError, match="NativeNewUTCDayRequired"):
        gate.require_budget(day, 172020, 344040, 0, {"alice": 0, "bob": 0}, 2)


@pytest.mark.parametrize("fault", ["cpu", "memory", "active", "owner", "actors"])
def test_insufficient_whole_journey_budget_stops_before_publication(fault):
    cpu = 172020 if fault == "cpu" else 0
    memory = 691200 if fault == "memory" else 0
    active = 1 if fault == "active" else 0
    owners = {"alice": 172020 if fault == "owner" else 0, "bob": 0}
    if fault == "actors":
        owners.pop("bob")
    with pytest.raises(RuntimeError, match="InsufficientFullJourneyAdmissionBudget"):
        gate.require_budget("2026-12-30", cpu, memory, active, owners, 2)


def test_second_case_does_not_reserve_a_shorter_or_partial_budget():
    value = gate.require_budget(
        "2026-12-30", Decimal(21960), Decimal(43920), 0, {"alice": 0, "bob": 0}, 1
    )
    assert value["minimum_CPU_seconds_required"] == 21960
    assert value["reserved_small_envelopes_per_browser"] == 12


@pytest.mark.parametrize("value", [True, None, -1, Decimal("1.5")])
def test_invalid_counter_is_not_inferred_as_zero(value):
    with pytest.raises(RuntimeError, match="InvalidAdmissionMetadata"):
        gate.counter(value)


@pytest.mark.parametrize("fault", [None, "scope", "catalogue", "day"])
def test_native_read_derives_scope_disables_init_and_exports_no_principals(
    monkeypatch, fault
):
    calls = []
    config = AdmissionConfig.model_validate(
        {
            "state": {
                "plugin": "postgresql",
                "host": "127.0.0.1",
                "database": "synthetic",
                "user": "synthetic",
                "credential_env": "SYNTHETIC",
            },
            "initialize": True,
            "managed": True,
        }
    )
    cfg = SimpleNamespace(
        environment="stage" if fault == "scope" else "dev", admission=config
    )
    monkeypatch.setattr(
        gate, "HubConfig", SimpleNamespace(model_validate=lambda _: cfg)
    )

    class Store:
        postgres = True
        connection = SimpleNamespace(rollback=lambda: calls.append(("rollback", ())))

        def execute(self, sql, params=()):
            calls.append((sql, params))
            if sql.startswith("SET"):
                return None
            if "resource_scope" in sql:
                assert params[0] in {"dev", "dev:managed"}
                digest = (
                    gate.CATALOG_DIGEST if params[0] == "dev" else gate.MANAGED_DIGEST
                )
                return SimpleNamespace(
                    fetchone=lambda: None if fault == "catalogue" else (digest,)
                )
            if "EXTRACT" in sql:
                day = 29 if fault == "day" else 30
                return SimpleNamespace(
                    fetchone=lambda: (datetime(2026, 12, day, tzinfo=UTC).timestamp(),)
                )
            assert params[0] == "dev"
            if "sum(memory_seconds)" in sql:
                return SimpleNamespace(fetchone=lambda: (Decimal(0), Decimal(0)))
            return SimpleNamespace(fetchone=lambda: (0,))

    def admission(received, env):
        assert received.initialize is False
        return SimpleNamespace(store=Store(), close=lambda: calls.append(("close", ())))

    admission.__module__ = Admission.__module__
    monkeypatch.setattr(gate, "Admission", admission)
    w = {
        "config": {},
        "env": {},
        "users": {
            actor: {"analysis": {"principal": "PRIVATE-" + actor}}
            for actor in ["alice", "bob"]
        },
    }
    if fault:
        with pytest.raises(RuntimeError):
            gate.read(w, 2)
        if fault == "scope":
            assert calls == []
    else:
        value = gate.read(w, 2)
        assert value["scope"] == "dev" and value["base_and_managed_catalogues_match"]
        assert calls[:2] == [("rollback", ()), ("SET TRANSACTION READ ONLY", ())]
        assert "PRIVATE" not in str(value)
    assert all(
        not sql.startswith(("INSERT", "UPDATE", "DELETE", "CREATE")) for sql, _ in calls
    )
