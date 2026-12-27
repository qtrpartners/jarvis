"""Cost qualification uses complete native lifetime, never repaired counters."""

import copy
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jobs.common.research.cost_evidence import gcp_container_billing, main
from jobs.common.research.observability import Billing, ContainerLifetime, RateCard, compare_cost

EVIDENCE = Path("docs/evidence/research")
RETAINED = EVIDENCE / "rex004-2026-12-27"
RECONCILED = EVIDENCE / "rex004-cost-reconciliation-2026-12-27"


def price():
    return RateCard.model_validate_json(
        Path("config/research/gcp-rate-card.example.json").read_text()
    )


def native_billing(estimated=90, observed=100):
    """Synthetic full native events for cost arithmetic and PostgreSQL scope tests."""
    end = datetime.now(UTC)
    return Billing(
        region="us-central1",
        resource_class="small",
        workload_reference="projects/test/locations/us-central1/jobs/research/executions/research-one",
        estimated_billable_seconds=estimated,
        observed_billable_seconds=observed,
        source="gcp_run_container_lifecycle",
        lifetime=ContainerLifetime(
            started_at=end - timedelta(seconds=observed),
            meter_emitted_at=end,
            exited_at=end,
            execution_completed_at=end,
            instance_id="a" * 64,
            image="test/image@sha256:" + "a" * 64,
            source_revision="a" * 40,
            evidence_sha256="a" * 64,
            cpu=1,
            memory_gib=2,
        ),
    )


def retained():
    execution = json.loads((RETAINED / "cost-probe-clean-execution.json").read_text())
    events = json.loads((RECONCILED / "clean-provider-runtime-events.json").read_text())["entries"]
    candidate = json.loads((RETAINED / "candidate.json").read_text())
    args = dict(
        environment="stage",
        cost_project="rex004",
        cost_owner="qualification_ops",
        allocation="small",
        expected_image=candidate["image"],
        expected_revision=candidate["source"],
    )
    return execution, events, args


def test_clean_retained_runtime_passes_unchanged_gate_against_native_lifetime():
    execution, events, args = retained()
    bill = gcp_container_billing(execution, events, **args)
    assert bill.estimated_billable_seconds == 180.000615998
    assert bill.observed_billable_seconds == 181.10809
    assert bill.lifetime.started_at.isoformat() == "2026-12-27T13:22:12.118709+00:00"
    result = compare_cost(bill, price())
    assert result["estimated_usd"] == "0.00396220"
    assert result["observed_allocation_estimate_usd"] == "0.00398640"
    assert result["relative_error"] == "0.006070640176600441501103752759"
    assert result["tolerance_relative"] == "0.10"
    assert result["state"] == "within_tolerance" and result["invoice"] is False
    assert result["observed_coverage"] == "native_started_to_container_exit"
    assert Billing.model_validate_json(bill.model_dump_json()) == bill


@pytest.mark.parametrize(
    "estimated,observed,state",
    [(90, 100, "within_tolerance"), (89.8, 100, "outside_tolerance"), (30, 60, "within_tolerance")],
)
def test_exact_ten_percent_minimum_and_upward_quantum(estimated, observed, state):
    result = compare_cost(native_billing(estimated, observed), price())
    assert result["state"] == state
    assert result["tolerance_relative"] == "0.10"
    assert price().cost(1, 2, 0, 60.00001) == "0.00132220"


def test_old_counter_observation_is_preserved_but_cannot_qualify():
    retained_result = json.loads((RETAINED / "cost-probe-clean-result.json").read_text())
    old = Billing.model_validate(retained_result["billing_inputs"])
    assert old.observed_billable_seconds == 158.404016743
    assert compare_cost(old, price()) == {
        "state": "unknown",
        "reason": "counter_not_full_lifetime_evidence",
    }
    assert retained_result["accepted"] is False


@pytest.mark.parametrize(
    "fault",
    [
        "provisioning_instead_of_start",
        "missing_start",
        "missing_exit",
        "duplicate_exit",
        "wrong_execution",
        "wrong_instance",
        "wrong_region",
        "wrong_attempt",
        "wrong_task",
        "missing_meter",
        "failed_exit",
        "retries",
        "tasks",
        "sidecar",
        "failed_execution",
        "changed_allocation",
        "boost",
        "idle",
        "unfrozen_image",
        "wrong_owner",
        "wrong_revision",
        "nan_meter",
        "meter_outside_container",
        "naive_start",
        "exit_after_completion",
        "untrusted_command",
        "cgroup_allocation",
        "short_meter",
    ],
)
def test_incomplete_ambiguous_or_foreign_native_evidence_is_rejected(fault):
    execution, events, args = copy.deepcopy(retained())
    meter = next(e for e in events if "jsonPayload" in e)
    exit_event = next(e for e in events if "textPayload" in e)
    container = execution["template"]["containers"][0]
    start = next(c for c in execution["conditions"] if c["type"] == "Started")
    if fault == "provisioning_instead_of_start":
        execution["conditions"] = [c for c in execution["conditions"] if c["type"] != "Started"]
    elif fault == "missing_start":
        del start["lastTransitionTime"]
    elif fault == "missing_exit":
        events.remove(exit_event)
    elif fault == "duplicate_exit":
        events.append(copy.deepcopy(exit_event))
    elif fault == "wrong_execution":
        exit_event["labels"]["run.googleapis.com/execution_name"] = "foreign"
    elif fault == "wrong_instance":
        exit_event["labels"]["instanceId"] = "b" * 64
    elif fault == "wrong_region":
        exit_event["resource"]["labels"]["location"] = "us-east1"
    elif fault in {"wrong_attempt", "wrong_task"}:
        key = "run.googleapis.com/" + ("task_attempt" if fault == "wrong_attempt" else "task_index")
        exit_event["labels"][key] = "1"
    elif fault == "missing_meter":
        events.remove(meter)
    elif fault == "failed_exit":
        exit_event["textPayload"] = "Container called exit(1)."
    elif fault == "retries":
        execution["template"]["maxRetries"] = 1
    elif fault == "tasks":
        execution["taskCount"] = 2
    elif fault == "sidecar":
        execution["template"]["containers"].append(copy.deepcopy(container))
    elif fault == "failed_execution":
        execution["failedCount"] = 1
    elif fault == "changed_allocation":
        container["resources"]["limits"]["cpu"] = "2"
    elif fault in {"boost", "idle"}:
        container["resources"]["startupCpuBoost" if fault == "boost" else "cpuIdle"] = True
    elif fault == "unfrozen_image":
        container["image"] = "test/image:latest"
    elif fault in {"wrong_owner", "wrong_revision"}:
        key = "RP_COST_OWNER" if fault == "wrong_owner" else "RP_REX004_SOURCE_REVISION"
        next(v for v in container["env"] if v["name"] == key)["value"] = "foreign"
    elif fault == "nan_meter":
        meter["jsonPayload"]["elapsed_seconds"] = float("nan")
    elif fault == "meter_outside_container":
        meter["jsonPayload"]["elapsed_seconds"] = 200
    elif fault == "naive_start":
        start["lastTransitionTime"] = "2026-12-27T13:22:12"
    elif fault == "exit_after_completion":
        exit_event["timestamp"] = "2026-12-27T13:25:20Z"
    elif fault == "untrusted_command":
        container["command"] = ["sh", "-c"]
    elif fault == "cgroup_allocation":
        meter["jsonPayload"]["memory_limit_bytes"] = 1024**3
    elif fault == "short_meter":
        meter["jsonPayload"]["elapsed_seconds"] = 150
    with pytest.raises((ValueError, KeyError)):
        gcp_container_billing(execution, events, **args)


def test_unpriced_scope_and_zero_price_are_not_accuracy_evidence():
    bill = native_billing()
    assert (
        compare_cost(bill, price().model_copy(update={"region": "us-east1"}))["state"] == "unknown"
    )
    zero = price().model_copy(update={"cpu_second": 0, "memory_gib_second": 0, "gpu_second": 0})
    assert compare_cost(bill, zero)["state"] == "unknown"
    with pytest.raises(ValueError):
        Billing.model_validate(bill.model_dump() | {"observed_billable_seconds": 90})


def test_pricing_minimum_and_quantum_cannot_change_the_qualification_contract():
    bill = native_billing()
    for update in ({"minimum_seconds": 300}, {"quantum_seconds": 60}):
        assert compare_cost(bill, price().model_copy(update=update)) == {
            "state": "unknown",
            "reason": "rate_billing_contract_mismatch",
        }


def test_retained_gate_cli_and_truncated_provider_response(tmp_path, capsys):
    args = [
        "--execution",
        str(RETAINED / "cost-probe-clean-execution.json"),
        "--events",
        str(RECONCILED / "clean-provider-runtime-events.json"),
        "--candidate",
        str(RETAINED / "candidate.json"),
        "--rate-card",
        "config/research/gcp-rate-card.example.json",
        "--environment",
        "stage",
        "--cost-project",
        "rex004",
        "--cost-owner",
        "qualification_ops",
        "--resource-class",
        "small",
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["comparison"]["state"] == "within_tolerance"
    events = json.loads((RECONCILED / "clean-provider-runtime-events.json").read_text())
    events["nextPageToken"] = "PRIVATE_TOKEN_NOT_FOR_OUTPUT"
    path = tmp_path / "truncated.json"
    path.write_text(json.dumps(events))
    args[args.index("--events") + 1] = str(path)
    assert main(args) == 2
    output = capsys.readouterr()
    assert not output.out and "PRIVATE_TOKEN_NOT_FOR_OUTPUT" not in output.err


def test_retained_gate_cli_fails_an_outside_tolerance_workload(tmp_path, capsys):
    events = json.loads((RECONCILED / "clean-provider-runtime-events.json").read_text())
    next(e for e in events["entries"] if "jsonPayload" in e)["jsonPayload"]["elapsed_seconds"] = 150
    path = tmp_path / "outside.json"
    path.write_text(json.dumps(events))
    execution = json.loads((RETAINED / "cost-probe-clean-execution.json").read_text())
    execution["template"]["containers"][0]["args"][3] = "150"
    execution_path = tmp_path / "slow-lifecycle.json"
    execution_path.write_text(json.dumps(execution))
    assert (
        main(
            [
                "--execution",
                str(execution_path),
                "--events",
                str(path),
                "--candidate",
                str(RETAINED / "candidate.json"),
                "--rate-card",
                "config/research/gcp-rate-card.example.json",
                "--environment",
                "stage",
                "--cost-project",
                "rex004",
                "--cost-owner",
                "qualification_ops",
                "--resource-class",
                "small",
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["comparison"]["state"] == "outside_tolerance"
