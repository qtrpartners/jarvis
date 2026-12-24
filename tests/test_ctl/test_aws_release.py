"""Release races, stale rollback and state drift cannot become acceptance."""

import hashlib
import io
from types import SimpleNamespace

import pytest

from ctl.aws_batch import image_revision
from ctl.aws_release import Coordinator, ReleaseError, Selection, canonical

ACCOUNT = "123456789012"
IMAGE = f"{ACCOUNT}.dkr.ecr.us-east-1.amazonaws.com/jarvis-stage/base@sha256:" + "a" * 64
ARN = f"arn:aws:batch:us-east-1:{ACCOUNT}:job-definition/jarvis-stage-job:4"


class Missing(Exception):
    pass


class Objects:
    exceptions = SimpleNamespace(NoSuchKey=Missing)

    def __init__(self):
        self.items = {}

    def put_object(self, **args):
        key = (args["Bucket"], args["Key"])
        current = self.items.get(key)
        if args.get("IfNoneMatch") == "*" and current is not None:
            raise ValueError("conditional create rejected")
        if args.get("IfMatch") and (not current or current["ETag"] != args["IfMatch"]):
            raise ValueError("conditional replacement rejected")
        result = {
            "Body": args["Body"],
            "ETag": hashlib.sha256(args["Body"]).hexdigest(),
            "VersionId": "v1",
            "ServerSideEncryption": "aws:kms",
        }
        self.items[key] = result
        return result

    def get_object(self, **args):
        try:
            result = self.items[(args["Bucket"], args["Key"])].copy()
        except KeyError:
            raise Missing from None
        result["Body"] = io.BytesIO(result["Body"])
        return result

    def head_object(self, **args):
        return self.get_object(**args)

    def delete_object(self, **args):
        key = (args["Bucket"], args["Key"])
        assert self.items[key]["ETag"] == args["IfMatch"]
        del self.items[key]


@pytest.fixture
def setup():
    definition = {
        "jobDefinitionArn": ARN,
        "jobDefinitionName": "jarvis-stage-job",
        "revision": 4,
        "status": "ACTIVE",
        "type": "container",
        "platformCapabilities": ["FARGATE"],
        "containerProperties": {
            "image": IMAGE,
            "jobRoleArn": f"arn:aws:iam::{ACCOUNT}:role/jarvis-stage-job",
            "executionRoleArn": f"arn:aws:iam::{ACCOUNT}:role/jarvis-stage-task-execution",
            "networkConfiguration": {"assignPublicIp": "DISABLED"},
        },
    }
    objects = Objects()
    state = canonical({"outputs": {"batch_job_definition": {"value": ARN}}})
    objects.put_object(Bucket="jarvis-state", Key="jarvis/stage/platform.tfstate", Body=state)
    canary_arn = ARN.replace("jarvis-stage-job:4", "jarvis-stage-canary:1")
    operations = canonical(
        {"outputs": {"operations": {"value": {"runtime": {"RP_CANARY_DEFINITION": canary_arn}}}}}
    )
    objects.put_object(
        Bucket="jarvis-state", Key="jarvis/stage/operations.tfstate", Body=operations
    )
    canary = {
        **definition,
        "jobDefinitionArn": canary_arn,
        "jobDefinitionName": "jarvis-stage-canary",
    }
    selection = Selection(
        environment="stage",
        account=ACCOUNT,
        region="us-east-1",
        release_id="a" * 32,
        source_commit="b" * 40,
        image=IMAGE,
        definition=ARN,
        definition_sha256=hashlib.sha256(canonical(image_revision(definition, IMAGE))).hexdigest(),
        configurations={role: "sha256:" + "c" * 64 for role in ["control", "feed", "notebook"]},
        state_bucket="jarvis-state",
        state_key="jarvis/stage/platform.tfstate",
        operations_state_version="v1",
        operations_state_sha256=hashlib.sha256(operations).hexdigest(),
        canary_definition=canary_arn,
        state_version="v1",
        state_sha256=hashlib.sha256(state).hexdigest(),
    )
    batch = SimpleNamespace(
        describe_job_definitions=lambda **kw: {
            "jobDefinitions": [canary if kw["jobDefinitions"] == [canary_arn] else definition]
        }
    )
    coordinator = Coordinator(
        objects,
        batch,
        bucket="jarvis-backup",
        kms_key=f"arn:aws:kms:us-east-1:{ACCOUNT}:key/11111111-1111-1111-1111-111111111111",
        environment="stage",
    )
    return coordinator, selection, objects, definition


def test_competing_operator_cannot_acquire_release_lease(setup):
    coordinator, _, objects, _ = setup
    other = Coordinator(
        objects,
        coordinator.batch,
        bucket=coordinator.bucket,
        kms_key=coordinator.kms_key,
        environment="stage",
    )
    with coordinator.lease(), pytest.raises(ReleaseError, match="unavailable"), other.lease():
        pytest.fail("competing release acquired the lease")
    assert (coordinator.bucket, coordinator.prefix + "/lease.json") not in objects.items


def test_acceptance_requires_actual_all_role_observation_and_exact_state(setup):
    coordinator, selection, objects, _ = setup
    with coordinator.lease():
        with pytest.raises(ReleaseError, match="fingerprints"):
            coordinator.activate(selection, lambda: {})
        assert (coordinator.bucket, coordinator.prefix + "/active.json") not in objects.items
        assert (
            coordinator.activate(selection, lambda: selection.configurations)["definition"] == ARN
        )


def test_state_drift_during_host_verification_never_updates_active_pointer(setup):
    coordinator, selection, objects, _ = setup

    def changed():
        objects.items[(selection.state_bucket, selection.state_key)]["VersionId"] = "v2"
        return selection.configurations

    with coordinator.lease(), pytest.raises(ReleaseError, match="verification"):
        coordinator.activate(selection, changed)
    assert (coordinator.bucket, coordinator.prefix + "/active.json") not in objects.items


def test_stale_parent_cannot_promote_or_roll_back(setup):
    coordinator, selection, _, _ = setup
    with coordinator.lease():
        coordinator.activate(selection, lambda: selection.configurations)
        stale = selection.model_copy(update={"release_id": "d" * 32})
        with pytest.raises(ReleaseError, match="parent"):
            coordinator.activate(stale, lambda: selection.configurations)
        fresh = selection.model_copy(
            update={"release_id": "e" * 32, "parent_release_id": selection.release_id}
        )
        assert (
            coordinator.activate(fresh, lambda: selection.configurations)["parent_release_id"]
            == selection.release_id
        )


@pytest.mark.parametrize("change", ["image", "identity", "network"])
def test_changed_revision_contract_is_rejected_before_host_work(setup, change):
    coordinator, selection, _, definition = setup
    if change == "image":
        definition["containerProperties"]["image"] = IMAGE.replace("a" * 64, "f" * 64)
    elif change == "identity":
        definition["containerProperties"]["jobRoleArn"] += "-other"
    else:
        definition["containerProperties"]["networkConfiguration"]["assignPublicIp"] = "ENABLED"
    with coordinator.lease(), pytest.raises(ReleaseError):
        coordinator.activate(selection, lambda: pytest.fail("host work must not begin"))


def test_cross_environment_selection_is_rejected(setup):
    _, selection, _, _ = setup
    with pytest.raises(ValueError, match="environment"):
        Selection.model_validate({**selection.model_dump(), "environment": "prod"})


def test_unhandled_deployment_failure_retains_lease_for_explicit_recovery(setup):
    coordinator, _, objects, _ = setup
    with pytest.raises(RuntimeError, match="interrupted"):
        with coordinator.lease():
            raise RuntimeError("interrupted deployment")
    assert (coordinator.bucket, coordinator.prefix + "/lease.json") in objects.items
    with pytest.raises(ReleaseError, match="unavailable"):
        with coordinator.lease():
            pytest.fail("failed deployment lease was silently unlocked")
