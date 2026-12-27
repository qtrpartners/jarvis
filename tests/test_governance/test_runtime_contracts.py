"""Provider observations, missing counters and exclusive cloud publication faults."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from ctl.research import backends, service
from jobs.common.analysis import AnalysisDenied
from jobs.common.research import exports
from jobs.common.research.meter import cgroup_sample
from jobs.common.research.observability import Usage
from tests.test_research.test_lifecycle import submission as submission


def test_gcp_uses_container_started_condition_and_missing_is_unknown():
    now = datetime.now(UTC)
    value = SimpleNamespace(
        create_time=now - timedelta(seconds=150),
        start_time=now - timedelta(seconds=140),
        completion_time=now,
        conditions=[
            SimpleNamespace(
                type_="Started",
                state=SimpleNamespace(name="CONDITION_SUCCEEDED"),
                last_transition_time=now - timedelta(seconds=70),
            )
        ],
    )
    provider = backends.GCP.__new__(backends.GCP)
    provider.executions = SimpleNamespace(get_execution=lambda **kwargs: value)
    created, started, finished = provider.timing("owned")
    assert (finished - started).total_seconds() == 70
    assert (started - created).total_seconds() == 80
    value.conditions = []
    assert provider.timing("owned")[1] is None


@pytest.mark.parametrize("case", ["future", "naive", "negative", "missing"])
def test_invalid_native_queue_timestamps_are_never_healthy_zero(monkeypatch, case):
    now = datetime.now(UTC)
    values = {
        "future": (now, now + timedelta(seconds=2), None),
        "naive": (now.replace(tzinfo=None), now, None),
        "negative": (now, now - timedelta(seconds=2), None),
        "missing": (now, None, None),
    }
    monkeypatch.setattr(
        service, "backend", lambda *args: SimpleNamespace(timing=lambda identifier: values[case])
    )
    result = service.timing({"provider": "local", "identifier": "owned"}, {})
    assert (
        result["queue_seconds"] is None
        and result["queue_coverage"] == "native_timestamps_unavailable"
    )


def test_hidden_cgroups_and_unlimited_limits_do_not_become_zero_usage(tmp_path):
    hidden = cgroup_sample(tmp_path)
    assert hidden["source"] == "unavailable" and hidden["cpu_seconds"] is None
    (tmp_path / "cpu.stat").write_text("usage_usec 1000000\n")
    (tmp_path / "cpu.max").write_text("max 100000")
    (tmp_path / "memory.max").write_text("max")
    result = cgroup_sample(tmp_path)
    assert result["source"] == "cgroup_v2" and result["cpu_seconds"] == 1
    assert result["cpu_quota"] is None and result["memory_limit_bytes"] is None
    with pytest.raises(ValueError):
        Usage(
            resource_class="small",
            elapsed_seconds=float("nan"),
            source="unavailable",
            cloud="local",
            region="local",
        )


def test_cgroup_v1_unlimited_preserves_available_use(tmp_path):
    for path, value in {
        "cpuacct/cpuacct.usage": "1200000000",
        "cpu/cpu.cfs_quota_us": "-1",
        "cpu/cpu.cfs_period_us": "100000",
        "memory/memory.limit_in_bytes": "9223372036854771712",
        "memory/memory.max_usage_in_bytes": "26755072",
    }.items():
        target = tmp_path / path
        target.parent.mkdir(exist_ok=True)
        target.write_text(value)
    result = cgroup_sample(tmp_path)
    assert result["source"] == "cgroup_v1" and result["cpu_seconds"] == 1.2
    assert result["cpu_quota"] is None and result["memory_limit_bytes"] is None
    assert result["peak_memory_bytes"] == 26755072


def test_gcs_export_conditions_and_rollback_are_generation_scoped(monkeypatch):
    storage = pytest.importorskip("google.cloud.storage")
    calls = []

    class Blob:
        generation = 123

        def upload_from_string(self, data, **kwargs):
            calls.append(("upload", data, kwargs))

        def delete(self, **kwargs):
            calls.append(("delete", kwargs))

    blob = Blob()
    monkeypatch.setattr(
        storage,
        "Client",
        lambda: SimpleNamespace(bucket=lambda name: SimpleNamespace(blob=lambda key: blob)),
    )
    publication = exports.publish("gs://owned-bucket/approved/result.parquet", b"owned", "attempt")
    assert calls[0][2]["if_generation_match"] == 0
    assert blob.metadata["jarvis-governance-attempt"] == "attempt"
    exports.rollback(publication)
    assert calls[1][1]["if_generation_match"] == 123


def test_uncertain_cloud_upload_is_not_retried_or_deleted(monkeypatch):
    storage = pytest.importorskip("google.cloud.storage")
    calls = []

    class Blob:
        def upload_from_string(self, data, **kwargs):
            calls.append("upload")
            raise TimeoutError("private driver details")

        def delete(self, **kwargs):
            pytest.fail("ambiguous generation must not be deleted")

    monkeypatch.setattr(
        storage,
        "Client",
        lambda: SimpleNamespace(bucket=lambda name: SimpleNamespace(blob=lambda key: Blob())),
    )
    with pytest.raises(AnalysisDenied, match="unresolved") as error:
        exports.publish("gs://owned-bucket/approved/result.parquet", b"owned", "attempt")
    assert calls == ["upload"] and "private driver details" not in str(error.value)


@pytest.mark.parametrize("gpu", [False, True])
def test_native_allocation_readback_rejects_wrong_request_image_and_hardware(submission, gpu):
    from unittest.mock import Mock

    from google.cloud import run_v2

    from jobs.common import profiles
    from jobs.common.research.models import ResearchError, ResearchRequest

    original, _ = submission
    request = original
    cpu, memory = "2", "8Gi"
    limits = {"cpu": cpu, "memory": memory}
    if gpu:
        packages = {name: "1" for name in profiles.POLICY["profiles"]["gpu"]["required"]}
        identity = profiles.ProfileIdentity(
            profile="gpu",
            cloud="gcp",
            architecture="amd64",
            policy_hash=profiles.digest(profiles.POLICY),
            lock_hash=original.dependency_lock_hash,
            inventory=packages,
            inventory_hash=profiles.digest(packages),
        )
        request = ResearchRequest.model_validate(
            original.model_dump() | {"resource_class": "gpu-l4", "runtime_profile": identity}
        )
        limits = {"cpu": "4", "memory": "16Gi", "nvidia.com/gpu": "1"}
    execution = run_v2.Execution(
        template=run_v2.TaskTemplate(
            containers=[
                run_v2.Container(
                    image=request.image_reference,
                    resources=run_v2.ResourceRequirements(limits=limits),
                    env=[
                        run_v2.EnvVar(name="RP_RESEARCH_REQUEST", value=request.model_dump_json())
                    ],
                )
            ],
            node_selector=run_v2.NodeSelector(accelerator="nvidia-l4") if gpu else None,
        )
    )
    provider = backends.GCP.__new__(backends.GCP)
    provider.executions = Mock()
    provider.executions.get_execution.return_value = execution
    assert provider.measured_allocation("owned", request)["gpu"] == int(gpu)
    container = execution.template.containers[0]
    container.image = "wrong-image"
    with pytest.raises(ResearchError, match="allocation"):
        provider.measured_allocation("owned", request)
    container.image = request.image_reference
    container.resources.limits["cpu"] = "8"
    with pytest.raises(ResearchError, match="allocation"):
        provider.measured_allocation("owned", request)
    container.resources.limits.update(limits)
    container.resources.limits["nvidia.com/gpu"] = "0" if gpu else "1"
    with pytest.raises(ResearchError, match="accelerator"):
        provider.measured_allocation("owned", request)
    if gpu:
        container.resources.limits["nvidia.com/gpu"] = "1"
        execution.template.node_selector.accelerator = "nvidia-t4"
        with pytest.raises(ResearchError, match="hardware"):
            provider.measured_allocation("owned", request)
    container.env[0].value = original.model_copy(update={"actor": "another_user"}).model_dump_json()
    with pytest.raises(ResearchError, match="request"):
        provider.measured_allocation("owned", request)
