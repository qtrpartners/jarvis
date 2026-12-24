"""Owned AWS recovery primitives; isolated targets, immutable evidence, no live restore.

Operator orchestration supplies verified TLS connections for SQL validation and
an exact approved execution window. This module never copies credential values
or SQL rows into evidence, never updates source database credentials, and never
restores over a live object, state key, database or notebook volume.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import UTC, datetime
from typing import Literal

from botocore.config import Config
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class RecoveryError(RuntimeError):
    pass


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    decision: Literal["approved"]
    owner: str = Field(min_length=1, max_length=128)
    review_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    start: AwareDatetime
    change_cutoff: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if not self.start < self.change_cutoff < self.end:
            raise ValueError("recovery requires an ordered bounded approval window")
        if (self.end - self.start).total_seconds() > 4 * 3600:
            raise ValueError("recovery approval cannot exceed four hours")
        return self


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    account: str = Field(pattern=r"^[0-9]{12}$")
    region: str = Field(pattern=r"^[a-z]{2}(?:-[a-z]+)+-[0-9]$")
    environment: Literal["dev", "stage", "prod"]
    probe: str = Field(pattern=r"^[0-9a-f]{32}$")
    databases: dict[str, str]
    recovery_security_group: str = Field(pattern=r"^sg-[0-9a-f]{8,17}$")
    notebook_volume: str = Field(pattern=r"^vol-[0-9a-f]{8,17}$")
    scratch_bucket: str
    backup_bucket: str
    backup_key: str
    state_bucket: str
    state_key: str
    state_version: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def boundary(self):
        prefix = f"jarvis-{self.environment}-"
        if set(self.databases) != {"metadata", "admission"} or any(
            not value.startswith(prefix) or "recovery-" in value
            for value in self.databases.values()
        ):
            raise ValueError("select the two accepted source databases")
        if len(set(self.databases.values())) != 2:
            raise ValueError("metadata and admission sources must differ")
        if self.scratch_bucket == self.backup_bucket or any(
            not value.startswith(prefix)
            or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", value)
            for value in [self.scratch_bucket, self.backup_bucket]
        ):
            raise ValueError("recovery requires distinct environment storage boundaries")
        if self.state_key != f"jarvis/{self.environment}/platform.tfstate":
            raise ValueError("state recovery must select the exact environment key")
        if not self.backup_key.startswith(f"arn:aws:kms:{self.region}:{self.account}:key/"):
            raise ValueError("backup KMS key crosses the selected account/region")
        return self


def fingerprint(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def ledger_snapshot(connection) -> dict:
    """Compare restored reservations, scopes and UTC days without returning rows.

    Full historical charges are compared, including terminal failures and a
    running reservation. Restoring never restarts a job, resets a quota or rolls
    yesterday's charge into today's budget. Native provider job reconciliation is
    a separate readback of the exact owned job inventory.
    """
    if connection.info.get_parameters().get("sslmode") != "verify-full":
        raise RecoveryError("ledger validation requires verified TLS")
    with connection.transaction():
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout = '5s'")
        connection.execute("SET LOCAL lock_timeout = '1s'")
        rows = connection.execute(
            "SELECT id,class,cpu,memory,cpu_seconds,memory_seconds,status,labels,scope,day "
            "FROM resource_attempt ORDER BY id LIMIT 100001"
        ).fetchall()
        if len(rows) > 100000:
            raise RecoveryError("ledger validation exceeds the approved observation bound")
        scopes = connection.execute(
            "SELECT scope,revision FROM resource_scope ORDER BY scope"
        ).fetchall()
    totals: dict[str, dict[str, int]] = {}
    for row in rows:
        key = str(row[8]) + "/" + str(row[9])
        total = totals.setdefault(key, {"attempts": 0, "cpu_seconds": 0, "memory_seconds": 0})
        total["attempts"] += 1
        total["cpu_seconds"] += int(row[4])
        total["memory_seconds"] += int(row[5])
    return {
        "rows_sha256": fingerprint(rows),
        "scopes_sha256": fingerprint(scopes),
        "attempts": len(rows),
        "charged_by_scope_and_day": totals,
        "read_only": True,
        "tls_verify_full": True,
    }


def metadata_snapshot(connection, runs: list[str]) -> dict:
    if connection.info.get_parameters().get("sslmode") != "verify-full":
        raise RecoveryError("metadata validation requires verified TLS")
    if (
        len(runs) != 6
        or len(set(runs)) != 6
        or any(not re.fullmatch(r"manual__aws_native_[a-f0-9]{12}_[a-z0-9_]+", run) for run in runs)
    ):
        raise RecoveryError("metadata restore requires the six exact accepted owned histories")
    with connection.transaction():
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout = '5s'")
        schema = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        history = connection.execute(
            "SELECT dag_id,run_id,state FROM dag_run WHERE run_id=ANY(%s) ORDER BY dag_id,run_id",
            (runs,),
        ).fetchall()
    if len(schema) != 1 or len(history) != 6:
        raise RecoveryError("restored metadata lacks the current schema or accepted histories")
    return {
        "schema_sha256": fingerprint(schema),
        "history_sha256": fingerprint(history),
        "accepted_histories": 6,
        "read_only": True,
        "tls_verify_full": True,
    }


class Drill:
    def __init__(
        self,
        session,
        configuration: Configuration,
        approval: Approval,
        *,
        clock=None,
        sleep=time.sleep,
    ):
        self.c, self.approval = configuration, approval
        self.clock = clock or (lambda: datetime.now(UTC))
        self.sleep = sleep
        sdk = Config(connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 1})
        self.s3, self.rds, self.ec2 = (
            session.client(name, config=sdk) for name in ["s3", "rds", "ec2"]
        )
        if session.client("sts", config=sdk).get_caller_identity()["Account"] != self.c.account:
            raise RecoveryError("recovery operator is in another account")
        self.created_databases: dict[str, str] = {}
        self.created_snapshots: set[str] = set()
        self.created_volumes: set[str] = set()

    def guard(self, *, recovery=False):
        limit = self.approval.end if recovery else self.approval.change_cutoff
        if not self.approval.start <= self.clock() < limit:
            raise RecoveryError("approved recovery boundary reached")

    def tags(self):
        return [
            {"Key": "Environment", "Value": self.c.environment},
            {"Key": "OperationsDrill", "Value": self.c.probe},
        ]

    def owned(self, tags):
        observed = {item["Key"]: item["Value"] for item in tags}
        if (
            observed.get("Environment") != self.c.environment
            or observed.get("OperationsDrill") != self.c.probe
        ):
            raise RecoveryError("resource is not owned by this exact recovery probe")

    def record(self, component: str, evidence: dict) -> dict:
        self.guard(recovery=True)
        if component not in {"metadata", "admission", "object", "state", "notebook", "cleanup"}:
            raise ValueError("unknown recovery component")
        key = f"operations/recovery/{self.c.probe}/{component}.json"
        result = self.s3.put_object(
            Bucket=self.c.backup_bucket,
            Key=key,
            IfNoneMatch="*",
            ServerSideEncryption="aws:kms",
            SSEKMSKeyId=self.c.backup_key,
            Body=json.dumps(
                {
                    "schema_version": 1,
                    "component": component,
                    "probe": self.c.probe,
                    "at_utc": self.clock().isoformat(),
                    **evidence,
                },
                sort_keys=True,
            ).encode(),
        )
        return {"bucket": self.c.backup_bucket, "key": key, "version": result["VersionId"]}

    def restore_sql(self, role: str, validate) -> dict:
        self.guard()
        if role not in self.c.databases:
            raise ValueError("unknown SQL role")
        source = self.rds.describe_db_instances(DBInstanceIdentifier=self.c.databases[role])[
            "DBInstances"
        ][0]
        if (
            source.get("Engine") != "postgres"
            or not source.get("MasterUserSecret", {}).get("SecretArn")
            or source["PubliclyAccessible"]
            or not source["StorageEncrypted"]
            or not source["DeletionProtection"]
            or source["BackupRetentionPeriod"] < 7
            or source["DBInstanceStatus"] != "available"
        ):
            raise RecoveryError("source SQL protection or PITR baseline is unavailable")
        backups = self.rds.describe_db_instance_automated_backups(
            DBInstanceIdentifier=source["DBInstanceIdentifier"]
        )["DBInstanceAutomatedBackups"]
        windows = [
            backup["RestoreWindow"]
            for backup in backups
            if backup.get("Status") == "active"
            and backup.get("DbiResourceId") == source["DbiResourceId"]
        ]
        if len(windows) != 1:
            raise RecoveryError("source SQL has no unambiguous managed restore window")
        window = windows[0]
        source_latest = source.get("LatestRestorableTime")
        # Independently refreshed API observations can differ slightly. Select
        # only a point supported by both; never move past the managed window.
        point = min(source_latest, window["LatestTime"]) if source_latest else None
        if (
            point is None
            or point < window["EarliestTime"]
            or point > window["LatestTime"]
            or point > self.clock()
        ):
            raise RecoveryError("source SQL has no valid managed restore point")
        target = f"jarvis-{self.c.environment}-recovery-{self.c.probe[:12]}-{role}"
        if target in self.c.databases.values():
            raise RecoveryError("recovery target is a source database")
        try:
            self.rds.describe_db_instances(DBInstanceIdentifier=target)
        except self.rds.exceptions.DBInstanceNotFoundFault:
            pass
        else:
            raise RecoveryError(
                "recovery target already exists; recover instead of repeating creation"
            )
        started = self.clock()
        # Record intent in memory before the non-idempotent API. Ambiguous errors
        # are recovered by the exact name/tags; never automatically resubmit.
        self.created_databases[target] = role
        self.rds.restore_db_instance_to_point_in_time(
            SourceDBInstanceIdentifier=source["DBInstanceIdentifier"],
            TargetDBInstanceIdentifier=target,
            RestoreTime=point,
            DBInstanceClass=source["DBInstanceClass"],
            MultiAZ=False,
            PubliclyAccessible=False,
            DeletionProtection=True,
            BackupRetentionPeriod=1,
            DBSubnetGroupName=source["DBSubnetGroup"]["DBSubnetGroupName"],
            DBParameterGroupName=source["DBParameterGroups"][0]["DBParameterGroupName"],
            VpcSecurityGroupIds=[self.c.recovery_security_group],
            CACertificateIdentifier=source["CACertificateIdentifier"],
            Tags=self.tags(),
        )
        while (self.clock() - started).total_seconds() < 7200:
            self.guard(recovery=True)
            restored = self.rds.describe_db_instances(DBInstanceIdentifier=target)["DBInstances"][0]
            if restored["DBInstanceStatus"] == "available":
                break
            self.sleep(15)
        else:
            raise RecoveryError("SQL restore exceeds the two-hour RTO")
        self.check_sql_clone(restored, target)
        source_secret = source["MasterUserSecret"]["SecretArn"]
        if restored.get("MasterUserSecret", {}).get("SecretArn") == source_secret:
            raise RecoveryError("restored SQL references the source master secret")
        # PostgreSQL PITR rejects ManageMasterUserPassword on the restore call.
        # Enable it only on the available, owned and isolated clone, before any
        # SQL connection. RDS generates its password; none is supplied or logged.
        self.guard()
        self.rds.modify_db_instance(
            DBInstanceIdentifier=target,
            ManageMasterUserPassword=True,
            ApplyImmediately=True,
        )
        while (self.clock() - started).total_seconds() < 7200:
            self.guard(recovery=True)
            restored = self.rds.describe_db_instances(DBInstanceIdentifier=target)["DBInstances"][0]
            secret = restored.get("MasterUserSecret", {})
            if secret.get("SecretArn") == source_secret:
                raise RecoveryError("restored SQL references the source master secret")
            if (
                restored["DBInstanceStatus"] == "available"
                and secret.get("SecretStatus") == "active"
                and secret.get("SecretArn")
            ):
                break
            self.sleep(15)
        else:
            raise RecoveryError("SQL managed credentials exceed the two-hour RTO")
        self.check_sql_clone(restored, target)
        proof = validate(restored)
        if proof.get("result") != "pass" or proof.get("tls_verify_full") is not True:
            raise RecoveryError("restored SQL contents/quota/schema validation failed")
        evidence = {
            "result": "pass",
            "source": source["DBInstanceIdentifier"],
            "target": target,
            "restore_point_utc": point.isoformat(),
            "restore_point_age_seconds": (started - point).total_seconds(),
            "rto_seconds": (self.clock() - started).total_seconds(),
            "proof": proof,
            "managed_clone_credentials_enabled_after_restore": True,
            "source_master_secret_reused": False,
            "source_credentials_or_routing_changed": False,
        }
        self.record(role, evidence)
        return evidence

    def check_sql_clone(self, restored: dict, target: str) -> None:
        expected_arn = f"arn:aws:rds:{self.c.region}:{self.c.account}:db:{target}"
        if (
            target in self.c.databases.values()
            or restored["DBInstanceIdentifier"] != target
            or restored["DBInstanceArn"] != expected_arn
            or restored.get("Engine") != "postgres"
            or restored["PubliclyAccessible"]
            or not restored["StorageEncrypted"]
            or not restored["DeletionProtection"]
            or {g["VpcSecurityGroupId"] for g in restored["VpcSecurityGroups"]}
            != {self.c.recovery_security_group}
        ):
            raise RecoveryError("restored SQL differs from the isolated private boundary")
        self.owned(self.rds.list_tags_for_resource(ResourceName=expected_arn)["TagList"])

    def restore_state(self) -> dict:
        self.guard()
        head = self.s3.head_object(Bucket=self.c.state_bucket, Key=self.c.state_key)
        if (
            head["VersionId"] != self.c.state_version
            or head.get("ServerSideEncryption") != "aws:kms"
        ):
            raise RecoveryError("accepted state version changed or lacks KMS protection")
        source = self.s3.get_object(
            Bucket=self.c.state_bucket, Key=self.c.state_key, VersionId=self.c.state_version
        )["Body"].read(16 * 1024 * 1024 + 1)
        if len(source) > 16 * 1024 * 1024:
            raise RecoveryError("state backup exceeds the observation bound")
        state = json.loads(source)
        key = f"operations/recovery/{self.c.probe}/isolated.tfstate"
        written = self.s3.put_object(
            Bucket=self.c.backup_bucket,
            Key=key,
            Body=source,
            IfNoneMatch="*",
            ServerSideEncryption="aws:kms",
            SSEKMSKeyId=self.c.backup_key,
        )
        recovered = self.s3.get_object(
            Bucket=self.c.backup_bucket, Key=key, VersionId=written["VersionId"]
        )["Body"].read(len(source) + 1)
        if recovered != source:
            raise RecoveryError("isolated state copy differs from the selected version")
        evidence = {
            "result": "pass",
            "source_version": self.c.state_version,
            "isolated_version": written["VersionId"],
            "sha256": hashlib.sha256(source).hexdigest(),
            "lineage": state["lineage"],
            "serial": state["serial"],
            "live_state_modified": False,
        }
        self.record("state", evidence)
        return evidence

    def restore_object(self) -> dict:
        self.guard()
        if self.s3.get_bucket_versioning(Bucket=self.c.scratch_bucket).get("Status") != "Enabled":
            raise RecoveryError("object recovery requires versioning")
        key = f"operations/recovery/{self.c.probe}/owned-object.json"
        original = json.dumps({"probe": self.c.probe, "synthetic": "original"}).encode()
        versions = []
        try:
            first = self.s3.put_object(
                Bucket=self.c.scratch_bucket, Key=key, Body=original, IfNoneMatch="*"
            )
            versions.append(first["VersionId"])
            overwritten = self.s3.put_object(
                Bucket=self.c.scratch_bucket,
                Key=key,
                Body=b"owned-synthetic-overwrite",
                IfMatch=first["ETag"],
            )
            versions.append(overwritten["VersionId"])
            old = self.s3.get_object(
                Bucket=self.c.scratch_bucket, Key=key, VersionId=first["VersionId"]
            )["Body"].read(4097)
            if old != original:
                raise RecoveryError("selected original version differs")
            restored = self.s3.put_object(
                Bucket=self.c.scratch_bucket, Key=key, Body=old, IfMatch=overwritten["ETag"]
            )
            versions.append(restored["VersionId"])
            if (
                self.s3.get_object(
                    Bucket=self.c.scratch_bucket, Key=key, VersionId=restored["VersionId"]
                )["Body"].read(4097)
                != original
            ):
                raise RecoveryError("recovered object bytes differ")
            evidence = {
                "result": "pass",
                "owned_key": key,
                "versions": versions.copy(),
                "sha256": hashlib.sha256(original).hexdigest(),
                "business_object_modified": False,
            }
            self.record("object", evidence)
            return evidence
        finally:
            for version in versions:
                self.guard(recovery=True)
                self.s3.delete_object(Bucket=self.c.scratch_bucket, Key=key, VersionId=version)

    def snapshot_notebook(self) -> str:
        self.guard()
        source = self.ec2.describe_volumes(VolumeIds=[self.c.notebook_volume])["Volumes"][0]
        if not source["Encrypted"] or source["State"] != "in-use":
            raise RecoveryError("accepted notebook volume is unavailable or unencrypted")
        result = self.ec2.create_snapshot(
            VolumeId=self.c.notebook_volume,
            Description="Owned notebook recovery " + self.c.probe,
            TagSpecifications=[{"ResourceType": "snapshot", "Tags": self.tags()}],
        )
        self.created_snapshots.add(result["SnapshotId"])
        return result["SnapshotId"]

    def restore_notebook_volume(self, snapshot: str, availability_zone: str) -> str:
        self.guard()
        if snapshot not in self.created_snapshots or not availability_zone.startswith(
            self.c.region
        ):
            raise RecoveryError("notebook snapshot or recovery zone is not owned")
        source = self.ec2.describe_snapshots(SnapshotIds=[snapshot])["Snapshots"][0]
        self.owned(source["Tags"])
        if (
            source["State"] != "completed"
            or not source["Encrypted"]
            or source["VolumeId"] != self.c.notebook_volume
        ):
            raise RecoveryError("notebook snapshot is not a completed encrypted owned copy")
        result = self.ec2.create_volume(
            AvailabilityZone=availability_zone,
            SnapshotId=snapshot,
            VolumeType="gp3",
            Encrypted=True,
            ClientToken=self.c.probe,
            TagSpecifications=[{"ResourceType": "volume", "Tags": self.tags()}],
        )
        self.created_volumes.add(result["VolumeId"])
        return result["VolumeId"]

    def cleanup_sql(self) -> None:
        for target in self.created_databases:
            self.guard(recovery=True)
            if target in self.c.databases.values() or not target.startswith(
                f"jarvis-{self.c.environment}-recovery-{self.c.probe[:12]}-"
            ):
                raise RecoveryError("refusing to clean up a source database")
            try:
                restored = self.rds.describe_db_instances(DBInstanceIdentifier=target)[
                    "DBInstances"
                ][0]
            except self.rds.exceptions.DBInstanceNotFoundFault:
                continue
            self.owned(
                self.rds.list_tags_for_resource(ResourceName=restored["DBInstanceArn"])["TagList"]
            )
            if restored["DBInstanceStatus"] == "deleting":
                continue
            while restored["DBInstanceStatus"] not in {
                "available",
                "failed",
                "incompatible-restore",
            }:
                self.guard(recovery=True)
                self.sleep(15)
                restored = self.rds.describe_db_instances(DBInstanceIdentifier=target)[
                    "DBInstances"
                ][0]
            if restored["DeletionProtection"]:
                self.rds.modify_db_instance(
                    DBInstanceIdentifier=target, DeletionProtection=False, ApplyImmediately=True
                )
                while self.rds.describe_db_instances(DBInstanceIdentifier=target)["DBInstances"][0][
                    "DeletionProtection"
                ]:
                    self.guard(recovery=True)
                    self.sleep(3)
            self.rds.delete_db_instance(
                DBInstanceIdentifier=target, SkipFinalSnapshot=True, DeleteAutomatedBackups=True
            )

    def discover_owned_recovery(self) -> None:
        """Recover interrupted calls by exact probe tags and names; never resubmit."""
        self.guard(recovery=True)
        prefix = f"jarvis-{self.c.environment}-recovery-{self.c.probe[:12]}-"
        for page in self.rds.get_paginator("describe_db_instances").paginate():
            for db in page["DBInstances"]:
                if db["DBInstanceIdentifier"].startswith(prefix):
                    self.owned(
                        self.rds.list_tags_for_resource(ResourceName=db["DBInstanceArn"])["TagList"]
                    )
                    role = db["DBInstanceIdentifier"][len(prefix) :]
                    if role not in self.c.databases:
                        raise RecoveryError("unexpected owned SQL recovery target")
                    self.created_databases[db["DBInstanceIdentifier"]] = role
        filters = [
            {"Name": "tag:OperationsDrill", "Values": [self.c.probe]},
            {"Name": "tag:Environment", "Values": [self.c.environment]},
        ]
        for page in self.ec2.get_paginator("describe_snapshots").paginate(
            OwnerIds=[self.c.account], Filters=filters
        ):
            for snapshot in page["Snapshots"]:
                self.owned(snapshot["Tags"])
                if snapshot["VolumeId"] != self.c.notebook_volume:
                    raise RecoveryError("snapshot recovery target differs from the accepted source")
                self.created_snapshots.add(snapshot["SnapshotId"])
        for page in self.ec2.get_paginator("describe_volumes").paginate(Filters=filters):
            for volume in page["Volumes"]:
                self.owned(volume["Tags"])
                if (
                    volume["VolumeId"] == self.c.notebook_volume
                    or volume.get("SnapshotId") not in self.created_snapshots
                ):
                    raise RecoveryError("volume recovery target differs from the owned snapshot")
                self.created_volumes.add(volume["VolumeId"])

    def cleanup_notebook(self) -> None:
        """Caller first unmounts/detaches the owned restored volume; never force-detach."""
        for identity in self.created_volumes:
            self.guard(recovery=True)
            volume = self.ec2.describe_volumes(VolumeIds=[identity])["Volumes"][0]
            self.owned(volume["Tags"])
            if (
                identity == self.c.notebook_volume
                or volume.get("SnapshotId") not in self.created_snapshots
                or volume["State"] != "available"
                or volume.get("Attachments")
            ):
                raise RecoveryError(
                    "refusing to delete a source, attached or unowned recovery volume"
                )
            self.ec2.delete_volume(VolumeId=identity)
        for identity in self.created_snapshots:
            self.guard(recovery=True)
            snapshot = self.ec2.describe_snapshots(SnapshotIds=[identity])["Snapshots"][0]
            self.owned(snapshot["Tags"])
            if (
                snapshot["VolumeId"] != self.c.notebook_volume
                or snapshot["OwnerId"] != self.c.account
            ):
                raise RecoveryError("refusing to delete an unowned snapshot")
            self.ec2.delete_snapshot(SnapshotId=identity)
