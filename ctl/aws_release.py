"""Serialized AWS release selection; no latest-family lookup or secret material.

The lease covers Terraform and application work. It never expires automatically:
an interrupted operator must recover the exact owned lease rather than racing a
still-running deployment. Conditional deletion cannot release another owner's
lease. All receipts are immutable and the active pointer uses compare-and-swap.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ctl.aws_batch import accepted_definition, exact_definition, image_revision


class ReleaseError(RuntimeError):
    """Bounded release rejection; provider/credential details stay private."""


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1] = 1
    environment: Literal["dev", "stage", "prod"]
    account: str = Field(pattern=r"^[0-9]{12}$")
    region: str = Field(pattern=r"^[a-z]{2}(?:-[a-z]+)+-[0-9]$")
    release_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    image: str
    definition: str
    definition_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    configurations: dict[str, str]
    state_bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    state_key: str
    state_version: str = Field(min_length=1, max_length=1024, pattern=r"^[^\s]+$")
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    operations_state_version: str = Field(min_length=1, max_length=1024, pattern=r"^[^\s]+$")
    operations_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    canary_definition: str
    parent_release_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")

    @model_validator(mode="after")
    def boundary(self):
        import re

        expected = (
            f"arn:aws:batch:{self.region}:{self.account}:job-definition/"
            f"jarvis-{self.environment}-job:"
        )
        if not exact_definition(self.definition, region=self.region).startswith(expected):
            raise ValueError("release definition crosses the selected environment")
        image = (
            f"{self.account}.dkr.ecr.{self.region}.amazonaws.com/"
            f"jarvis-{self.environment}/base@sha256:"
        )
        if not self.image.startswith(image) or not re.fullmatch(
            r"[0-9a-f]{64}", self.image[len(image) :]
        ):
            raise ValueError("release image crosses the selected account/region/environment")
        if set(self.configurations) != {"control", "feed", "notebook"} or any(
            not re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in self.configurations.values()
        ):
            raise ValueError("release requires all three exact configuration fingerprints")
        if self.state_key != f"jarvis/{self.environment}/platform.tfstate":
            raise ValueError("release must use the selected environment state")
        canary = (
            f"arn:aws:batch:{self.region}:{self.account}:job-definition/"
            f"jarvis-{self.environment}-canary:"
        )
        if not exact_definition(self.canary_definition, region=self.region).startswith(canary):
            raise ValueError("release canary crosses the selected environment")
        return self


class Coordinator:
    def __init__(self, s3, batch, *, bucket: str, kms_key: str, environment: str):
        import re

        if environment not in {"dev", "stage", "prod"} or not re.fullmatch(
            r"arn:aws:kms:[a-z0-9-]+:[0-9]{12}:key/[A-Za-z0-9-]+", kms_key
        ):
            raise ValueError("release lease requires explicit environment and KMS key")
        self.s3, self.batch = s3, batch
        self.bucket, self.kms_key, self.environment = bucket, kms_key, environment
        self.prefix = f"operations/releases/{environment}"
        self.owner: str | None = None

    def put(self, key: str, body: bytes, **conditions):
        return self.s3.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=body,
            ServerSideEncryption="aws:kms",
            SSEKMSKeyId=self.kms_key,
            **conditions,
        )

    @contextmanager
    def lease(self):
        if self.owner is not None:
            raise ReleaseError("release lease cannot be nested")
        owner = uuid4().hex
        key = self.prefix + "/lease.json"
        try:
            created = self.put(key, canonical({"owner": owner}), IfNoneMatch="*")
        except Exception:
            raise ReleaseError("release lease unavailable; recover its recorded owner") from None
        self.owner = owner
        completed = False
        try:
            yield owner
            completed = True
        finally:
            try:
                if completed:
                    self.s3.delete_object(Bucket=self.bucket, Key=key, IfMatch=created["ETag"])
            except Exception:
                raise ReleaseError(
                    "conditional lease release failed; owner recovery required"
                ) from None
            finally:
                self.owner = None

    def verify(self, selection: Selection) -> None:
        if self.owner is None or selection.environment != self.environment:
            raise ReleaseError("the environment release lease must cover verification")
        try:
            rows = self.batch.describe_job_definitions(jobDefinitions=[selection.definition])[
                "jobDefinitions"
            ]
            if len(rows) != 1:
                raise ValueError("missing selected revision")
            current = rows[0]
            accepted_definition(current, selection.definition, selection.image)
            if (
                hashlib.sha256(canonical(image_revision(current, selection.image))).hexdigest()
                != selection.definition_sha256
            ):
                raise ValueError("definition differs from the reviewed registration")
            props = current["containerProperties"]
            if props.get("networkConfiguration", {}).get("assignPublicIp") != "DISABLED":
                raise ValueError("release worker has public networking")
            for field, suffix in [("jobRoleArn", "job"), ("executionRoleArn", "task-execution")]:
                expected_role = (
                    f"arn:aws:iam::{selection.account}:role/jarvis-{selection.environment}-{suffix}"
                )
                if props.get(field) != expected_role:
                    raise ValueError("release worker identity differs")
            head = self.s3.head_object(Bucket=selection.state_bucket, Key=selection.state_key)
            if (
                head["VersionId"] != selection.state_version
                or head["ServerSideEncryption"] != "aws:kms"
            ):
                raise ValueError("Terraform state changed during release")
            state = self.s3.get_object(
                Bucket=selection.state_bucket,
                Key=selection.state_key,
                VersionId=selection.state_version,
            )["Body"].read(16 * 1024 * 1024 + 1)
            if (
                len(state) > 16 * 1024 * 1024
                or hashlib.sha256(state).hexdigest() != selection.state_sha256
            ):
                raise ValueError("Terraform state content differs")
            outputs = json.loads(state)["outputs"]
            if outputs["batch_job_definition"]["value"] != selection.definition:
                raise ValueError("Terraform and runtime select different revisions")
            ops_key = f"jarvis/{selection.environment}/operations.tfstate"
            ops_head = self.s3.head_object(Bucket=selection.state_bucket, Key=ops_key)
            if (
                ops_head["VersionId"] != selection.operations_state_version
                or ops_head["ServerSideEncryption"] != "aws:kms"
            ):
                raise ValueError("operations state changed during release")
            ops = self.s3.get_object(
                Bucket=selection.state_bucket,
                Key=ops_key,
                VersionId=selection.operations_state_version,
            )["Body"].read(16 * 1024 * 1024 + 1)
            if (
                len(ops) > 16 * 1024 * 1024
                or hashlib.sha256(ops).hexdigest() != selection.operations_state_sha256
            ):
                raise ValueError("operations state content differs")
            runtime = json.loads(ops)["outputs"]["operations"]["value"]["runtime"]
            if runtime["RP_CANARY_DEFINITION"] != selection.canary_definition:
                raise ValueError("operations state and controller select different canaries")
            definitions = self.batch.describe_job_definitions(
                jobDefinitions=[selection.canary_definition]
            )["jobDefinitions"]
            if len(definitions) != 1:
                raise ValueError("selected canary revision is unavailable")
            accepted_definition(definitions[0], selection.canary_definition, selection.image)
        except Exception:
            raise ReleaseError("exact release/state/identity verification failed") from None

    def activate(self, selection: Selection, verify_hosts) -> dict:
        """Record acceptance only after real host/configuration/health verification.

        Callback returns the observed role fingerprints. The caller must keep
        the lease while applying the saved Terraform plan and deploying hosts.
        Signature/provenance qualification happens before this state transition.
        """
        self.verify(selection)
        key = self.prefix + "/active.json"
        previous = None
        try:
            response = self.s3.get_object(Bucket=self.bucket, Key=key)
            raw = response["Body"].read(65537)
            if len(raw) > 65536:
                raise ValueError("oversized active receipt")
            previous = json.loads(raw)
            etag = response["ETag"]
        except self.s3.exceptions.NoSuchKey:
            etag = None
        if (previous or {}).get("release_id") != selection.parent_release_id:
            raise ReleaseError("release parent differs; stale promotion or rollback")
        if verify_hosts() != selection.configurations:
            raise ReleaseError("observed host fingerprints differ from the reviewed release")
        self.verify(selection)  # Catch state/definition changes during host work.
        receipt = selection.model_dump(mode="json")
        body = canonical(receipt)
        self.put(self.prefix + f"/receipts/{selection.release_id}.json", body, IfNoneMatch="*")
        self.put(key, body, **({"IfMatch": etag} if etag else {"IfNoneMatch": "*"}))
        return receipt
