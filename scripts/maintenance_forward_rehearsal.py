"""Local fault rehearsal against a stateful model; no cloud adapter or credentials."""

import tempfile
from pathlib import Path

from scripts import maintenance_forward_repair as repair

IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base:fixed@sha256:" + "a" * 64
SUBJECT = repair.Subject(IMAGE, ("sha256:" + "b" * 64, "sha256:" + "c" * 64))
STEPS = [
    *("start-inhibited/" + r for r in repair.ROLES),
    *("prepare/" + r for r in repair.ROLES),
    *[v for r in repair.ROLES for v in ("activate/" + r, "verify/" + r)],
    "update-batch",
    "submit-probe",
    "locate-probe",
    "verify-probe",
    "verify-all",
    "finish-candidate",
]


class Model:
    """Stateful control-plane model: failures may occur after server mutation."""

    def __init__(self, fail=None, after=False):
        self.fail = fail
        self.after = after
        self.running = set()
        self.active_probe = None
        self.role_images = {}
        self.batch_image = "old"
        self.events = []
        self.stop_fail = None
        self.bad_probe = False

    def event(self, name, action=lambda: None):
        self.events.append(name)
        if self.fail == name and not self.after:
            raise TimeoutError("synthetic lost control call")
        value = action()
        if self.fail == name and self.after:
            raise TimeoutError("synthetic lost response after server mutation")
        return value

    def verify_prepared(self, subject):
        assert subject == SUBJECT

    def start_inhibited(self, role):
        self.event("start-inhibited/" + role, lambda: self.running.add(role))

    def prepare(self, role, image):
        assert image == IMAGE
        self.event("prepare/" + role)

    def activate(self, role, image):
        assert image == IMAGE
        self.event("activate/" + role, lambda: self.role_images.update({role: image}))

    def verify_role(self, role, image):
        assert self.role_images[role] == image
        self.event("verify/" + role)

    def update_batch(self, image):
        assert image == IMAGE
        self.event("update-batch", lambda: setattr(self, "batch_image", image))

    def submit_probe_once(self, token, image):
        self.event(
            "submit-probe",
            lambda: setattr(
                self,
                "active_probe",
                repair.OwnedExecution(
                    "projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job/executions/research-job-owned",
                    "12345678-1234-1234-1234-123456789abc",
                    token,
                    image,
                ),
            ),
        )

    def locate_owned_probe(self, token, image):
        if self.bad_probe:
            return repair.OwnedExecution(
                "projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job/executions/unrelated",
                "12345678-1234-1234-1234-123456789abc",
                "foreign-token",
                image,
            )
        # One read may fail; containment must still attempt all original stops.
        return self.event("locate-probe", lambda: self.active_probe)

    def verify_probe(self, execution):
        assert execution == self.active_probe
        self.event("verify-probe", lambda: setattr(self, "active_probe", None))

    def verify_all(self, image):
        self.event("verify-all")
        assert set(self.role_images.values()) == {image} and self.batch_image == image

    def finish_candidate(self):
        self.event("finish-candidate", lambda: self.running.discard("notebook"))

    def stop_original(self, role):
        self.events.append("stop/" + role)
        if self.stop_fail == role:
            raise OSError("synthetic stop failure")
        self.running.discard(role)

    def cancel_owned_probe(self, execution):
        assert execution == self.active_probe
        self.events.append("cancel-owned")
        self.active_probe = None

    def verify_containment(self):
        self.events.append("containment-readback")
        if self.running or self.active_probe:
            raise RuntimeError("not contained")


def rehearse():
    count = 0
    with tempfile.TemporaryDirectory(prefix="jarvis-forward-model-") as name:
        root = Path(name)
        for after in (False, True):
            for index, step in enumerate(STEPS):
                model = Model(step, after)
                try:
                    repair.run(model, SUBJECT, root / f"failure-{after}-{index}.jsonl")
                except repair.RepairFailed as error:
                    if model.running or any("rollback" in event for event in model.events):
                        raise RuntimeError(
                            "Model containment/forward-only invariant failed"
                        ) from error
                    if error.containment_verified != (step != "locate-probe"):
                        raise RuntimeError("Model falsely reported containment") from error
                else:
                    raise RuntimeError("Injected failure was reported as success")
                count += 1
        model = Model()
        result = repair.run(model, SUBJECT, root / "candidate.jsonl")
        if result["production_accepted"] or model.running != {"control", "feed"}:
            raise RuntimeError("Candidate success disposition differs")
    return {
        "kind": "stateful-model-only",
        "fault_cases": count,
        "result": "pass",
        "production_adapter_qualified": False,
        "production_actions_performed": False,
    }
