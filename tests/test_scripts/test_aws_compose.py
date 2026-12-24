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
def test_actual_aws_overlay_does_not_keep_json_file_driver_options(role, tmp_path):
    if shutil.which("docker") is None:
        pytest.skip("Docker Compose CLI unavailable; duplicate-key validation still runs")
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
    for name, service in config["services"].items():
        logging = service["logging"]
        assert logging["driver"] == "awslogs"
        assert logging["options"]["awslogs-stream"] == role + "/" + name
        assert logging["options"]["awslogs-group"] == "/jarvis/stage/platform"
        assert "max-size" not in logging["options"] and "max-file" not in logging["options"]
