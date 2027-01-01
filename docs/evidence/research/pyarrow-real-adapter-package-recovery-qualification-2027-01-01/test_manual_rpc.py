"""Exercise actual one-use transport with successful and lost-reply HTTP fixtures."""

import json
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path

import pytest

m = import_module("manual_rpc")
policy = import_module("lease_policy")


def fixture(tmp_path):
    p = json.loads((Path(__file__).parent / "plan-private.json").read_text())
    a = json.loads((Path(__file__).parent / "approval-template.json").read_text())
    for key, value in list(a.items()):
        if isinstance(value, bool) and key not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[key] = True
    a["review"] = "https://github.com/qtrpartners/jarvis/blob/" + "0" * 40 + "/docs/test.md"
    a["plan_sha256"] = policy.sha(p)
    started = datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
    (tmp_path / "approval.json").write_text(json.dumps(a))
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"at": started.isoformat(), "plan_sha256": policy.sha(p)})
    )
    request = policy.create_requests(p, started)["create-vm-control"]
    (tmp_path / "guard-intent.json").write_text(json.dumps({"request_sha256": policy.sha(request)}))
    return p, a, started, request


@pytest.mark.parametrize("lost_reply", [False, True])
def test_one_transport_dispatch_uses_full_timeout_and_never_replays(
    tmp_path, monkeypatch, lost_reply
):
    p, _, _, request = fixture(tmp_path)
    calls = []

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, bound):
            return b'{"name":"fixture-operation"}'

    class Opener:
        def open(self, req, timeout):
            calls.append(timeout)
            assert req.get_method() == "POST"
            if lost_reply:
                raise TimeoutError("fixture lost reply")
            return Response()

    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "P", p)
    monkeypatch.setattr(m.subprocess, "check_output", lambda *args, **kwargs: "fixture-token")
    monkeypatch.setattr(m, "build_opener", lambda *args: Opener())
    if lost_reply:
        with pytest.raises(m.ManualError, match="outcome unknown"):
            m.call(request, "create-vm-control", intent="guard-intent.json")
        assert len(list((tmp_path / "manual-provider").glob("*-uncertain.json"))) == 1
        assert not list((tmp_path / "manual-provider").glob("*-response.json"))
    else:
        assert (
            m.call(request, "create-vm-control", intent="guard-intent.json")["name"]
            == "fixture-operation"
        )
        assert len(list((tmp_path / "manual-provider").glob("*-response.json"))) == 1
    with pytest.raises(FileExistsError):
        m.call(request, "create-vm-control", intent="guard-intent.json")
    assert calls == [120]


def test_full_reply_reservation_is_checked_before_mutation_intent(tmp_path, monkeypatch):
    p, a, started, _ = fixture(tmp_path)
    p["asset_sha256"] = {}
    a["plan_sha256"] = policy.sha(p)
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"at": started.isoformat(), "plan_sha256": policy.sha(p)})
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return started + timedelta(seconds=1100)

    monkeypatch.setattr(policy, "datetime", Clock)
    current = {
        "observed_at": Clock.now(UTC).isoformat(),
        "originals_unchanged_stopped": True,
        "batch_idle": True,
    }
    with pytest.raises(TimeoutError, match="Full120-second"):
        policy.authorize_creation(tmp_path, p, a, "create-vm-control", current)
    assert not (tmp_path / "create-vm-control-intent.json").exists()
