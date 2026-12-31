import copy
import json
from types import SimpleNamespace

import pytest

import failed_root_probe as old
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
                    {"path": "/dev/fixture1", "type": "part", "mountpoints": ["/"]}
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
        if "--version" in args:
            return SimpleNamespace(
                returncode=0, stdout="lsblk from util-linux 2.38.1\n", stderr=""
            )
        items = copy.deepcopy(state["blockdevices"])
        if "--tree" not in args:
            flat = []

            def visit(nodes):
                for node in nodes:
                    children = node.pop("children", [])
                    node["mountpoint"] = (node.get("mountpoints") or [None])[-1]
                    flat.append(node)
                    visit(children)

            visit(items)
            items = flat
        return SimpleNamespace(
            returncode=0, stdout=json.dumps({"blockdevices": items}), stderr=""
        )

    return state, calls, run


def test_stock_root_probe_is_only_the_exact_new_boot_and_inactive_daemons(environment):
    _state, calls, run = environment
    proof = r.probe({"expected_boot_device": "fixture"}, run)
    assert proof["uid"] == 0 and proof["clone_disks_attached_at_boot"] == 0
    assert len(calls) == 5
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
        state["blockdevices"][0]["children"][0]["mountpoints"] = ["/other"]
    with pytest.raises(ValueError):
        r.probe(value, run)


def test_previous_flat_query_reproduces_failure_and_corrected_tree_passes(
    environment, capsys
):
    _state, calls, run = environment
    with pytest.raises(ValueError, match="Root filesystem"):
        old.probe({"expected_boot_device": "fixture"}, run)
    assert "--tree" not in calls[-1]
    assert capsys.readouterr().err == ""
    value = r.probe({"expected_boot_device": "fixture"}, run)
    assert value["root_filesystem_from_helper_boot"] is True
    assert any("--tree" in argv for argv in calls)
    diagnostic = capsys.readouterr().err
    assert "JARVIS_ROOT_PROBE_DIAGNOSTIC " in diagnostic and '"children"' in diagnostic


def test_all_mountpoints_prevent_lossy_single_display_false_negative(environment):
    state, _calls, run = environment
    state["blockdevices"][0]["children"][0]["mountpoints"] = ["/", "/other"]
    assert r.probe({"expected_boot_device": "fixture"}, run)[
        "root_filesystem_from_helper_boot"
    ]


def test_failed_root_layout_retains_bounded_metadata_before_assertion(
    environment, capsys
):
    state, _calls, run = environment
    state["blockdevices"][0]["children"][0]["mountpoints"] = ["/other"]
    with pytest.raises(ValueError, match="Root filesystem"):
        r.probe({"expected_boot_device": "fixture"}, run)
    output = capsys.readouterr().err
    assert '"mountpoints": ["/other"]' in output and len(output.encode()) < 16384


def test_failed_layout_command_is_captured_without_retry(environment, capsys):
    _state, calls, original = environment

    def run(args, **kwargs):
        if args[0] == "lsblk":
            calls.append(args)
            return SimpleNamespace(
                returncode=32, stdout="", stderr="fixture diagnostic"
            )
        return original(args, **kwargs)

    with pytest.raises(ValueError, match="query failed"):
        r.probe({"expected_boot_device": "fixture"}, run)
    assert sum(argv[0] == "lsblk" for argv in calls) == 1
    assert '"returncode": 32' in capsys.readouterr().err


def test_oversize_metadata_is_hashed_and_refused(environment, capsys):
    state, _calls, run = environment
    state["blockdevices"][0]["children"][0]["mountpoints"] = ["x" * 20000]
    with pytest.raises(ValueError, match="bounded diagnostic"):
        r.probe({"expected_boot_device": "fixture"}, run)
    output = capsys.readouterr().err
    assert "omitted_oversize" in output and len(output.encode()) < 16384
