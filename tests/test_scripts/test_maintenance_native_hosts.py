import hashlib
import json
import socket
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import maintenance_native_hosts as native
from scripts.maintenance_native_connector import Connector
from tests.test_scripts.test_maintenance_cloud_adapter import Clock, scope_fixture


def configured(tmp_path):
    scope = scope_fixture(Clock())
    tmp_path.chmod(0o700)
    scope["operator_auth"] = {"evidence_directory": str(tmp_path), "username": "fixture"}
    scope["native_masters"] = {
        r: {
            "socket": str(tmp_path / "master"),
            "instance_id": scope["vms"][r]["id"],
            "strict_host_key_pinning": True,
            "authenticated_once": True,
            "username": "fixture",
        }
        for r in scope["vms"]
    }
    scope["hosts"] = {r: {} for r in scope["vms"]}
    scope["host_agent_sha256"] = hashlib.sha256(
        Path(native.__file__).with_name("maintenance_host_agent.py").read_bytes()
    ).hexdigest()
    return scope


def test_native_capsule_uses_only_existing_master_and_keeps_private_trace(tmp_path, monkeypatch):
    scope = configured(tmp_path)
    control = tempfile.TemporaryDirectory(prefix="jarvis-native-", dir="/tmp")
    for entry in scope["native_masters"].values():
        entry["socket"] = str(Path(control.name) / "master")
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(Path(control.name) / "master"))
    checks = []
    commands = []

    def check(argv, **kwargs):
        checks.append(argv)
        return SimpleNamespace(returncode=0)

    class Process:
        returncode = 0
        pid = 123

        def __init__(self, argv, **kwargs):
            commands.append(argv)
            self.out = kwargs["stdout"]
            self.err = kwargs["stderr"]
            assert kwargs["start_new_session"] is True

        def communicate(self, request=None, timeout=None):
            value = json.loads(request)
            assert value["action"] == "inhibited" and value["image"] == scope["image"]
            self.out.write(
                json.dumps(
                    {
                        "role": "control",
                        "instance_id": "1",
                        "image": scope["image"],
                        "result": "pass",
                    }
                )
            )
            self.out.flush()
            self.err.write("fixture trace retained")
            self.err.flush()

    monkeypatch.setattr(native.subprocess, "run", check)
    monkeypatch.setattr(native.subprocess, "Popen", Process)
    try:
        result = native.NativeHosts(scope).call("control", "inhibited", scope["image"])
        assert result["result"] == "pass"
        assert "-oProxyCommand=/usr/bin/false" in commands[0]
        assert "-oPubkeyAuthentication=no" in commands[0]
        assert "-O" in checks[0] and "check" in checks[0]
        assert (tmp_path / "control-inhibited-1.err").read_text() == "fixture trace retained"
        receipt = json.loads((tmp_path / "control-inhibited-1.json").read_text())
        assert receipt["native_mux_only"] and not receipt["retry_allowed"]
    finally:
        s.close()
        control.cleanup()


def test_dead_master_cannot_authenticate_during_later_actions(tmp_path):
    scope = configured(tmp_path)
    with pytest.raises(FileNotFoundError):
        native.NativeHosts(scope).call("control", "verify", scope["image"])
    scope["native_masters"]["control"]["authenticated_once"] = False
    with pytest.raises(RuntimeError, match="initial inhibited"):
        native.NativeHosts(scope).call("control", "prepare", scope["image"])


def test_consumed_connector_intent_refuses_before_any_profile_or_key_access(tmp_path):
    scope = configured(tmp_path)
    scope["operator_auth"]["gcloud"] = "unused"
    (tmp_path / "control-connect.json").write_text("{}")
    with pytest.raises(FileExistsError, match="already consumed"):
        Connector(scope, None).connect("control")


def test_original_host_name_is_rejected_even_if_a_native_socket_is_supplied(tmp_path):
    scope = configured(tmp_path)
    scope["vms"]["control"]["name"] = "research-prod-control"
    with pytest.raises(ValueError, match="fresh qualification"):
        native.NativeHosts(scope)
    with pytest.raises(ValueError, match="Production authentication"):
        Connector(scope, None)
