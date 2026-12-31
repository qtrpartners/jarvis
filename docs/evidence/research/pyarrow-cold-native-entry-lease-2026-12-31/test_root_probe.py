import json
from types import SimpleNamespace

import pytest

import root_probe as r


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setattr(r.os, "geteuid", lambda: 0)
    monkeypatch.setattr(r.shutil, "which", lambda _tool: "/fixture/tool")
    monkeypatch.setattr(r.glob, "glob", lambda _pattern: [])
    monkeypatch.setattr(r.Path, "resolve", lambda _self, **_kw: r.Path("/dev/fixture"))
    state = {
        "daemon_status": 3,
        "blockdevices": [
            {
                "path": "/dev/fixture",
                "type": "disk",
                "children": [
                    {"path": "/dev/fixture1", "type": "part", "mountpoint": "/"}
                ],
            }
        ],
    }
    calls = []

    def run(args, **_kwargs):
        calls.append(args)
        if args[0] == "systemctl":
            return SimpleNamespace(returncode=state["daemon_status"])
        assert args[0] == "lsblk"
        return SimpleNamespace(
            stdout=json.dumps({"blockdevices": state["blockdevices"]})
        )

    return state, calls, run


def test_stock_root_probe_is_only_the_exact_new_boot_and_inactive_daemons(environment):
    _state, calls, run = environment
    proof = r.probe({"expected_boot_device": "fixture"}, run)
    assert proof["uid"] == 0 and proof["clone_disks_attached_at_boot"] == 0
    assert len(calls) == 4
    assert all(v[0] in {"systemctl", "lsblk"} for v in calls)


@pytest.mark.parametrize(
    "problem",
    [
        "nonroot",
        "bad_device",
        "active_daemon",
        "daemon_read_error",
        "missing_tool",
        "clone_attached",
        "extra_disk",
        "root_elsewhere",
    ],
)
def test_unready_or_unbounded_helper_never_proves_root(
    environment, monkeypatch, problem
):
    state, _calls, run = environment
    value = {"expected_boot_device": "fixture"}
    if problem == "nonroot":
        monkeypatch.setattr(r.os, "geteuid", lambda: 501)
    elif problem == "bad_device":
        value["expected_boot_device"] = "../../original"
    elif problem == "active_daemon":
        state["daemon_status"] = 0
    elif problem == "daemon_read_error":
        state["daemon_status"] = 1
    elif problem == "missing_tool":
        monkeypatch.setattr(r.shutil, "which", lambda _tool: None)
    elif problem == "clone_attached":
        monkeypatch.setattr(r.glob, "glob", lambda _pattern: ["/fixture/clone"])
    elif problem == "extra_disk":
        state["blockdevices"].append({"path": "/dev/other", "type": "disk"})
    else:
        state["blockdevices"][0]["children"][0]["mountpoint"] = "/other"
    with pytest.raises(ValueError):
        r.probe(value, run)
