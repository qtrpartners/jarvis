"""Synthetic releases acquire normal capacity and retain failure charges."""

from unittest.mock import Mock

import pytest

from jobs import aws_release_probe as probe


@pytest.mark.parametrize("fails", [False, True])
def test_release_probes_finish_exact_admission_attempt(monkeypatch, capsys, fails):
    monkeypatch.setenv("RP_ENV", "stage")
    monkeypatch.setenv("RP_RESOURCE_CLASS", "small")
    admission = Mock()
    admission.acquire.return_value = "owned-attempt"
    monkeypatch.setattr(probe.AdmissionConfig, "from_env", Mock(return_value="profile"))
    monkeypatch.setattr(probe, "Admission", Mock(return_value=admission))
    run = (
        Mock(side_effect=RuntimeError("private-driver-detail"))
        if fails
        else Mock(return_value={"synthetic": "only"})
    )
    monkeypatch.setattr(probe, "run_probe", run)
    assert probe.main(["--release-id", "a" * 32]) == int(fails)
    admission.acquire.assert_called_once()
    admission.finish.assert_called_once_with("owned-attempt", "failed" if fails else "complete")
    admission.close.assert_called_once()
    assert "private-driver-detail" not in capsys.readouterr().out


def test_release_probe_rejects_unreviewed_class_before_admission(monkeypatch):
    monkeypatch.setenv("RP_RESOURCE_CLASS", "large-memory")
    manager = Mock()
    monkeypatch.setattr(probe, "Admission", manager)
    with pytest.raises(ValueError, match="small"):
        probe.main(["--release-id", "a" * 32])
    manager.assert_not_called()
