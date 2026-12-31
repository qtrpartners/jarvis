import json
import subprocess

import pytest

import staging_pause as pause


def marker():
    return {
        "project": pause.PROJECT,
        "name": pause.NAME,
        "identity": "123",
        "prior_status": "RUNNING",
        "stop_requested": True,
        "paused_verified_at": "2026-12-31T02:00:00+00:00",
    }


@pytest.mark.parametrize(
    "field,bad",
    [
        ("project", "qtr-jarvis-prod"),
        ("name", "research-prod-notebook"),
        ("identity", "other"),
        ("prior_status", "TERMINATED"),
    ],
)
def test_other_projects_names_identities_and_prior_states_cannot_be_restored(
    field, bad
):
    value = marker()
    value[field] = bad
    with pytest.raises(ValueError):
        pause.validate(value, {"id": "123", "status": "TERMINATED"})


def test_restore_starts_only_the_same_stopped_staging_notebook(monkeypatch, tmp_path):
    states = iter(
        [{"id": "123", "status": "TERMINATED"}, {"id": "123", "status": "RUNNING"}]
    )
    calls = []
    monkeypatch.setattr(pause, "metadata", lambda: next(states))
    monkeypatch.setattr(pause, "action", calls.append)
    value = pause.restore(marker(), tmp_path / "result.json")
    assert calls == ["start"]
    assert value["restored_status"] == "RUNNING"


def test_already_running_source_is_not_started_again(monkeypatch, tmp_path):
    monkeypatch.setattr(pause, "metadata", lambda: {"id": "123", "status": "RUNNING"})
    monkeypatch.setattr(
        pause, "action", lambda *a: pytest.fail("unexpected repeat start")
    )
    pause.restore(marker(), tmp_path / "result.json")


def test_absent_explicit_pause_authority_makes_no_cloud_call(tmp_path, monkeypatch):
    monkeypatch.setattr(pause, "metadata", lambda: pytest.fail("unapproved cloud call"))
    with pytest.raises(ValueError):
        pause.pause({"project": pause.PROJECT}, tmp_path / "marker.json", False)


def test_pause_records_identity_and_verifies_stopped_state(monkeypatch, tmp_path):
    states = iter(
        [{"id": "123", "status": "RUNNING"}, {"id": "123", "status": "TERMINATED"}]
    )
    calls = []
    monkeypatch.setattr(pause, "metadata", lambda: next(states))
    monkeypatch.setattr(pause, "action", calls.append)
    result = pause.pause(
        {
            "project": pause.PROJECT,
            "instances": [{"name": pause.NAME, "identity": "123"}],
        },
        tmp_path / "marker.json",
        True,
    )
    assert calls == ["stop"]
    assert "paused_verified_at" in result
    assert json.loads((tmp_path / "marker.json").read_text())["identity"] == "123"


def test_uncertain_stop_is_not_reported_as_a_restored_running_source(
    monkeypatch, tmp_path
):
    value = marker()
    value.pop("paused_verified_at")
    monkeypatch.setattr(pause, "metadata", lambda: {"id": "123", "status": "RUNNING"})
    with pytest.raises(ValueError, match="uncertain"):
        pause.restore(value, tmp_path / "result.json")


def test_existing_pause_marker_refuses_a_second_stop(tmp_path, monkeypatch):
    target = tmp_path / "marker.json"
    target.write_text("{}")
    monkeypatch.setattr(
        pause,
        "metadata",
        lambda: pytest.fail("repeated pause attempted metadata/action"),
    )
    with pytest.raises(ValueError, match="already exists"):
        pause.pause({}, target, True)


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(1, ["gcloud", "start"]),
        subprocess.TimeoutExpired(["gcloud", "start"], 240),
    ],
)
def test_uncertain_start_response_uses_same_identity_readback_without_retry(
    failure, monkeypatch, tmp_path
):
    states = iter(
        [{"id": "123", "status": "TERMINATED"}, {"id": "123", "status": "RUNNING"}]
    )
    calls = []
    monkeypatch.setattr(pause, "metadata", lambda: next(states))

    def action(verb):
        calls.append(verb)
        raise failure

    monkeypatch.setattr(pause, "action", action)
    value = pause.restore(marker(), tmp_path / "result.json")
    assert calls == ["start"]
    assert value["restored_status"] == "RUNNING"
    assert value["start_control_error"]["automatic_retry"] is False


@pytest.mark.parametrize(
    "actual",
    [
        {"id": "123", "status": "TERMINATED"},
        {"id": "other", "status": "RUNNING"},
    ],
)
def test_failed_start_without_matching_running_readback_never_claims_restoration(
    actual, monkeypatch, tmp_path
):
    states = iter([{"id": "123", "status": "TERMINATED"}, actual])
    monkeypatch.setattr(pause, "metadata", lambda: next(states))
    calls = []

    def action(verb):
        calls.append(verb)
        raise subprocess.CalledProcessError(1, ["gcloud", "start"])

    monkeypatch.setattr(pause, "action", action)
    target = tmp_path / "result.json"
    with pytest.raises(ValueError):
        pause.restore(marker(), target)
    assert calls == ["start"]
    assert not target.exists()
