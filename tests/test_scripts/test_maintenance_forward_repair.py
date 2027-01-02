import json

import pytest

from scripts import maintenance_forward_repair as repair
from scripts.maintenance_forward_rehearsal import IMAGE, STEPS, SUBJECT, Model


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("after", [False, True])
def test_every_step_failure_stops_all_roles_without_old_release_fallback(tmp_path, step, after):
    model = Model(step, after)
    journal = tmp_path / "attempt.jsonl"
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(model, SUBJECT, journal)
    assert not model.running
    assert all("stop/" + r in model.events for r in repair.ROLES)
    assert not any("rollback" in e for e in model.events)
    assert not (set(model.role_images.values()) - {IMAGE})
    assert model.batch_image in {"old", IMAGE}
    if step == "locate-probe":
        assert not failed.value.containment_verified  # ownership read still fails
        assert "cancel-owned" not in model.events
    else:
        assert failed.value.containment_verified
        assert model.active_probe is None
    assert not any(
        json.loads(line).get("production_accepted") for line in journal.read_text().splitlines()
    )


def test_success_is_candidate_evidence_not_owner_acceptance_and_cannot_replay(tmp_path):
    model = Model()
    journal = tmp_path / "attempt.jsonl"
    result = repair.run(model, SUBJECT, journal)
    assert not result["production_accepted"]
    assert model.running == {"control", "feed"}
    assert model.batch_image == IMAGE
    previous_events = model.events[:]
    with pytest.raises(FileExistsError):
        repair.run(model, SUBJECT, journal)
    assert model.events == previous_events


def test_foreign_probe_never_cancelled_and_unresolved_submission_stays_failed(tmp_path):
    model = Model()
    model.bad_probe = True
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(model, SUBJECT, tmp_path / "attempt.jsonl")
    assert not failed.value.containment_verified
    assert "cancel-owned" not in model.events
    assert not model.running


def test_one_failed_stop_does_not_skip_other_stops_or_falsely_report_containment(tmp_path):
    model = Model("verify-all")
    model.stop_fail = "control"
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(model, SUBJECT, tmp_path / "attempt.jsonl")
    assert model.running == {"control"}
    assert not failed.value.containment_verified
    assert all("stop/" + r in model.events for r in repair.ROLES)


@pytest.mark.parametrize("signal", [KeyboardInterrupt, SystemExit])
def test_interruption_after_unknown_server_start_still_recontains_every_role(tmp_path, signal):
    model = Model()
    original = model.start_inhibited

    def interrupted(role):
        original(role)
        if role == "feed":
            raise signal()

    model.start_inhibited = interrupted
    with pytest.raises(repair.RepairFailed) as failed:
        repair.run(model, SUBJECT, tmp_path / "attempt.jsonl")
    assert failed.value.containment_verified and not model.running


def test_forbidden_or_mutable_image_rejected_before_preflight_or_journal(tmp_path):
    model = Model()
    for subject in [
        repair.Subject(IMAGE.split("@")[0], SUBJECT.forbidden_digests),
        repair.Subject(IMAGE, ("sha256:" + "a" * 64,)),
    ]:
        with pytest.raises(ValueError):
            repair.run(model, subject, tmp_path / "attempt.jsonl")
    assert not model.events and not (tmp_path / "attempt.jsonl").exists()


def test_production_gate_rejects_until_real_cloud_adapter_is_qualified():
    with pytest.raises(RuntimeError, match="qualified forward-only cloud adapter"):
        repair.require_qualified_cloud_adapter()


@pytest.mark.parametrize("tag", ["", ":maintenance"])
def test_staged_digest_allowed_only_for_isolated_qualification_job(tag):
    image = (
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base" + tag + "@sha256:" + "a" * 64
    )
    qualification = "projects/qtr-jarvis-prod/locations/us-central1/jobs/jarvis-forward-fixture"
    repair.Subject(image, ("sha256:" + "b" * 64,), qualification).validate()
    with pytest.raises(ValueError):
        repair.Subject(image, ("sha256:" + "b" * 64,)).validate()


def test_qualification_registry_allowlist_stays_exact():
    qualification = "projects/qtr-jarvis-prod/locations/us-central1/jobs/jarvis-forward-fixture"
    for image in [
        "us-central1-docker.pkg.dev/other-project/research/base@sha256:" + "a" * 64,
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/other/base@sha256:" + "a" * 64,
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base:mutable",
    ]:
        with pytest.raises(ValueError):
            repair.Subject(image, ("sha256:" + "b" * 64,), qualification).validate()
