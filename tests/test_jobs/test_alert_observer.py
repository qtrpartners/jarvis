"""Operational facts never substitute unknown evidence with healthy defaults."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jobs.common import alert_observer as observer

NOW = datetime(2026, 12, 21, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def events(monkeypatch):
    result = []
    monkeypatch.setattr(
        observer, "emit", lambda name, value, **dims: result.append((name, value, dims))
    )
    return result


def facts(**values):
    return observer.Guardrails(observed_at=NOW, evidence_reference="test-only", **values)


@pytest.mark.parametrize("age,expected", [(0, 0), (27, 1), (49, 2)])
def test_backup_ages(events, age, expected):
    result = observer.assess_guardrails(
        facts(backup_last_success=NOW - timedelta(hours=age), backup_latest_state="succeeded"), NOW
    )
    assert result["backup"] == expected
    assert result["credentials"] is None


def test_failed_and_future_backup(events):
    assert (
        observer.assess_guardrails(
            facts(backup_last_success=NOW, backup_latest_state="failed"), NOW
        )["backup"]
        == 2
    )
    with pytest.raises(ValueError):
        observer.assess_guardrails(
            facts(backup_last_success=NOW + timedelta(seconds=1), backup_latest_state="succeeded"),
            NOW,
        )


@pytest.mark.parametrize("days,expected", [(-1, 2), (1, 2), (5, 1), (8, 0)])
def test_explicit_credential_inventory(events, days, expected):
    result = observer.assess_guardrails(
        facts(
            keyless_only=False,
            credentials=[{"logical_id": "vendor_token", "expires_at": NOW + timedelta(days=days)}],
        ),
        NOW,
    )
    assert result["credentials"] == expected
    assert all(value >= 0 for _, value, _ in events)
    assert "vendor_token" not in repr(events)


@pytest.mark.parametrize(
    "values,expected",
    [
        ({}, None),
        ({"keyless_only": True}, None),
        ({"keyless_only": True, "credentials": []}, 0),
        ({"keyless_only": False, "credentials": []}, None),
    ],
)
def test_keyless_requires_explicit_inventory(events, values, expected):
    assert observer.assess_guardrails(facts(**values), NOW)["credentials"] == expected


def test_duplicate_credentials_rejected(events):
    credential = {"logical_id": "duplicate", "expires_at": NOW}
    with pytest.raises(ValueError):
        observer.assess_guardrails(facts(keyless_only=False, credentials=[credential] * 2), NOW)


@pytest.mark.parametrize("days,overdue,expected", [(30, 0, 0), (32, 0, 1), (46, 0, 2), (0, 1, 2)])
def test_dependency_review(events, days, overdue, expected):
    result = observer.assess_guardrails(
        facts(
            dependency_reviewed_at=NOW - timedelta(days=days),
            critical_vulnerabilities_overdue=overdue,
        ),
        NOW,
    )
    assert result["dependencies"] == expected


def test_drift_requires_complete_comparable_inventory(events):
    deployments = [
        {
            "role": role,
            "identity_kind": "registry_manifest_digest",
            "desired_image": "sha256:" + "a" * 64,
            "observed_image": "sha256:" + "a" * 64,
            "desired_config": "b" * 64,
            "observed_config": "b" * 64,
        }
        for role in ["control", "feed", "notebook"]
    ]
    assert observer.assess_guardrails(facts(deployments=deployments[:2]), NOW)["deployment"] is None
    assert observer.assess_guardrails(facts(deployments=deployments), NOW)["deployment"] == 0
    deployments[0]["observed_config"] = "c" * 64
    assert observer.assess_guardrails(facts(deployments=deployments), NOW)["deployment"] == 2


def test_stale_evidence_is_unknown(events):
    old = facts(keyless_only=True, credentials=[]).model_copy(
        update={"observed_at": NOW - timedelta(seconds=901)}
    )
    assert all(value is None for value in observer.assess_guardrails(old, NOW).values())
    assert events == []


@pytest.mark.parametrize("evidence", [None, observer.Evidence(environment="prod")])
def test_missing_and_wrong_environment_emit_only_unknown(events, evidence):
    assert observer.export(evidence, "stage", NOW) is False
    assert all(value == 0 for _, value, _ in events)
    assert sum(name == "slo_evidence_known" for name, _, _ in events) == sum(
        len(item.streams) for item in observer.POLICY.objectives.values()
    )


def test_known_breach_is_not_hidden_by_partial_unknown(events, monkeypatch):
    objective, definition = next(iter(observer.POLICY.objectives.items()))
    monkeypatch.setattr(
        observer,
        "review",
        lambda *args, **kwargs: {
            "stale": False,
            "objectives": [
                {
                    "objective": objective,
                    "stream": definition.streams[0],
                    "state": "invariant_breach",
                    "unknown": 1,
                }
            ],
        },
    )
    measurements = observer.Measurements.model_construct(environment="stage")
    observer.export(
        observer.Evidence.model_construct(environment="stage", service_objectives=measurements),
        "stage",
        NOW,
    )
    assert (
        "slo_guardrail_breaches",
        1,
        {"objective": objective, "stream": definition.streams[0]},
    ) in events
    assert not any(name == "slo_budget_consumed_ratio" for name, _, _ in events)


def test_file_boundaries(events, tmp_path, monkeypatch):
    monkeypatch.setenv("RP_ENV", "stage")
    source = tmp_path / "facts.json"
    source.write_text(json.dumps({"environment": "stage"}))
    alias = tmp_path / "alias.json"
    alias.symlink_to(source)
    assert observer.observe_file(alias) is False
    source.write_text(" " * 1_000_001)
    assert observer.observe_file(source) is False
    monkeypatch.setenv("RP_ALERT_EVIDENCE_FILE", str(source))
    assert observer.observe_file() is False
    assert all(value == 0 for _, value, _ in events)


def test_packaged_policy_and_alert_catalog():
    assert (ROOT / "config/operations/service-objectives.v1.json").read_bytes() == (
        ROOT / "jobs/common/service-objectives.v1.json"
    ).read_bytes()
    catalog = json.loads((ROOT / "jobs/common/platform-metrics.v1.json").read_text())
    rules = json.loads((ROOT / "config/operations/alerts.v1.json").read_text())
    assert set(catalog["label_values"]["objective"]) == set(observer.POLICY.objectives)
    for rule in rules["rules"].values():
        assert set(rule["dimensions"]) <= set(catalog["metrics"][rule["metric"]]["labels"])
        assert (ROOT / rule["runbook"]).is_file()
    assert "notebook" not in rules["rules"]["container_failed"]["test"]


@pytest.mark.parametrize("days_old,expected", [(0, True), (8, False)])
def test_real_review_exports_only_fresh_budget_evidence(events, days_old, expected):
    end = NOW - timedelta(days=days_old)
    start = end - timedelta(days=30)
    observations = []
    for name, definition in observer.POLICY.objectives.items():
        for stream in definition.streams:
            eligible = (
                43200
                if definition.unit == "minute"
                else observer.POLICY.schedules[stream].expected(start, end)
                if definition.unit == "scheduled_partition"
                else 1
            )
            observations.append(
                {
                    "objective": name,
                    "stream": stream,
                    "eligible": eligible,
                    "good": eligible,
                    "unknown": 0,
                    "evidence_reference": "synthetic-only",
                }
            )
    evidence = observer.Evidence.model_validate(
        {
            "environment": "stage",
            "service_objectives": {
                "schema_version": 1,
                "policy_id": observer.POLICY.policy_id,
                "environment": "stage",
                "window_start": start,
                "window_end": end,
                "generated_at": end,
                "observations": observations,
            },
        }
    )
    assert not observer.export(evidence, "stage", NOW)  # Operational inventory still unknown.
    values = [value for name, value, _ in events if name == "slo_evidence_known"]
    assert values and all(value == int(expected) for value in values)
    ratios = [value for name, value, _ in events if name == "slo_budget_consumed_ratio"]
    assert bool(ratios) == expected
    assert all(value == 0 for value in ratios)
