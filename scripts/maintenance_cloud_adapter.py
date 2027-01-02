"""Real GCP forward-only control plane. Production remains independently gated.

The adapter never creates resources, acquires credentials, retries a mutation,
restores a prior release, or cancels an execution by name alone. A lease supplies
already provisioned exact identities and separately reviewed host preparation.
"""

from __future__ import annotations

import copy
import re
import time
import uuid
from datetime import datetime
from typing import Protocol

from scripts.maintenance_cloud_io import State, digest
from scripts.maintenance_forward_repair import (
    ROLES,
    OwnedExecution,
    Subject,
    require_qualified_cloud_adapter,
)

PROJECT = "qtr-jarvis-prod"
REGION = "us-central1"
ZONE = "us-central1-a"
COMPUTE = "compute/v1/projects/" + PROJECT + "/zones/" + ZONE
RUN = "v2/projects/" + PROJECT + "/locations/" + REGION
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


class Host(Protocol):
    def call(self, role: str, action: str, image: str) -> dict: ...


def epoch(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timezone-aware lease timestamps required")
    return value.timestamp()


def vm_binding(value):
    if not isinstance(value.get("scheduling"), dict):
        raise ValueError("Malformed provider scheduling response")
    result = {
        k: value.get(k)
        for k in (
            "name",
            "id",
            "disks",
            "networkInterfaces",
            "tags",
            "metadata",
            "deletionProtection",
            "serviceAccounts",
        )
    }
    result["scheduling"] = {
        k: value.get("scheduling", {}).get(k)
        for k in ("terminationTime", "instanceTerminationAction", "automaticRestart")
    }
    return result


def containers(value):
    return value["template"]["template"]["containers"]


def terminal_cancelled(execution):
    """Cloud Run may omit completionTime when cancellation precedes startup."""
    generation = execution.get("generation")
    if (
        execution.get("reconciling", False) is not False
        or not isinstance(generation, str)
        or not re.fullmatch(r"[1-9][0-9]{0,18}", generation)
        or execution.get("observedGeneration") != generation
    ):
        return False
    counts = {
        k: execution.get(k, 0)
        for k in ["runningCount", "succeededCount", "failedCount", "cancelledCount"]
    }
    task_count = execution.get("taskCount")
    if (
        type(task_count) is not int
        or task_count <= 0
        or any(type(v) is not int or v < 0 for v in counts.values())
        or counts["runningCount"] != 0
        or counts["succeededCount"] != 0
        or counts["failedCount"] != 0
        or counts["cancelledCount"] != task_count
    ):
        return False
    conditions = execution.get("conditions")
    if not isinstance(conditions, list) or any(not isinstance(c, dict) for c in conditions):
        return False
    completed = [c for c in conditions if c.get("type") == "Completed"]
    return (
        len(completed) == 1
        and completed[0].get("state") == "CONDITION_FAILED"
        and completed[0].get("executionReason") == "CANCELLED"
    )


def active(execution):
    running = execution.get("runningCount", 0)
    if type(running) is not int or running != 0:
        return True
    return not execution.get("completionTime") and not terminal_cancelled(execution)


def same_image(actual, expected):
    if not isinstance(actual, str) or actual.count("@") != 1:
        return False
    name, pin = actual.split("@")
    wanted, wanted_pin = expected.split("@")
    return pin == wanted_pin and name.split(":", 1)[0] == wanted.split(":", 1)[0]


class CloudAdapter:
    def __init__(
        self,
        scope: dict,
        approval: dict,
        api,
        state: State,
        hosts: Host | None,
        *,
        clock=time.time,
        sleep=time.sleep,
    ):
        self.scope, self.api, self.state, self.hosts = copy.deepcopy(scope), api, state, hosts
        self.clock, self.sleep = clock, sleep
        self.scope_sha = digest(scope)
        self.authorized = False
        self.subject = Subject(
            scope["image"], tuple(scope["forbidden_digests"]), scope["job"]["name"]
        )
        self.subject.validate()
        if scope.get("kind") == "production":
            # No JSON flag bypasses the protected production gate.
            require_qualified_cloud_adapter()
        prefix = scope.get("prefix", "")
        if scope.get("kind") != "qualification" or not re.fullmatch(
            r"jarvis-forward-[a-z0-9-]{1,38}", prefix
        ):
            raise ValueError("Reviewed isolated qualification scope required")
        if (
            scope["job"]["name"]
            != "projects/" + PROJECT + "/locations/" + REGION + "/jobs/" + prefix
        ):
            raise ValueError("Job must belong to this exact isolated scope")
        if set(scope["vms"]) != set(ROLES):
            raise ValueError("Exactly three scoped roles required")
        ids = []
        for role, vm in scope["vms"].items():
            if vm["name"] != prefix + "-" + role or not re.fullmatch(r"[1-9][0-9]{0,19}", vm["id"]):
                raise ValueError("Exact isolated VM name/numeric identity required")
            if any(
                n.get("accessConfigs") or n.get("ipv6AccessConfigs")
                for n in vm["networkInterfaces"]
            ):
                raise ValueError("Private qualification VMs required")
            ids.append(vm["id"])
        if len(set(ids)) != 3 or scope.get("supervisor_id") in ids:
            raise ValueError("Separate VM identities and independent supervisor required")
        if not re.fullmatch(UUID, scope["job"]["uid"]):
            raise ValueError("Exact job UID required")
        task = scope["job"]["template"]["template"]
        if (
            len(prefix) > 24
            or task.get("serviceAccount")
            != prefix + "-probe@" + PROJECT + ".iam.gserviceaccount.com"
            or task.get("maxRetries", 0) != 0
            or task.get("timeout") != "120s"
            or scope["job"]["template"].get("taskCount") != 1
            or len(task["containers"]) != 1
            or task["containers"][0].get("env")
            or task.get("volumes")
            or task.get("vpcAccess")
        ):
            raise ValueError("Isolated bounded probe identity/configuration required")
        self.begin, self.end = epoch(scope["not_before"]), epoch(scope["expires"])
        self.cleanup_end = epoch(scope["cleanup_expires"])
        if not 0 < self.end - self.begin <= 3600 or not 180 <= self.cleanup_end - self.end <= 1800:
            raise ValueError("Bounded repair/cleanup lease required")
        for vm in scope["vms"].values():
            schedule = vm.get("scheduling", {})
            if (
                schedule.get("instanceTerminationAction") != "STOP"
                or schedule.get("automaticRestart") is not False
                or epoch(schedule.get("terminationTime", "")) > self.end
            ):
                raise ValueError("Absolute provider stop deadline within lease required")
        if not (
            approval.get("owner") == "joshuamyers22"
            and approval.get("scope_sha256") == self.scope_sha
            and approval.get("one_attempt_authorized") is True
            and approval.get("original_production_changes_authorized") is False
            and re.fullmatch(
                r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
                approval.get("review", ""),
            )
        ):
            raise ValueError("Named owner approval of exact isolated scope required")
        self.authorized = True

    def read_vm(self, role):
        expected = self.scope["vms"][role]
        value = self.api.request(
            "compute.googleapis.com", COMPUTE + "/instances/" + expected["name"]
        )
        if vm_binding(value) != vm_binding(expected):
            raise ValueError("Scoped VM/disk/network/metadata identity drift")
        boots = [x for x in value["disks"] if x.get("boot")]
        disk = self.scope["boot_disks"][role]
        if (
            len(boots) != 1
            or disk["name"] != expected["name"]
            or not boots[0]["source"].endswith(
                "/projects/" + PROJECT + "/zones/" + ZONE + "/disks/" + disk["name"]
            )
        ):
            raise ValueError("Exact isolated boot attachment required")
        actual = self.api.request("compute.googleapis.com", COMPUTE + "/disks/" + disk["name"])
        if actual["id"] != disk["id"]:
            raise ValueError("Boot disk identity drift")
        return value

    def read_job(self):
        value = self.api.request("run.googleapis.com", "v2/" + self.scope["job"]["name"])
        if value["name"] != self.scope["job"]["name"] or value["uid"] != self.scope["job"]["uid"]:
            raise ValueError("Job identity drift")
        expected = copy.deepcopy(self.scope["job"]["template"])
        actual = copy.deepcopy(value["template"])
        old = expected["template"]["containers"]
        new = actual["template"]["containers"]
        if len(old) != 1 or len(new) != 1:
            raise ValueError("Exactly one job container required")
        if not any(
            same_image(new[0]["image"], ref) for ref in [old[0]["image"], self.subject.image]
        ):
            raise ValueError("Unreviewed job image")
        new[0]["image"] = old[0]["image"]
        fixed = (
            "labels",
            "annotations",
            "binaryAuthorization",
            "launchStage",
            "client",
            "clientVersion",
        )
        if actual != expected or any(value.get(k) != self.scope["job"].get(k) for k in fixed):
            raise ValueError("Private job configuration drift")
        return value

    def executions(self):
        value = self.api.request(
            "run.googleapis.com",
            "v2/" + self.scope["job"]["name"] + "/executions",
            query={"pageSize": 100},
        )
        if value.get("nextPageToken"):
            raise ValueError("Execution inventory incomplete; no mutation authority inferred")
        return value.get("executions", [])

    def require_live_supervisor(self):
        started = self.clock()
        checked = set()
        # A read can cross a slot boundary. Refresh the newest candidate after
        # each reply, and cover the full ten-second age across three slot keys.
        # This is a bounded read lookup, never a mutation or authentication retry.
        for _ in range(6):
            now = self.clock()
            if not 0 <= now - started <= 5:
                break
            newest = int(now // 5)
            slot = next((s for s in range(newest, newest - 3, -1) if s not in checked), None)
            if slot is None:
                break
            checked.add(slot)
            value = self.state.get(f"heartbeat-{slot}.json")
            observed = self.clock()
            at = value.get("at") if value else None
            if (
                value
                and value.get("scope_sha256") == self.scope_sha
                and value.get("supervisor_id") == self.scope["supervisor_id"]
                and isinstance(at, (int, float))
                and not isinstance(at, bool)
                and slot * 5 <= at < (slot + 1) * 5
                and 0 <= observed - at <= 10
                and 0 <= observed - started <= 5
            ):
                return
        raise RuntimeError("Independent supervisor heartbeat missing/stale")

    def mutation_allowed(self):
        if not self.authorized or not self.begin <= self.clock() < self.end - 30:
            raise RuntimeError("Repair lease lacks full request reserve")
        if self.state.get("abort.json"):
            raise RuntimeError("Containment tombstone forbids further repair mutations")
        self.require_live_supervisor()
        if not self.begin <= self.clock() < self.end - 30:
            raise RuntimeError("Repair lease lacks full request reserve after heartbeat reads")

    def create_intent(self, name, details, *, cleanup=False):
        if cleanup:
            if not self.authorized or self.clock() >= self.cleanup_end:
                raise RuntimeError("Cleanup authority expired")
        else:
            self.mutation_allowed()
        value = {"scope_sha256": self.scope_sha, "at": self.clock(), **details}
        self.state.create(name + ".json", value)
        # Recheck after durable intent; no new RPC may cross an observed abort.
        if not cleanup:
            self.mutation_allowed()
        return value

    def wait(self, predicate, *, cleanup=False):
        deadline = min(self.cleanup_end if cleanup else self.end, self.clock() + 180)
        while self.clock() < deadline:
            value = predicate()
            if value:
                return value
            self.sleep(5)
        raise TimeoutError("Bounded provider readback exhausted")

    def compute_ops(self):
        value = self.api.request(
            "compute.googleapis.com",
            COMPUTE + "/operations",
            query={"maxResults": 100, "filter": "targetLink eq .*" + self.scope["prefix"] + ".*"},
        )
        if value.get("nextPageToken"):
            raise ValueError("Scoped operation inventory incomplete")
        return value.get("items", [])

    def compute_operation(self, value, role, request_id):
        if (
            str(value.get("targetId")) != self.scope["vms"][role]["id"]
            or value.get("clientOperationId") != request_id
            or not re.fullmatch(r"operation-[A-Za-z0-9-]+", value.get("name", ""))
        ):
            raise ValueError("Compute operation identity/request mismatch")
        return value

    def change_vm(self, role, action, *, cleanup_state=None):
        before = self.read_vm(role)
        cleanup = action == "stop"
        if action not in {"start", "stop"}:
            raise ValueError("Only forward start or containment stop is available")
        expected = "TERMINATED" if action == "start" else "RUNNING"
        if cleanup and before["status"] == "TERMINATED":
            return
        if cleanup and before["status"] in {"STOPPING", "STAGING", "PROVISIONING"}:
            # Read an accepted/uncertain start to a stable state before one stop.
            before = self.wait(
                lambda: (
                    value
                    if (value := self.read_vm(role))["status"] in {"RUNNING", "TERMINATED"}
                    else None
                ),
                cleanup=True,
            )
            if before["status"] == "TERMINATED":
                return
        if before["status"] != expected:
            raise ValueError("Unexpected VM lifecycle state")
        request_id = str(uuid.uuid4())
        details = {"kind": "compute", "role": role, "action": action, "request_id": request_id}
        if cleanup_state is None:
            self.create_intent(action + "-" + role, details, cleanup=cleanup)
        else:
            if not cleanup or not self.authorized or self.clock() >= self.cleanup_end:
                raise RuntimeError("Fallback journal is containment-only inside the cleanup lease")
            cleanup_state.create(
                action + "-" + role + ".json",
                {
                    "scope_sha256": self.scope_sha,
                    "at": self.clock(),
                    **details,
                },
            )
        value = self.api.request(
            "compute.googleapis.com",
            COMPUTE + "/instances/" + before["name"] + "/" + action,
            method="POST",
            data={},
            query={"requestId": request_id},
        )
        op = self.compute_operation(value, role, request_id)
        target_state = self.state if cleanup_state is None else cleanup_state
        target_state.create(
            action + "-" + role + "-operation.json",
            {"scope_sha256": self.scope_sha, "name": op["name"]},
        )

        def done():
            current = self.api.request(
                "compute.googleapis.com", COMPUTE + "/operations/" + op["name"]
            )
            self.compute_operation(current, role, request_id)
            if current.get("error"):
                raise RuntimeError("Compute operation failed")
            return current["status"] == "DONE"

        self.wait(done, cleanup=cleanup)
        target = "RUNNING" if action == "start" else "TERMINATED"
        self.wait(lambda: self.read_vm(role)["status"] == target, cleanup=cleanup)

    def host(self, role, action):
        self.mutation_allowed()
        budgets = {"inhibited": 30, "prepare": 600, "activate": 180, "verify": 60}
        if self.clock() + budgets[action] + 30 >= self.end:
            raise TimeoutError("Full native action and stop window required")
        if self.hosts is None or self.read_vm(role)["status"] != "RUNNING":
            raise ValueError("Pinned native host transport and running exact VM required")
        self.create_intent(
            "host-" + action + "-" + role, {"kind": "host", "role": role, "action": action}
        )
        result = self.hosts.call(role, action, self.subject.image)
        if not (
            result.get("role") == role
            and result.get("instance_id") == self.scope["vms"][role]["id"]
            and result.get("image") == self.subject.image
            and result.get("result") == "pass"
        ):
            raise ValueError("Host result is foreign, failed or for a different image")
        return result

    def verify_prepared(self, subject):
        if subject != self.subject or not self.begin <= self.clock() < self.end - 300:
            raise ValueError("Exact subject and full initial window required")
        self.mutation_allowed()
        for role in ROLES:
            if self.read_vm(role)["status"] != "TERMINATED":
                raise ValueError("All roles must begin stopped")
            proof = self.scope["offline_inhibition"][role]
            if (
                proof.get("boot_disk_id") != self.scope["boot_disks"][role]["id"]
                or proof.get("instance_id") != self.scope["vms"][role]["id"]
                or proof.get("all10masked") is not True
                or not re.fullmatch(r"[0-9a-f]{64}", proof.get("receipt_sha256", ""))
            ):
                raise ValueError("Reviewed exact boot inhibition proof required")
        self.read_job()
        if any(active(x) for x in self.executions()):
            raise ValueError("Batch must begin idle")
        self.state.create(
            "prepared.json",
            {"scope_sha256": self.scope_sha, "at": self.clock(), "image": subject.image},
        )

    def start_inhibited(self, role):
        self.change_vm(role, "start")
        self.host(role, "inhibited")

    def prepare(self, role, image):
        if image != self.subject.image:
            raise ValueError("Image drift")
        self.host(role, "prepare")

    def activate(self, role, image):
        if image != self.subject.image:
            raise ValueError("Image drift")
        self.host(role, "activate")

    def verify_role(self, role, image):
        if image != self.subject.image:
            raise ValueError("Image drift")
        self.host(role, "verify")

    def run_operation(self, value, expected_execution=None):
        if not re.fullmatch(
            re.escape(RUN) + r"/operations/[A-Za-z0-9_-]+", "v2/" + value.get("name", "")
        ):
            raise ValueError("Foreign Cloud Run operation")
        metadata = value.get("metadata", {})
        target = metadata.get("name", "")
        if target == self.subject.job_name:
            if metadata.get("uid") != self.scope["job"]["uid"]:
                raise ValueError("Cloud Run operation job UID mismatch")
        elif target.startswith(self.subject.job_name + "/executions/"):
            if not re.fullmatch(UUID, metadata.get("uid", "")):
                raise ValueError("Cloud Run operation execution UID absent")
        else:
            raise ValueError("Cloud Run operation target is outside the scoped job")
        if (
            expected_execution is not None
            and value.get("metadata", {}).get("name") != expected_execution
        ):
            raise ValueError("Cloud Run operation target mismatch")
        if value.get("error"):
            raise RuntimeError("Cloud Run operation failed")
        return value

    def wait_run_operation(self, op, *, cleanup=False):
        self.run_operation(op)
        target = op["metadata"]["name"]
        uid = op["metadata"]["uid"]

        def done():
            current = self.api.request("run.googleapis.com", "v2/" + op["name"])
            self.run_operation(current)
            if current["metadata"]["name"] != target or current["metadata"]["uid"] != uid:
                raise ValueError("Cloud Run operation target changed")
            return current.get("done") is True

        self.wait(done, cleanup=cleanup)

    def update_batch(self, image):
        if image != self.subject.image:
            raise ValueError("Image drift")
        current = self.read_job()
        template = copy.deepcopy(current["template"])
        template["template"]["containers"][0]["image"] = image
        self.create_intent(
            "patch-job",
            {
                "kind": "job-patch",
                "job_uid": current["uid"],
                "etag": current["etag"],
                "template_sha256": digest(template),
            },
        )
        body = {"name": current["name"], "etag": current["etag"], "template": template}
        for field in (
            "labels",
            "annotations",
            "binaryAuthorization",
            "launchStage",
            "client",
            "clientVersion",
        ):
            if field in current:
                body[field] = current[field]
        op = self.api.request(
            "run.googleapis.com",
            "v2/" + current["name"],
            method="PATCH",
            data=body,
        )
        self.run_operation(op)
        self.state.create(
            "patch-job-operation.json", {"scope_sha256": self.scope_sha, "name": op["name"]}
        )
        self.wait_run_operation(op)
        if not same_image(containers(self.read_job())[0]["image"], image):
            raise ValueError("Job image update not verified")

    def submit_probe_once(self, token, image):
        if self.clock() + 150 >= self.end:
            raise TimeoutError("Full probe and stop window required")
        if image != self.subject.image or not re.fullmatch(r"[0-9a-f]{64}", token):
            raise ValueError("Exact image and probe ownership token required")
        job = self.read_job()
        if not same_image(containers(job)[0]["image"], image) or any(
            active(x) for x in self.executions()
        ):
            raise ValueError("Updated idle job required")
        self.create_intent(
            "submit-probe",
            {"kind": "submission", "token": token, "image": image, "job_uid": job["uid"]},
        )
        op = self.api.request(
            "run.googleapis.com",
            "v2/" + job["name"] + ":run",
            method="POST",
            data={
                "etag": job["etag"],
                "overrides": {
                    "taskCount": 1,
                    "timeout": "120s",
                    "containerOverrides": [
                        {
                            "name": containers(job)[0].get("name", ""),
                            "args": [
                                "release-probe",
                                "--release-id",
                                token,
                                "--expected-cloud",
                                "gcp",
                            ],
                            "env": [{"name": "JARVIS_REPAIR_TOKEN", "value": token}],
                        }
                    ],
                },
            },
        )
        self.run_operation(op)
        self.state.create(
            "submit-probe-operation.json", {"scope_sha256": self.scope_sha, "name": op["name"]}
        )

    def owned(self, value, token, image):
        name = value.get("name", "")
        if not name.startswith(self.subject.job_name + "/executions/"):
            raise ValueError("Foreign execution parent")
        items = value["template"]["containers"]
        if len(items) != 1 or not same_image(items[0]["image"], image):
            return None
        matches = [
            x.get("value")
            for x in items[0].get("env", [])
            if x.get("name") == "JARVIS_REPAIR_TOKEN"
        ]
        if matches != [token]:
            return None
        result = OwnedExecution(name, value["uid"], token, image)
        result.validate(token, image, job_name=self.subject.job_name)
        return result

    def locate_owned_probe(self, token, image):
        found = [v for x in self.executions() if (v := self.owned(x, token, image)) is not None]
        if len(found) > 1:
            raise ValueError("Ambiguous owned executions; no broad cancellation")
        return found[0] if found else None

    def execution(self, owned):
        owned.validate(owned.token, self.subject.image, job_name=self.subject.job_name)
        value = self.api.request("run.googleapis.com", "v2/" + owned.name)
        if self.owned(value, owned.token, owned.image) != owned:
            raise ValueError("Execution UID/token/image changed")
        return value

    def verify_probe(self, execution):
        value = self.wait(
            lambda: (v if not active(v) else None) if (v := self.execution(execution)) else None
        )
        if (
            value.get("succeededCount") != 1
            or value.get("failedCount", 0)
            or value.get("cancelledCount", 0)
        ):
            raise ValueError("Probe execution did not succeed")
        receipt = self.state.get("submit-probe-operation.json")
        if receipt is None:
            raise RuntimeError("Submission operation outcome unknown")
        op = self.api.request("run.googleapis.com", "v2/" + receipt["name"])
        self.run_operation(op, execution.name)
        if not op.get("done"):
            raise RuntimeError("Submission operation not terminal")

    def verify_all(self, image):
        for role in ROLES:
            # A fresh read is distinct from the earlier one-use verification action.
            if self.hosts is None:
                raise ValueError("Native host transport absent")
            self.mutation_allowed()
            result = self.hosts.call(role, "verify", image)
            if (
                result.get("result") != "pass"
                or result.get("image") != image
                or result.get("instance_id") != self.scope["vms"][role]["id"]
            ):
                raise ValueError("Final role verification failed")
        if not same_image(containers(self.read_job())[0]["image"], image):
            raise ValueError("Final batch drift")

    def abort(self, reason):
        value = {"scope_sha256": self.scope_sha, "reason": reason, "at": self.clock()}
        try:
            self.state.create("abort.json", value)
        except FileExistsError:
            if self.state.get("abort.json").get("scope_sha256") != self.scope_sha:
                raise ValueError("Foreign abort state") from None

    def stop_original(self, role):
        self.abort("containment")
        try:
            self.change_vm(role, "stop")
        except FileExistsError:
            # Another containment actor owns this exact stop; do not submit again.
            self.wait(lambda: self.read_vm(role)["status"] == "TERMINATED", cleanup=True)

    def cancel_owned_probe(self, execution):
        value = self.execution(execution)
        if not active(value):
            return
        self.create_intent(
            "cancel-probe",
            {
                "kind": "cancel",
                "name": execution.name,
                "uid": execution.uid,
                "token": execution.token,
                "image": execution.image,
            },
            cleanup=True,
        )
        op = self.api.request(
            "run.googleapis.com",
            "v2/" + execution.name + ":cancel",
            method="POST",
            data={"etag": value["etag"]},
        )
        self.run_operation(op, execution.name)
        self.state.create(
            "cancel-probe-operation.json", {"scope_sha256": self.scope_sha, "name": op["name"]}
        )
        self.wait_run_operation(op, cleanup=True)
        self.wait(lambda: not active(self.execution(execution)), cleanup=True)

    def verify_containment(self):
        # No short/one-read acceptance. Unknown operations remain unresolved.
        started, samples = None, 0
        while self.clock() < self.cleanup_end:
            if any(self.read_vm(r)["status"] != "TERMINATED" for r in ROLES):
                raise RuntimeError("Role containment incomplete")
            self.read_job()
            if any(active(x) for x in self.executions()):
                raise RuntimeError("An owned or unrelated execution is still active")
            ops = self.compute_ops()
            for role in ROLES:
                for action in ["start", "stop"]:
                    intent = self.state.get(action + "-" + role + ".json")
                    if intent:
                        matches = [
                            x for x in ops if x.get("clientOperationId") == intent["request_id"]
                        ]
                        if len(matches) != 1:
                            raise RuntimeError("Compute mutation outcome unresolved")
                        op = self.compute_operation(matches[0], role, intent["request_id"])
                        if op["status"] != "DONE":
                            raise RuntimeError("Compute mutation not terminal")
            for action in ["patch-job", "submit-probe", "cancel-probe"]:
                if self.state.get(action + ".json"):
                    receipt = self.state.get(action + "-operation.json")
                    if receipt is None:
                        raise RuntimeError("Cloud Run mutation outcome unresolved")
                    op = self.api.request("run.googleapis.com", "v2/" + receipt["name"])
                    self.run_operation(op)
                    if not op.get("done"):
                        raise RuntimeError("Cloud Run mutation not terminal")
            samples += 1
            started = self.clock() if started is None else started
            if samples >= 10 and self.clock() - started >= 180:
                return {
                    "samples": samples,
                    "elapsed_seconds": self.clock() - started,
                    "scope_sha256": self.scope_sha,
                }
            self.sleep(20)
        raise TimeoutError("Independent absence deadline exhausted")

    def finish_candidate(self):
        # Qualified isolated resources always return to containment, even on success.
        self.stop_original("notebook")
        self.state.create(
            "candidate.json",
            {"scope_sha256": self.scope_sha, "production_accepted": False, "at": self.clock()},
        )
