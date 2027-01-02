"""Forward-only repair sequencing; adapters must prove exact cloud ownership.

This engine has no previous-release or rollback operation. Its local fault
rehearsal is not qualification of a production cloud adapter or permission to
start production. An adapter must independently bind every operation to the
reviewed original identities, offline inhibition receipt and resource lease.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

ROLES = ("control", "feed", "notebook")


def require_qualified_cloud_adapter() -> None:
    raise RuntimeError(
        "Cold-contained maintenance deployment is blocked: remaining inventory, "
        "offline inhibition and a qualified forward-only cloud adapter are required. "
        "The frozen generic deploy command must not be used for this repair."
    )


@dataclass(frozen=True)
class Subject:
    image: str
    forbidden_digests: tuple[str, ...]
    job_name: str = "projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job"

    def validate(self) -> None:
        if not re.fullmatch(
            r"projects/qtr-jarvis-prod/locations/us-central1/jobs/"
            r"(?:research-job|jarvis-forward-[a-z0-9-]{1,38})",
            self.job_name,
        ):
            raise ValueError("Exact production or isolated qualification job required")
        isolated = self.job_name.rsplit("/", 1)[1].startswith("jarvis-forward-")
        # Qualification precedes production promotion. Use the same immutable
        # staged manifest without granting staging references to a production job.
        image_pattern = (
            r"us-central1-docker\.pkg\.dev/qtr-jarvis-(?:prod|stage)/research/base"
            r"(?::[A-Za-z0-9_.-]+)?@sha256:[0-9a-f]{64}"
            if isolated
            else r"us-central1-docker\.pkg\.dev/qtr-jarvis-prod/research/base:"
            r"[A-Za-z0-9_.-]+@sha256:[0-9a-f]{64}"
        )
        if not re.fullmatch(image_pattern, self.image):
            raise ValueError("Exact immutable image in the job's reviewed registry scope required")
        digest = self.image.rsplit("@", 1)[1]
        if (
            not self.forbidden_digests
            or digest in self.forbidden_digests
            or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in self.forbidden_digests)
        ):
            raise ValueError("Candidate must differ from every forbidden prior digest")


@dataclass(frozen=True)
class OwnedExecution:
    name: str
    uid: str
    token: str
    image: str

    def validate(self, token: str, image: str, *, job_name: str | None = None) -> None:
        parent = job_name or "projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job"
        if (
            not re.fullmatch(
                re.escape(parent) + r"/executions/[a-z0-9-]+",
                self.name,
            )
            or not re.fullmatch(
                r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", self.uid
            )
            or self.token != token
            or self.image != image
        ):
            raise ValueError("Exact owned execution identity/token/image required")


class Adapter(Protocol):
    def verify_prepared(self, subject: Subject) -> None: ...
    def start_inhibited(self, role: str) -> None: ...
    def prepare(self, role: str, image: str) -> None: ...
    def activate(self, role: str, image: str) -> None: ...
    def verify_role(self, role: str, image: str) -> None: ...
    def update_batch(self, image: str) -> None: ...
    def submit_probe_once(self, token: str, image: str) -> None: ...
    def locate_owned_probe(self, token: str, image: str) -> OwnedExecution | None: ...
    def verify_probe(self, execution: OwnedExecution) -> None: ...
    def verify_all(self, image: str) -> None: ...
    def finish_candidate(self) -> None: ...
    def stop_original(self, role: str) -> None: ...
    def cancel_owned_probe(self, execution: OwnedExecution) -> None: ...
    def verify_containment(self) -> None: ...


class RepairFailed(RuntimeError):
    def __init__(self, *, containment_verified: bool, failed_step: str, cleanup_errors: list[str]):
        self.containment_verified = containment_verified
        self.failed_step = failed_step
        self.cleanup_errors = cleanup_errors
        super().__init__(
            f"Forward repair failed at {failed_step}; containment verified={containment_verified}"
        )


def run(adapter: Adapter, subject: Subject, journal: Path) -> dict:
    """One attempt. Unknown submission/SSH/control outcomes never trigger replay."""
    subject.validate()
    # Read-only preflight failure grants no mutation/cleanup authority. The
    # adapter must prove ownership and approved mutation scope before returning.
    adapter.verify_prepared(subject)
    token = secrets.token_hex(32)
    fd = os.open(journal, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    attempted_probe = False
    step = "begin"

    def record(value: dict) -> None:
        data = (json.dumps(value, sort_keys=True) + "\n").encode()
        written = 0
        while written < len(data):
            size = os.write(fd, data[written:])
            if not size:
                raise OSError("Repair journal write made no progress")
            written += size
        os.fsync(fd)

    def call(name: str, action, *args):
        nonlocal step
        step = name
        record({"step": name, "state": "intent"})
        value = action(*args)
        record({"step": name, "state": "complete"})
        return value

    try:
        record(
            {
                "step": "begin",
                "image": subject.image,
                "probe_token": token,
                "automatic_retry": False,
            }
        )
        for role in ROLES:
            call("start-inhibited/" + role, adapter.start_inhibited, role)
        # Complete candidate/config/schema preflight for every role before any
        # application activation. Preparation must preserve stored private config.
        for role in ROLES:
            call("prepare/" + role, adapter.prepare, role, subject.image)
        for role in ROLES:
            call("activate/" + role, adapter.activate, role, subject.image)
            call("verify/" + role, adapter.verify_role, role, subject.image)
        call("update-batch", adapter.update_batch, subject.image)
        # Write ownership intent before submission, including a unique random
        # token passed in probe args. Set attempted before a possibly lost reply.
        record({"step": "submit-probe", "state": "intent", "token": token})
        step = "submit-probe"
        attempted_probe = True
        adapter.submit_probe_once(token, subject.image)
        owned = call("locate-probe", adapter.locate_owned_probe, token, subject.image)
        if owned is None:
            raise RuntimeError("Probe submission has no positively owned execution")
        owned.validate(token, subject.image, job_name=subject.job_name)
        call("verify-probe", adapter.verify_probe, owned)
        call("verify-all", adapter.verify_all, subject.image)
        call("finish-candidate", adapter.finish_candidate)
        record(
            {
                "result": "candidate-verified-awaiting-attended-observation",
                "production_accepted": False,
            }
        )
        return {
            "result": "candidate-verified-awaiting-attended-observation",
            "production_accepted": False,
        }
    except BaseException as failure:
        failed_step = step
        errors = []
        # Stop via the cloud control plane, not SSH, including roles with an
        # uncertain start/activation result. A failed stop must not skip others.
        for role in ROLES:
            try:
                adapter.stop_original(role)
            except BaseException as error:
                errors.append("stop/" + role + "/" + type(error).__name__)
        if attempted_probe:
            try:
                owned = adapter.locate_owned_probe(token, subject.image)
                if owned is not None:
                    owned.validate(token, subject.image, job_name=subject.job_name)
                    adapter.cancel_owned_probe(owned)
            except BaseException as error:
                errors.append("owned-probe/" + type(error).__name__)
        verified = False
        try:
            # Must read exact original VM identities all TERMINATED and *all*
            # executions inactive and owned submission operations terminal, with
            # an independent absence window. Unknown/unrelated runs block proof.
            adapter.verify_containment()
            verified = True
        except BaseException as error:
            errors.append("containment/" + type(error).__name__)
        try:
            record(
                {
                    "result": "failed",
                    "step": failed_step,
                    "containment_verified": verified,
                    "cleanup_errors": errors,
                    "failure_type": type(failure).__name__,
                }
            )
        except BaseException as error:
            errors.append("journal/" + type(error).__name__)
        raise RepairFailed(
            containment_verified=verified, failed_step=failed_step, cleanup_errors=errors
        ) from failure
    finally:
        os.close(fd)


if __name__ == "__main__":
    require_qualified_cloud_adapter()
