"""Provider dispatch wiring.

Does not call any cloud. Asserts the mapping is complete and that the memory
conversion AWS Batch needs is right, because '4Gi' silently becoming 4 MiB is
the kind of unit bug that only shows up under load.
"""

from __future__ import annotations

import pytest

pytest.importorskip("airflow", reason="airflow not installed in this environment")

from dags._providers import DISPATCHERS, _env_pairs, _memory_mib  # noqa: E402
from jobs.common.cloud import Cloud  # noqa: E402


def test_every_cloud_has_a_dispatcher():
    for cloud in (Cloud.GCP, Cloud.AWS, Cloud.AZURE):
        assert cloud in DISPATCHERS


@pytest.mark.parametrize(
    ("value", "expected"),
    [("4Gi", 4096), ("32Gi", 32768), ("512Mi", 512), ("2G", 2048), ("1024", 1024)],
)
def test_memory_quantities_convert_to_mib(value: str, expected: int):
    assert _memory_mib(value) == expected


def test_dispatchers_share_a_signature():
    """They are interchangeable or the abstraction is a lie."""
    import inspect

    signatures = {
        cloud: list(inspect.signature(fn).parameters) for cloud, fn in DISPATCHERS.items()
    }
    assert len(set(map(tuple, signatures.values()))) == 1, signatures


def test_batch_overrides_reject_secret_values():
    with pytest.raises(ValueError, match="RP_VENDOR_CREDENTIAL"):
        _env_pairs({"RP_VENDOR_CREDENTIAL": "do-not-ship"})


def test_batch_overrides_allow_non_secret_configuration():
    assert _env_pairs({"RP_VAR_LOOKBACK_DAYS": "500"}) == [
        {"name": "RP_VAR_LOOKBACK_DAYS", "value": "500"}
    ]


@pytest.mark.parametrize("cloud", [Cloud.GCP, Cloud.AWS, Cloud.AZURE])
def test_class_shape_deadline_and_labels_reach_provider(cloud, monkeypatch):
    import sys
    from types import ModuleType

    from jobs.common.resources import resource_class

    captured = {}

    def operator(**kwargs):
        captured.update(kwargs)
        return kwargs

    paths = {
        Cloud.GCP: (
            "airflow.providers.google.cloud.operators.cloud_run",
            "CloudRunExecuteJobOperator",
        ),
        Cloud.AWS: ("airflow.providers.amazon.aws.operators.batch", "BatchOperator"),
        Cloud.AZURE: (
            "airflow.providers.microsoft.azure.operators.container_instances",
            "AzureContainerInstancesOperator",
        ),
    }
    path, symbol = paths[cloud]
    fake = ModuleType(path)
    setattr(fake, symbol, operator)
    monkeypatch.setitem(sys.modules, path, fake)
    for key, value in {
        "RP_ENV": "dev",
        "RP_PROJECT_ID": "test",
        "RP_REGION": "us-east-1",
        "RP_BATCH_JOB_DEFINITION": (
            "arn:aws:batch:us-east-1:123456789012:job-definition/research-job:4"
        ),
        "RP_BATCH_JOB_QUEUE": "queue",
        "RP_STORAGE_URI": "abfs://data",
        "RP_SCRATCH_URI": "abfs://scratch",
        "RP_RESOURCE_GROUP": "group",
        "RP_IMAGE": "registry/image",
        "RP_IMAGE_TAG": "tag",
        "RP_AZURE_JOB_IDENTITY_ID": "identity",
        "RP_AZURE_ACI_SUBNET_ID": "subnet",
    }.items():
        monkeypatch.setenv(key, value)
    for name in ("small", "medium", "large-memory"):
        shape = resource_class(name)
        DISPATCHERS[cloud]("job", ["job", "build_pnl"], {"RP_RESOURCE_CLASS": name}, name)
        assert captured["execution_timeout"].total_seconds() == shape["timeout_seconds"] + 600
        if cloud == Cloud.GCP:
            assert captured["job_name"].endswith(name if name != "medium" else "research-job")
            assert captured["overrides"]["timeout"] == f"{shape['timeout_seconds'] + 30}s"
        elif cloud == Cloud.AWS:
            assert captured["container_overrides"]["resourceRequirements"] == [
                {"type": "VCPU", "value": str(shape["cpu"])},
                {"type": "MEMORY", "value": str(shape["memory_gib"] * 1024)},
            ]
            assert captured["submit_job_timeout"] == shape["timeout_seconds"] + 30
            assert captured["tags"]["resource_class"] == name
        else:
            assert captured["cpu"] == shape["cpu"]
            assert captured["memory_in_gb"] == shape["memory_gib"]
            assert captured["tags"]["resource_class"] == name
