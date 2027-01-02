import copy
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from scripts import maintenance_forward_repair as repair
from scripts.maintenance_cloud_adapter import COMPUTE, ROLES, CloudAdapter
from scripts.maintenance_cloud_io import FileState, digest
from scripts.maintenance_forward_rehearsal import IMAGE
from scripts.maintenance_supervisor import Supervisor, pulse


class Clock:
    def __init__(self):
        self.value = datetime.now(UTC).timestamp()

    def time(self):
        return self.value

    def sleep(self, seconds):
        self.value += seconds


def scope_fixture(clock):
    now = datetime.fromtimestamp(clock.time(), UTC)
    prefix = "jarvis-forward-01234567"
    image = IMAGE
    vms = {}
    disks = {}
    for index, role in enumerate(ROLES, 1):
        name = prefix + "-" + role
        disks[role] = {"name": name, "id": str(100 + index)}
        vms[role] = {
            "id": str(index),
            "name": name,
            "status": "TERMINATED",
            "disks": [
                {"boot": True, "source": "https://www.googleapis.com/" + COMPUTE + "/disks/" + name}
            ],
            "networkInterfaces": [{"network": "fixture", "subnetwork": "fixture"}],
            "metadata": {"fingerprint": "fixture"},
            "tags": {"items": ["fixture"]},
            "deletionProtection": False,
            "serviceAccounts": [],
            "scheduling": {
                "automaticRestart": False,
                "instanceTerminationAction": "STOP",
                "terminationTime": (now + timedelta(seconds=1800)).isoformat(),
            },
        }
    job = {
        "name": "projects/qtr-jarvis-prod/locations/us-central1/jobs/" + prefix,
        "uid": "12345678-1234-1234-1234-123456789abc",
        "etag": "job-etag",
        "labels": {},
        "template": {
            "taskCount": 1,
            "template": {
                "serviceAccount": prefix + "-probe@qtr-jarvis-prod.iam.gserviceaccount.com",
                "maxRetries": 0,
                "timeout": "120s",
                "containers": [{"name": "probe", "image": IMAGE.replace("a" * 64, "b" * 64)}],
            },
        },
    }
    return {
        "kind": "qualification",
        "prefix": prefix,
        "image": image,
        "forbidden_digests": ["sha256:" + "b" * 64],
        "vms": vms,
        "boot_disks": disks,
        "job": job,
        "supervisor_id": "999",
        "controller_id": "fixture-operator",
        "not_before": (now - timedelta(seconds=1)).isoformat(),
        "expires": (now + timedelta(seconds=1800)).isoformat(),
        "cleanup_expires": (now + timedelta(seconds=2400)).isoformat(),
        "offline_inhibition": {
            r: {
                "instance_id": vms[r]["id"],
                "boot_disk_id": disks[r]["id"],
                "all10masked": True,
                "receipt_sha256": "c" * 64,
            }
            for r in ROLES
        },
    }


class API:
    """REST boundary fixture, not the sequencing Model or live GCP evidence."""

    def __init__(self, scope):
        self.vms = {v["name"]: copy.deepcopy(v) for v in scope["vms"].values()}
        self.disks = {v["name"]: copy.deepcopy(v) for v in scope["boot_disks"].values()}
        self.job = copy.deepcopy(scope["job"])
        self.ops = {}
        self.executions = []
        self.calls = []
        self.fail_before = None
        self.lose_reply = None
        self.counter = 0
        self.hold_execution = False

    def request(self, host, path, *, method="GET", data=None, query=None, optional=False):
        call = (method, path)
        self.calls.append((host, method, path, copy.deepcopy(data), copy.deepcopy(query)))
        if self.fail_before == call:
            raise OSError("injected provider read/control failure")
        result = self.dispatch(path, method, data, query)
        if self.lose_reply == call:
            raise TimeoutError("injected lost reply after accepted provider mutation")
        return copy.deepcopy(result)

    def dispatch(self, path, method, data, query):
        if "/instances/" in path:
            name = path.split("/instances/")[1].split("/")[0]
            if method == "GET":
                return self.vms[name]
            action = path.rsplit("/", 1)[1]
            assert action in {"start", "stop"}
            self.vms[name]["status"] = "RUNNING" if action == "start" else "TERMINATED"
            self.counter += 1
            op = {
                "name": "operation-" + str(self.counter),
                "targetId": self.vms[name]["id"],
                "clientOperationId": query["requestId"],
                "status": "DONE",
                "operationType": action,
            }
            self.ops[COMPUTE + "/operations/" + op["name"]] = op
            return op
        if "/disks/" in path:
            return self.disks[path.rsplit("/", 1)[1]]
        if path == COMPUTE + "/operations":
            return {"items": list(self.ops.values()) if self.ops else []}
        if "/operations/" in path:
            return self.ops[path]
        if path == "v2/" + self.job["name"]:
            if method == "GET":
                return self.job
            assert method == "PATCH" and data["etag"] == self.job["etag"]
            self.job["template"] = copy.deepcopy(data["template"])
            self.job["etag"] = "new-etag"
            return self.run_op(self.job["name"])
        if path.endswith(":run"):
            assert data["etag"] == self.job["etag"] and data["overrides"]["taskCount"] == 1
            template = copy.deepcopy(self.job["template"]["template"])
            template["containers"][0].update(data["overrides"]["containerOverrides"][0])
            item = {
                "name": self.job["name"] + "/executions/fixture-owned",
                "uid": str(uuid.uuid4()),
                "etag": "execution-etag",
                "template": template,
                "runningCount": 1,
                "succeededCount": 0,
            }
            if not self.hold_execution:
                item.update(completionTime="2026-12-31T00:00:00Z", runningCount=0, succeededCount=1)
            self.executions.append(item)
            return self.run_op(item["name"])
        if path.endswith("/executions"):
            return {"executions": self.executions}
        if path.endswith(":cancel"):
            item = next(v for v in self.executions if "v2/" + v["name"] + ":cancel" == path)
            assert data["etag"] == item["etag"]
            item.update(completionTime="2026-12-31T00:00:00Z", runningCount=0, cancelledCount=1)
            return self.run_op(item["name"])
        return next(x for x in self.executions if "v2/" + x["name"] == path)

    def run_op(self, target):
        name = "projects/qtr-jarvis-prod/locations/us-central1/operations/run-" + str(len(self.ops))
        resource = (
            self.job
            if target == self.job["name"]
            else next(x for x in self.executions if x["name"] == target)
        )
        op = {"name": name, "done": True, "metadata": {"name": target, "uid": resource["uid"]}}
        self.ops["v2/" + name] = op
        return op


class Hosts:
    def __init__(self, scope):
        self.scope = scope
        self.calls = []
        self.fail = None

    def call(self, role, action, image):
        self.calls.append((role, action, image))
        if self.fail == (role, action):
            raise TimeoutError("native action outcome unknown")
        return {
            "role": role,
            "result": "pass",
            "image": image,
            "instance_id": self.scope["vms"][role]["id"],
        }


@pytest.fixture
def bundle(tmp_path):
    clock = Clock()
    scope = scope_fixture(clock)
    root = tmp_path / "state"
    root.mkdir(mode=0o700)
    state = FileState(root)
    api = API(scope)
    hosts = Hosts(scope)
    approval = {
        "owner": "joshuamyers22",
        "scope_sha256": digest(scope),
        "one_attempt_authorized": True,
        "original_production_changes_authorized": False,
        "review": "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/fixture.md",
    }
    adapter = CloudAdapter(scope, approval, api, state, hosts, clock=clock.time, sleep=clock.sleep)
    pulse(adapter, "999", "heartbeat")
    return adapter, api, hosts, clock, approval


def test_real_adapter_serializes_one_forward_attempt_and_supervisor_contains(bundle, tmp_path):
    a, api, hosts, clock, _ = bundle
    result = repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert not result["production_accepted"]
    assert [x[:2] for x in hosts.calls[:3]] == [(r, "inhibited") for r in ROLES]
    mutation = [x for x in api.calls if x[1] != "GET"]
    assert sum(x[2].endswith(":run") for x in mutation) == 1
    assert all(x[1] in {"POST", "PATCH"} for x in mutation)
    assert all("research-prod-" not in x[2] and "/jobs/research-job" not in x[2] for x in mutation)
    supervisor = Supervisor(a, "999")
    observed = supervisor.contain("qualified-candidate")
    assert observed["containment_verified"] and observed["observation"]["samples"] >= 10
    assert observed["observation"]["elapsed_seconds"] >= 180
    assert all(v["status"] == "TERMINATED" for v in api.vms.values())
    assert sum(x[2].endswith(":run") for x in api.calls if x[1] != "GET") == 1
    with pytest.raises((FileExistsError, RuntimeError)):
        repair.run(a, a.subject, tmp_path / "second.jsonl")


@pytest.mark.parametrize("role", ROLES)
def test_lost_start_reply_is_reconciled_by_request_id_without_start_retry(bundle, tmp_path, role):
    a, api, _, _, _ = bundle
    api.lose_reply = ("POST", COMPUTE + "/instances/" + a.scope["vms"][role]["name"] + "/start")
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert failed.value.containment_verified
    assert all(v["status"] == "TERMINATED" for v in api.vms.values())
    starts = [x for x in api.calls if x[1] == "POST" and x[2].endswith("/start")]
    assert len({x[2] for x in starts}) == len(starts)
    assert not any(x[2].endswith(":run") for x in api.calls)


def test_lost_submission_reply_never_resubmits_or_claims_unknown_operation_terminal(
    bundle, tmp_path
):
    a, api, _, _, _ = bundle
    api.hold_execution = True
    api.lose_reply = ("POST", "v2/" + a.subject.job_name + ":run")
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert not failed.value.containment_verified
    assert sum(x[2].endswith(":run") for x in api.calls) == 1
    assert sum(x[2].endswith(":cancel") for x in api.calls) == 1
    assert not api.executions[0]["runningCount"]
    assert all(v["status"] == "TERMINATED" for v in api.vms.values())


def test_missing_supervisor_stops_before_mutation(bundle, tmp_path):
    a, api, _, clock, _ = bundle
    clock.value += 11
    with pytest.raises(RuntimeError, match="heartbeat"):
        repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert all(x[1] == "GET" for x in api.calls)


def test_abort_during_native_action_prevents_next_start_and_stops_every_role(bundle, tmp_path):
    a, api, hosts, _, _ = bundle
    original = hosts.call

    def action(role, name, image):
        result = original(role, name, image)
        if role == "control":
            a.abort("supervisor")
        return result

    hosts.call = action
    with pytest.raises(repair.RepairFailed):
        repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert all(v["status"] == "TERMINATED" for v in api.vms.values())
    assert len([x for x in api.calls if x[1] == "POST" and x[2].endswith("/start")]) == 1


def test_foreign_execution_is_never_cancelled(bundle):
    a, api, _, _, _ = bundle
    api.executions = [
        {
            "name": a.subject.job_name + "/executions/foreign",
            "uid": str(uuid.uuid4()),
            "runningCount": 1,
            "template": {
                "containers": [
                    {
                        "image": a.subject.image,
                        "env": [{"name": "JARVIS_REPAIR_TOKEN", "value": "f" * 64}],
                    }
                ]
            },
        }
    ]
    assert a.locate_owned_probe("c" * 64, a.subject.image) is None
    with pytest.raises(RuntimeError, match="unrelated"):
        a.verify_containment()
    assert all(x[1] == "GET" for x in api.calls)


def test_production_scope_cannot_be_enabled_by_approval_json(bundle):
    a, api, hosts, clock, approval = bundle
    scope = copy.deepcopy(a.scope)
    scope["kind"] = "production"
    approval["scope_sha256"] = digest(scope)
    with pytest.raises(RuntimeError, match="qualified forward-only cloud adapter"):
        CloudAdapter(scope, approval, api, a.state, hosts, clock=clock.time)
    assert not api.calls


@pytest.mark.parametrize("change", ["id", "metadata", "serviceAccounts", "disks", "scheduling"])
def test_resource_drift_blocks_start_and_foreign_deletion_is_not_exposed(bundle, tmp_path, change):
    a, api, _, _, _ = bundle
    vm = api.vms[a.scope["vms"]["control"]["name"]]
    vm[change] = "drift"
    with pytest.raises((ValueError, TypeError)):
        repair.run(a, a.subject, tmp_path / "attempt.jsonl")
    assert all(x[1] == "GET" for x in api.calls)


def test_real_adapter_contract_accepts_staged_manifest_before_promotion(bundle, tmp_path):
    original, _, _, clock, approval = bundle
    scope = copy.deepcopy(original.scope)
    scope["image"] = (
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@"
        + original.subject.image.rsplit("@", 1)[1]
    )
    scope["job"]["template"]["template"]["containers"][0]["image"] = scope["image"]
    state_root = tmp_path / "stage-state"
    state_root.mkdir(mode=0o700)
    state = FileState(state_root)
    api = API(scope)
    hosts = Hosts(scope)
    approval = {**approval, "scope_sha256": digest(scope)}
    a = CloudAdapter(scope, approval, api, state, hosts, clock=clock.time, sleep=clock.sleep)
    pulse(a, "999", "heartbeat")
    result = repair.run(a, a.subject, tmp_path / "stage-attempt.jsonl")
    assert not result["production_accepted"]
    assert api.job["template"]["template"]["containers"][0]["image"] == scope["image"]
    assert all(image == scope["image"] for _, _, image in hosts.calls)
    assert Supervisor(a, "999").contain("staged-qualification")["containment_verified"]
