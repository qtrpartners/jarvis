"""EFS qualification refuses false sharing, denial and restore evidence."""

from unittest.mock import Mock

import pytest

from scripts.qualify_research_storage import Qualification


@pytest.fixture
def qualification():
    config = {
        "filesystem": "fs-a1",
        "access_point": "fsap-a1",
        "source_instance": "i-a1",
        "peer_instance": "i-a2",
        "denied_instance": "i-a3",
        "environment": "dev",
        "package_sha256": "a" * 64,
        "backup_vault": "research",
    }
    ec2, backup = Mock(), Mock()
    ec2.describe_instances.return_value = {
        "Reservations": [
            {
                "Instances": [
                    {"InstanceId": host, "Tags": [{"Key": "Environment", "Value": env}]}
                    for host, env in [("i-a1", "dev"), ("i-a2", "dev"), ("i-a3", "stage")]
                ]
            }
        ]
    }
    target = Qualification(config, Mock(), ec2, backup)
    target.execute = Mock(
        side_effect=[
            {"mounted": True, "sha256": "b" * 64},
            {"mounted": True, "sha256": "b" * 64},
            {"denied": True},
        ]
    )
    return target


def test_sharing_denial_and_independent_restore(qualification):
    target = qualification
    receipt = target.prepare()
    assert receipt["cross_environment_denied"]
    target.backup.describe_restore_job.return_value = {
        "Status": "COMPLETED",
        "CreatedResourceArn": "arn:aws:elasticfilesystem:region:account:file-system/fs-b1",
        "RecoveryPointArn": "original-backup",
    }
    target.backup.get_recovery_point_restore_metadata.return_value = {
        "RestoreMetadata": {"file-system-id": "fs-a1"}
    }
    target.execute = Mock(return_value={"mounted": True, "sha256": "b" * 64})
    report = target.verify_restore(receipt, "restore-1", "i-b1", "fs-b1", "fsap-b1", "restore")
    assert report["replacement_host_verified"]
    target.backup.get_recovery_point_restore_metadata.return_value = {
        "RestoreMetadata": {"file-system-id": "fs-wrong"}
    }
    with pytest.raises(RuntimeError, match="original file system"):
        target.verify_restore(receipt, "restore-1", "i-b1", "fs-b1", "fsap-b1", "")


def test_denial_is_mandatory_and_unknown_environment_fails(qualification):
    target = qualification
    target.execute.side_effect = [
        {"mounted": True, "sha256": "b"},
        {"mounted": True, "sha256": "b"},
        {"denied": False},
    ]
    with pytest.raises(RuntimeError, match="permission denial"):
        target.prepare()
    target.ec2.describe_instances.return_value["Reservations"][0]["Instances"][2]["Tags"] = []
    with pytest.raises(ValueError, match="environment tags"):
        target.prepare()


def test_restore_cannot_read_original_filesystem_or_host(qualification):
    target = qualification
    with pytest.raises(ValueError, match="independent replacement"):
        target.verify_restore({}, "restore", "i-a1", "fs-b1", "fsap-b1", "")
    with pytest.raises(ValueError, match="independent file system"):
        target.verify_restore({}, "restore", "i-b1", "fs-a1", "fsap-b1", "")
    with pytest.raises(ValueError, match="safe path"):
        target.verify_restore({}, "restore", "i-b1", "fs-b1", "fsap-b1", "../")
