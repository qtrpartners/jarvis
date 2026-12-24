"""Validate real Compose merging and reject explicit duplicate YAML keys."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


def assert_unique_yaml_keys(path: Path) -> None:
    visited = set()

    def visit(node):
        if id(node) in visited:
            return
        visited.add(id(node))
        if isinstance(node, yaml.MappingNode):
            names = [key.value for key, _ in node.value if key.tag != "tag:yaml.org,2002:merge"]
            assert len(names) == len(set(names)), f"duplicate explicit YAML key: {path}"
            for key, value in node.value:
                visit(key)
                visit(value)
        elif isinstance(node, yaml.SequenceNode):
            for value in node.value:
                visit(value)

    visit(yaml.compose(path.read_text()))


def test_all_compose_files_have_unique_explicit_keys():
    for path in Path("compose").glob("*.yml"):
        assert_unique_yaml_keys(path)


@pytest.mark.parametrize("role", ["control", "feed", "notebook"])
def test_actual_aws_overlay_does_not_keep_json_file_driver_options(role, tmp_path, monkeypatch):
    if shutil.which("docker") is None:
        pytest.skip("Docker Compose CLI unavailable; duplicate-key validation still runs")
    # Compose gives the caller environment precedence over --env-file. Keep this
    # AWS fixture independent of the suite's provider-specific region defaults.
    monkeypatch.setenv("RP_REGION", "us-east-1")
    environment = tmp_path / "runtime.env"
    environment.write_text(
        "IMAGE=example.invalid/test\nIMAGE_TAG=fixture\nRP_ENV=stage\nRP_CLOUD=aws\n"
        "RP_REGION=us-east-1\nRP_STORAGE_URI=s3://jarvis-stage-data\n"
        "RP_SCRATCH_URI=s3://jarvis-stage-scratch\n"
        "RP_AWS_PLATFORM_LOG_GROUP=/jarvis/stage/platform\n"
        "AIRFLOW_DB_HOST=fixture.invalid\nAIRFLOW_DB_USER=fixture\n"
        "AIRFLOW_DB_NAME=airflow\nAIRFLOW_REMOTE_LOGS=s3://jarvis-stage-logs\n"
    )
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            str(environment),
            "-f",
            f"compose/{role}.yml",
            "-f",
            f"compose/{role}.aws.yml",
            "config",
            "--format",
            "json",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    config = json.loads(result.stdout)
    if role == "control":
        metrics = config["services"]["metrics"]["environment"]
        assert metrics["AWS_REGION"] == metrics["RP_REGION"] == "us-east-1"
        assert metrics["AWS_DEFAULT_REGION"] == metrics["RP_REGION"]
    for name, service in config["services"].items():
        logging = service["logging"]
        assert logging["driver"] == "awslogs"
        assert logging["options"]["awslogs-stream"] == role + "/" + name
        assert logging["options"]["awslogs-group"] == "/jarvis/stage/platform"
        assert "max-size" not in logging["options"] and "max-file" not in logging["options"]


def test_secrets_backend_initialization_requires_the_rendered_aws_region(monkeypatch, tmp_path):
    backend_module = pytest.importorskip("airflow.providers.amazon.aws.secrets.secrets_manager")
    from botocore.client import BaseClient
    from botocore.exceptions import NoRegionError

    for name in [
        "AWS_REGION",
        "AWS_DEFAULT_REGION",
        "AWS_PROFILE",
        "AWS_DEFAULT_PROFILE",
        "AWS_SESSION_TOKEN",
    ]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "no-config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "no-credentials"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "offline-test-not-a-credential")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "offline-test-not-a-credential")
    monkeypatch.setenv("RP_REGION", "us-east-1")

    def no_api(*args, **kwargs):
        pytest.fail("Client initialization must not make a provider API call")

    monkeypatch.setattr(BaseClient, "_make_api_call", no_api)
    with pytest.raises(NoRegionError):
        _ = backend_module.SecretsManagerBackend(config_prefix="airflow/config").client
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    client = backend_module.SecretsManagerBackend(config_prefix="airflow/config").client
    assert client.meta.region_name == "us-east-1"
