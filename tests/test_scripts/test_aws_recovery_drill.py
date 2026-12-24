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
@pytest.mark.parametrize("role", ["metadata", "admission"])
@pytest.mark.parametrize("secret_initially_active", [False, True])
def test_actual_rds_schema_keeps_pitr_target_private_and_source_unchanged(
    drill, backup_lag_seconds, role, secret_initially_active
):
    rds = boto3.client(
        "rds", region_name="us-east-1", aws_access_key_id="fixture", aws_secret_access_key="fixture"
    )
    drill.rds = rds
    source = {
        "DBInstanceIdentifier": drill.c.databases[role],
        "Engine": "postgres",
        "MasterUserSecret": {
            "SecretArn": "arn:aws:secretsmanager:us-east-1:123456789012:secret:source-ABC123",
            "SecretStatus": "active",
        },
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
    target = "jarvis-stage-recovery-" + drill.c.probe[:12] + "-" + role
    point = source["LatestRestorableTime"] - timedelta(seconds=backup_lag_seconds)
    restored = {
        **source,
        "DBInstanceIdentifier": target,
        "DBInstanceArn": f"arn:aws:rds:us-east-1:123456789012:db:{target}",
        "VpcSecurityGroups": [
            {"VpcSecurityGroupId": drill.c.recovery_security_group, "Status": "active"}
        ],
    }
    restored.pop("MasterUserSecret")
    managed = {
        **restored,
        "MasterUserSecret": {
            "SecretArn": "arn:aws:secretsmanager:us-east-1:123456789012:secret:clone-DEF456",
            "SecretStatus": "active",
        },
    }
    validate = Mock(return_value={"result": "pass", "tls_verify_full": True})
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
        stub.add_response(
            "modify_db_instance",
            {"DBInstance": restored},
            {
                "DBInstanceIdentifier": target,
                "ManageMasterUserPassword": True,
                "ApplyImmediately": True,
            },
        )
        if not secret_initially_active:
            pending = {
                **managed,
                "DBInstanceStatus": "modifying",
                "MasterUserSecret": {**managed["MasterUserSecret"], "SecretStatus": "creating"},
            }
            stub.add_response(
                "describe_db_instances",
                {"DBInstances": [pending]},
                {"DBInstanceIdentifier": target},
            )
        stub.add_response(
            "describe_db_instances", {"DBInstances": [managed]}, {"DBInstanceIdentifier": target}
        )
        stub.add_response(
            "list_tags_for_resource",
            {"TagList": drill.tags()},
            {"ResourceName": restored["DBInstanceArn"]},
        )
        receipt = drill.restore_sql(role, validate)
        stub.assert_no_pending_responses()
    validate.assert_called_once_with(managed)
    assert receipt["managed_clone_credentials_enabled_after_restore"] is True
    assert receipt["source_master_secret_reused"] is False
    assert receipt["source_credentials_or_routing_changed"] is False
    assert receipt["restore_point_age_seconds"] == 180 + backup_lag_seconds
    assert drill.created_databases == {target: role}


@pytest.fixture
def pending_pitr(drill):
    """A restored clone that has not yet enabled managed credentials."""
    target = "jarvis-stage-recovery-" + drill.c.probe[:12] + "-metadata"
    source = {
        "DBInstanceIdentifier": drill.c.databases["metadata"],
        "Engine": "postgres",
        "DBInstanceStatus": "available",
        "DBInstanceClass": "db.t4g.micro",
        "PubliclyAccessible": False,
        "StorageEncrypted": True,
        "DeletionProtection": True,
        "BackupRetentionPeriod": 7,
        "LatestRestorableTime": drill.clock() - timedelta(minutes=3),
        "DbiResourceId": "db-fixture",
        "DBSubnetGroup": {"DBSubnetGroupName": "private"},
        "DBParameterGroups": [{"DBParameterGroupName": "tls"}],
        "CACertificateIdentifier": "rds-ca-rsa2048-g1",
        "MasterUserSecret": {"SecretArn": "source-secret", "SecretStatus": "active"},
    }
    restored = {
        **source,
        "DBInstanceIdentifier": target,
        "DBInstanceArn": f"arn:aws:rds:{drill.c.region}:{drill.c.account}:db:{target}",
        "VpcSecurityGroups": [{"VpcSecurityGroupId": drill.c.recovery_security_group}],
    }
    restored.pop("MasterUserSecret")
    managed = {
        **restored,
        "MasterUserSecret": {"SecretArn": "clone-secret", "SecretStatus": "active"},
    }
    missing = type("MissingFixtureDatabase", (Exception,), {})
    drill.rds.exceptions.DBInstanceNotFoundFault = missing
    drill.rds.describe_db_instances.side_effect = [
        {"DBInstances": [source]},
        missing(),
        {"DBInstances": [restored]},
        {"DBInstances": [managed]},
    ]
    drill.rds.describe_db_instance_automated_backups.return_value = {
        "DBInstanceAutomatedBackups": [
            {
                "DbiResourceId": source["DbiResourceId"],
                "Status": "active",
                "RestoreWindow": {
                    "EarliestTime": drill.clock() - timedelta(days=1),
                    "LatestTime": source["LatestRestorableTime"],
                },
            }
        ]
    }
    drill.rds.list_tags_for_resource.return_value = {"TagList": drill.tags()}
    return source, restored, managed, target


@pytest.mark.parametrize(
    "drift",
    ["public", "unencrypted", "unprotected", "identity", "arn", "engine", "network", "tags"],
)
def test_clone_drift_blocks_managed_credential_change(drill, pending_pitr, drift):
    source, restored, _, _ = pending_pitr
    if drift == "public":
        restored["PubliclyAccessible"] = True
    elif drift == "unencrypted":
        restored["StorageEncrypted"] = False
    elif drift == "unprotected":
        restored["DeletionProtection"] = False
    elif drift == "identity":
        restored["DBInstanceIdentifier"] = source["DBInstanceIdentifier"]
    elif drift == "arn":
        restored["DBInstanceArn"] = "arn:aws:rds:us-east-1:123456789012:db:source"
    elif drift == "engine":
        restored["Engine"] = "mysql"
    elif drift == "network":
        restored["VpcSecurityGroups"] = [{"VpcSecurityGroupId": "sg-unreviewed"}]
    else:
        drill.rds.list_tags_for_resource.return_value = {"TagList": []}
    validate = Mock()
    with pytest.raises(RecoveryError):
        drill.restore_sql("metadata", validate)
    drill.rds.modify_db_instance.assert_not_called()
    validate.assert_not_called()


@pytest.mark.parametrize("when", ["before_modify", "after_modify"])
def test_source_master_secret_is_never_reused(drill, pending_pitr, when):
    source, restored, managed, target = pending_pitr
    (restored if when == "before_modify" else managed)["MasterUserSecret"] = source[
        "MasterUserSecret"
    ]
    validate = Mock()
    with pytest.raises(RecoveryError, match="source master secret"):
        drill.restore_sql("metadata", validate)
    assert drill.rds.modify_db_instance.call_count == (when == "after_modify")
    validate.assert_not_called()
    assert drill.created_databases == {target: "metadata"}


def test_change_cutoff_blocks_clone_credential_enrollment(drill, pending_pitr):
    def checked_tags(**kwargs):
        drill.clock = lambda: drill.approval.change_cutoff
        return {"TagList": drill.tags()}

    drill.rds.list_tags_for_resource.side_effect = checked_tags
    with pytest.raises(RecoveryError, match="boundary"):
        drill.restore_sql("metadata", Mock())
    drill.rds.modify_db_instance.assert_not_called()


def test_inactive_clone_secret_cannot_qualify_past_the_rto(drill, pending_pitr):
    _, _, managed, _ = pending_pitr
    managed["MasterUserSecret"]["SecretStatus"] = "creating"
    started = drill.clock()
    drill.sleep.side_effect = lambda _: setattr(
        drill, "clock", lambda: started + timedelta(hours=2)
    )
    validate = Mock()
    with pytest.raises(RecoveryError, match="managed credentials.*RTO"):
        drill.restore_sql("metadata", validate)
    validate.assert_not_called()
    assert drill.rds.modify_db_instance.call_count == 1


def test_ambiguous_credential_error_is_not_retried_and_keeps_cleanup_intent(drill, pending_pitr):
    from botocore.exceptions import ClientError

    _, _, _, target = pending_pitr
    drill.rds.modify_db_instance.side_effect = ClientError(
        {"Error": {"Code": "InternalFailure", "Message": "fixture ambiguous response"}},
        "ModifyDBInstance",
    )
    validate = Mock()
    with pytest.raises(ClientError):
        drill.restore_sql("metadata", validate)
    assert drill.rds.restore_db_instance_to_point_in_time.call_count == 1
    assert drill.rds.modify_db_instance.call_count == 1
    assert drill.created_databases == {target: "metadata"}
    validate.assert_not_called()
