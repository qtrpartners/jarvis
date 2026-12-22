from __future__ import annotations

import copy
import json
import stat
from pathlib import Path

import pytest

from ctl.aws_batch import image_revision
from ctl.commands import deploy
from ctl.release import Release

IMAGE = "123456789012.dkr.ecr.us-east-1.amazonaws.com/research/base@sha256:" + "a" * 64


def definition():
    return {
        "jobDefinitionName": "research-job",
        "jobDefinitionArn": "arn:aws:batch:us-east-1:123456789012:job-definition/research-job:4",
        "revision": 4,
        "status": "ACTIVE",
        "containerOrchestrationType": "ECS",
        "type": "container",
        "platformCapabilities": ["FARGATE"],
        "containerProperties": {
            "image": IMAGE.replace("a" * 64, "b" * 64),
            "jobRoleArn": "arn:aws:iam::123456789012:role/stage-job",
            "executionRoleArn": "arn:aws:iam::123456789012:role/stage-execution",
            "runtimePlatform": {"operatingSystemFamily": "LINUX", "cpuArchitecture": "X86_64"},
            "resourceRequirements": [
                {"type": "VCPU", "value": "2"},
                {"type": "MEMORY", "value": "8192"},
            ],
            "networkConfiguration": {"assignPublicIp": "DISABLED"},
            "environment": [
                {"name": "RP_RESOURCE_CONFIG", "value": '{"state":{"secret_id":"reference"}}'}
            ],
            "secrets": [
                {
                    "name": "PUBLIC_CA",
                    "valueFrom": "arn:aws:secretsmanager:us-east-1:123456789012:secret:ca-ABC123",
                }
            ],
            "logConfiguration": {
                "logDriver": "awslogs",
                "options": {"awslogs-group": "/aws/batch/stage"},
            },
        },
        "timeout": {"attemptDurationSeconds": 3630},
        "retryStrategy": {"attempts": 1},
        "parameters": {"purpose": "qualified"},
        "tags": {"environment": "stage"},
        "propagateTags": True,
        "consumableResourceProperties": {"consumableResourceList": []},
    }


def test_image_revision_preserves_identity_ledger_network_and_execution_contract():
    original = definition()
    frozen = copy.deepcopy(original)
    request = image_revision(original, IMAGE)
    assert original == frozen
    props = request["containerProperties"]
    assert props.pop("image") == IMAGE
    expected = frozen["containerProperties"]
    expected.pop("image")
    assert props == expected
    for key in [
        "timeout",
        "retryStrategy",
        "parameters",
        "tags",
        "propagateTags",
        "consumableResourceProperties",
    ]:
        assert request[key] == original[key]


def test_revision_matches_installed_aws_registration_schema():
    botocore = pytest.importorskip("botocore.session")
    validate = pytest.importorskip("botocore.validate")
    model = botocore.Session().get_service_model("batch")
    validate.validate_parameters(
        image_revision(definition(), IMAGE),
        model.operation_model("RegisterJobDefinition").input_shape,
    )


@pytest.mark.parametrize(
    "field", ["ecsProperties", "eksProperties", "nodeProperties", "unreviewedField"]
)
def test_revision_refuses_to_drop_unsupported_settings(field):
    current = definition()
    current[field] = {"setting": "must-not-disappear"}
    with pytest.raises(ValueError, match="unsupported"):
        image_revision(current, IMAGE)


@pytest.mark.parametrize(
    "image", ["registry/image:latest", "registry/image@sha256:abc", "bad\nimage@sha256:" + "a" * 64]
)
def test_revision_requires_digest_pin(image):
    with pytest.raises(ValueError, match="immutable"):
        image_revision(definition(), image)


def test_aws_deployment_uses_private_ephemeral_registration_file(monkeypatch):
    monkeypatch.setattr(deploy, "capture", lambda _: json.dumps(definition()))
    paths = []

    def register(command):
        argument = command[command.index("--cli-input-json") + 1]
        assert argument.startswith("file://")
        path = Path(argument[7:])
        paths.append(path)
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        request = json.loads(path.read_text())
        assert request["containerProperties"]["image"] == IMAGE.replace("@", ":candidate@")
        assert request["retryStrategy"] == {"attempts": 1}

    monkeypatch.setattr(deploy, "sh", register)
    deploy._update_batch_image(
        {"RP_CLOUD": "aws", "IMAGE": IMAGE.split("@")[0], "RP_REGION": "us-east-1"},
        Release("candidate", "sha256:" + "a" * 64),
    )
    assert paths and all(not path.exists() for path in paths)
