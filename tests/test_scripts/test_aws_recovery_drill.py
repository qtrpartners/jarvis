"""Restore ownership, time bounds and immutable accounting; no cloud execution."""

import io
import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

boto3 = pytest.importorskip("boto3")
from botocore.stub import ANY, Stubber  # noqa: E402

from scripts.aws_recovery_drill import (  # noqa: E402
    Approval,
    Configuration,
    Drill,
    RecoveryError,
    ledger_snapshot,
)


@pytest.fixture
def drill():
    now = datetime.now(UTC)
    config = Configuration(
        account="123456789012",
        region="us-east-1",
        environment="stage",
        probe="a" * 32,
        databases={"metadata": "jarvis-stage-airflow", "admission": "jarvis-stage-admission"},
        recovery_security_group="sg-12345678",
        notebook_volume="vol-12345678",
        scratch_bucket="jarvis-stage-scratch",
        backup_bucket="jarvis-stage-backup",
        backup_key="arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111",
        state_bucket="jarvis-stage-state",
        state_key="jarvis/stage/platform.tfstate",
        state_version="accepted-version",
    )
    approval = Approval(
        decision="approved",
        owner="Fixture owner",
        review_commit="b" * 40,
        start=now - timedelta(minutes=1),
        change_cutoff=now + timedelta(minutes=89),
        end=now + timedelta(minutes=239),
    )
    value = Drill.__new__(Drill)
    value.c, value.approval, value.clock = config, approval, lambda: now
    value.created_databases, value.created_snapshots, value.created_volumes = {}, set(), set()
    value.s3, value.ec2, value.rds = Mock(), Mock(), Mock()
    value.s3.put_object.return_value = {"VersionId": "owned-receipt"}
    value.sleep = Mock()
    return value


def test_expired_window_blocks_creation_but_allows_bounded_recovery(drill):
    drill.clock = lambda: drill.approval.change_cutoff
    with pytest.raises(RecoveryError, match="boundary"):
        drill.snapshot_notebook()
    drill.ec2.create_snapshot.assert_not_called()
    drill.guard(recovery=True)
    drill.clock = lambda: drill.approval.end
    with pytest.raises(RecoveryError):
        drill.guard(recovery=True)


def test_wrong_probe_tags_and_source_volume_cannot_be_deleted(drill):
    drill.created_volumes.add(drill.c.notebook_volume)
    drill.ec2.describe_volumes.return_value = {
        "Volumes": [
            {
                "VolumeId": drill.c.notebook_volume,
                "Tags": drill.tags(),
                "State": "available",
                "SnapshotId": "snap-12345678",
            }
        ]
    }
    with pytest.raises(RecoveryError, match="refusing"):
        drill.cleanup_notebook()
    drill.ec2.delete_volume.assert_not_called()
    with pytest.raises(RecoveryError, match="owned"):
        drill.owned([{"Key": "Environment", "Value": "prod"}])


def test_cleanup_refuses_a_live_source_even_if_supplied_as_created(drill):
    drill.created_databases[drill.c.databases["admission"]] = "admission"
    with pytest.raises(RecoveryError, match="source"):
        drill.cleanup_sql()
    drill.rds.modify_db_instance.assert_not_called()
    drill.rds.delete_db_instance.assert_not_called()


def test_state_restore_preserves_live_key_and_never_records_state_secrets(drill):
    objects = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="fixture", aws_secret_access_key="fixture"
    )
    drill.s3 = objects
    state = json.dumps(
        {"lineage": "owned-lineage", "serial": 12, "private": "fixture-not-to-be-recorded"}
    ).encode()
    with Stubber(objects) as stub:
        stub.add_response(
            "head_object",
            {"VersionId": "accepted-version", "ServerSideEncryption": "aws:kms"},
            {"Bucket": drill.c.state_bucket, "Key": drill.c.state_key},
        )
        stub.add_response(
            "get_object",
            {"Body": io.BytesIO(state)},
            {
                "Bucket": drill.c.state_bucket,
                "Key": drill.c.state_key,
                "VersionId": "accepted-version",
            },
        )
        key = f"operations/recovery/{drill.c.probe}/isolated.tfstate"
        stub.add_response(
            "put_object",
            {"VersionId": "isolated-copy"},
            {
                "Bucket": drill.c.backup_bucket,
                "Key": key,
                "Body": state,
                "IfNoneMatch": "*",
                "ServerSideEncryption": "aws:kms",
                "SSEKMSKeyId": drill.c.backup_key,
            },
        )
        stub.add_response(
            "get_object",
            {"Body": io.BytesIO(state)},
            {"Bucket": drill.c.backup_bucket, "Key": key, "VersionId": "isolated-copy"},
        )
        stub.add_response(
            "put_object",
            {"VersionId": "receipt"},
            {
                "Bucket": drill.c.backup_bucket,
                "Key": f"operations/recovery/{drill.c.probe}/state.json",
                "IfNoneMatch": "*",
                "ServerSideEncryption": "aws:kms",
                "SSEKMSKeyId": drill.c.backup_key,
                "Body": ANY,
            },
        )
        receipt = drill.restore_state()
    assert receipt["live_state_modified"] is False and receipt["serial"] == 12
    assert "fixture-not-to-be-recorded" not in json.dumps(receipt)


def test_state_drift_is_rejected_before_any_backup_write(drill):
    drill.s3.head_object.return_value = {
        "VersionId": "unreviewed-version",
        "ServerSideEncryption": "aws:kms",
    }
    with pytest.raises(RecoveryError, match="changed"):
        drill.restore_state()
    drill.s3.put_object.assert_not_called()


def test_restored_ledger_keeps_failed_charges_separate_by_utc_day():
    rows = [
        ("first", "small", 1, 2, 1830, 3660, "failed", "{}", "stage", "2026-12-23"),
        ("second", "small", 1, 2, 1830, 3660, "running", "{}", "stage", "2026-12-24"),
    ]
    connection = Mock()
    connection.info.get_parameters.return_value = {"sslmode": "verify-full"}
    connection.transaction.return_value = nullcontext()
    connection.execute.side_effect = lambda sql: SimpleNamespace(
        fetchall=lambda: rows if "resource_attempt" in sql else [("stage", "catalogue-digest")]
    )
    receipt = ledger_snapshot(connection)
    assert receipt["attempts"] == 2 and receipt["read_only"]
    assert receipt["charged_by_scope_and_day"]["stage/2026-12-23"]["cpu_seconds"] == 1830
    assert receipt["charged_by_scope_and_day"]["stage/2026-12-24"]["memory_seconds"] == 3660
    assert "first" not in json.dumps(receipt) and "running" not in json.dumps(receipt)
    assert all(
        not call.args[0].startswith(("UPDATE", "DELETE", "INSERT"))
        for call in connection.execute.call_args_list
    )


def test_unverified_sql_connection_cannot_qualify_restore():
    connection = Mock()
    connection.info.get_parameters.return_value = {"sslmode": "require"}
    with pytest.raises(RecoveryError, match="verified TLS"):
        ledger_snapshot(connection)
    connection.execute.assert_not_called()


@pytest.mark.parametrize("backup_lag_seconds", [0, 10])
def test_actual_rds_schema_keeps_pitr_target_private_and_source_unchanged(
    drill, backup_lag_seconds
):
    rds = boto3.client(
        "rds", region_name="us-east-1", aws_access_key_id="fixture", aws_secret_access_key="fixture"
    )
    drill.rds = rds
    source = {
        "DBInstanceIdentifier": "jarvis-stage-airflow",
        "DBInstanceStatus": "available",
        "DBInstanceClass": "db.t4g.micro",
        "PubliclyAccessible": False,
        "StorageEncrypted": True,
        "DeletionProtection": True,
        "BackupRetentionPeriod": 7,
        "LatestRestorableTime": drill.clock() - timedelta(minutes=3),
        "DbiResourceId": "db-owned-fixture",
        "DBSubnetGroup": {"DBSubnetGroupName": "jarvis-stage-private"},
        "DBParameterGroups": [
            {"DBParameterGroupName": "jarvis-stage-tls", "ParameterApplyStatus": "in-sync"}
        ],
        "CACertificateIdentifier": "rds-ca-rsa2048-g1",
    }
    target = "jarvis-stage-recovery-" + drill.c.probe[:12] + "-metadata"
    point = source["LatestRestorableTime"] - timedelta(seconds=backup_lag_seconds)
    restored = {
        **source,
        "DBInstanceIdentifier": target,
        "DBInstanceArn": f"arn:aws:rds:us-east-1:123456789012:db:{target}",
        "VpcSecurityGroups": [
            {"VpcSecurityGroupId": drill.c.recovery_security_group, "Status": "active"}
        ],
    }
    with Stubber(rds) as stub:
        stub.add_response(
            "describe_db_instances",
            {"DBInstances": [source]},
            {"DBInstanceIdentifier": source["DBInstanceIdentifier"]},
        )
        stub.add_response(
            "describe_db_instance_automated_backups",
            {
                "DBInstanceAutomatedBackups": [
                    {
                        "DbiResourceId": "db-owned-fixture",
                        "Status": "active",
                        "RestoreWindow": {
                            "EarliestTime": drill.clock() - timedelta(days=1),
                            "LatestTime": point,
                        },
                    }
                ]
            },
            {"DBInstanceIdentifier": source["DBInstanceIdentifier"]},
        )
        stub.add_client_error(
            "describe_db_instances",
            service_error_code="DBInstanceNotFound",
            expected_params={"DBInstanceIdentifier": target},
        )
        stub.add_response(
            "restore_db_instance_to_point_in_time",
            {"DBInstance": restored},
            {
                "SourceDBInstanceIdentifier": source["DBInstanceIdentifier"],
                "TargetDBInstanceIdentifier": target,
                "RestoreTime": point,
                "DBInstanceClass": "db.t4g.micro",
                "MultiAZ": False,
                "PubliclyAccessible": False,
                "DeletionProtection": True,
                "BackupRetentionPeriod": 1,
                "DBSubnetGroupName": "jarvis-stage-private",
                "DBParameterGroupName": "jarvis-stage-tls",
                "VpcSecurityGroupIds": [drill.c.recovery_security_group],
                "CACertificateIdentifier": "rds-ca-rsa2048-g1",
                "ManageMasterUserPassword": True,
                "Tags": drill.tags(),
            },
        )
        stub.add_response(
            "describe_db_instances", {"DBInstances": [restored]}, {"DBInstanceIdentifier": target}
        )
        stub.add_response(
            "list_tags_for_resource",
            {"TagList": drill.tags()},
            {"ResourceName": restored["DBInstanceArn"]},
        )
        receipt = drill.restore_sql(
            "metadata", lambda db: {"result": "pass", "tls_verify_full": True}
        )
    assert receipt["source_credentials_or_routing_changed"] is False
    assert receipt["restore_point_age_seconds"] == 180 + backup_lag_seconds
    assert drill.created_databases == {target: "metadata"}
