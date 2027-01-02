import hashlib
import json

import pytest

pytest.importorskip("resource")
from scripts import maintenance_host_agent as agent
from tests.test_scripts.test_maintenance_cloud_adapter import Clock, scope_fixture


@pytest.fixture
def host(tmp_path, monkeypatch):
    scope = scope_fixture(Clock())
    token = "a" * 32
    units = tmp_path / "etc/systemd/system"
    units.mkdir(parents=True)
    for name in agent.MASKS:
        (units / name).symlink_to("/dev/null")
    journal = tmp_path / "var/lib/jarvis-cold-repair" / token
    journal.mkdir(parents=True)
    raw = json.dumps(
        {
            "result": "masked",
            "applied": list(agent.MASKS),
            "preimages": {"units": {name: {"kind": "absent"} for name in agent.MASKS}},
        }
    ).encode()
    (journal / "journal.json").write_bytes(raw)
    request = {
        "role": "control",
        "action": "inhibited",
        "image": scope["image"],
        "instance_id": "1",
        "expires": scope["expires"],
        "prefix": scope["prefix"],
        "host": {
            "inhibition_token": token,
            "inhibition_journal_sha256": hashlib.sha256(raw).hexdigest(),
        },
    }
    calls = []

    def command(argv):
        calls.append(argv)
        if argv[:2] == ["systemctl", "show"]:
            return "inactive"
        if argv[:3] == ["docker", "ps", "-q"]:
            return ""
        if argv[:3] == ["docker", "image", "inspect"]:
            return json.dumps([{"RepoDigests": [scope["image"]]}])
        if argv[:2] == ["docker", "create"]:
            return "c" * 64
        if argv[:2] == ["docker", "inspect"]:
            return json.dumps(
                [
                    {
                        "Id": "c" * 64,
                        "Config": {
                            "Image": scope["image"],
                            "Labels": {"io.jarvis.forward": scope["prefix"]},
                        },
                        "State": {"Running": True},
                        "HostConfig": {"RestartPolicy": {"Name": "no"}, "NetworkMode": "none"},
                        "Mounts": [],
                    }
                ]
            )
        if argv[:2] == ["docker", "exec"]:
            return json.dumps(agent.VERSIONS)
        return ""

    monkeypatch.setattr(agent.Agent, "registry_login", lambda self: None)
    return tmp_path, request, calls, command


def test_real_capsule_preserves_app_masks_and_requires_exact_runtime(host):
    root, request, calls, command = host
    assert agent.Agent(request, root=root, runner=command).execute()["result"] == "pass"
    request["action"] = "prepare"
    agent.Agent(request, root=root, runner=command).execute()
    for name in set(agent.MASKS) - agent.DAEMONS:
        assert (root / "etc/systemd/system" / name).is_symlink()
    for name in agent.DAEMONS:
        assert not (root / "etc/systemd/system" / name).exists()
    request["action"] = "activate"
    result = agent.Agent(request, root=root, runner=command).execute()
    assert result["qualification_only"] and not result["production_application_activated"]
    create = next(x for x in calls if x[:2] == ["docker", "create"])
    for flag in ["--read-only", "--cap-drop", "--network", "--security-opt", "--restart"]:
        assert flag in create
    assert create[create.index("--network") + 1] == "none"
    assert not any("unmask" in x or "restart" in x for x in calls if x[0] == "systemctl")
    with pytest.raises(FileExistsError):
        agent.Agent(request, root=root, runner=command).execute()


def test_no_activation_from_incomplete_preparation(host):
    root, request, _, command = host
    a = agent.Agent(request, root=root, runner=command)
    a.marker("prepare")
    for name in agent.DAEMONS:
        (root / "etc/systemd/system" / name).unlink()
    request["action"] = "activate"
    with pytest.raises(FileNotFoundError):
        agent.Agent(request, root=root, runner=command).execute()


def test_unknown_preimage_blocks_daemon_restoration(host):
    root, request, calls, command = host
    p = root / "var/lib/jarvis-cold-repair" / request["host"]["inhibition_token"] / "journal.json"
    value = json.loads(p.read_text())
    value["preimages"]["units"]["docker.service"] = {"kind": "file"}
    p.write_text(json.dumps(value))
    request["host"]["inhibition_journal_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    request["action"] = "prepare"
    with pytest.raises(ValueError, match="preimage"):
        agent.Agent(request, root=root, runner=command).execute()
    assert not calls and all((root / "etc/systemd/system" / n).is_symlink() for n in agent.MASKS)


def test_retained_container_restart_blocks_daemon_start(host):
    root, request, calls, command = host
    directory = root / "var/lib/docker/containers/container"
    directory.mkdir(parents=True)
    (directory / "hostconfig.json").write_text(json.dumps({"RestartPolicy": {"Name": "always"}}))
    request["action"] = "prepare"
    with pytest.raises(ValueError, match="auto-start"):
        agent.Agent(request, root=root, runner=command).execute()
    assert not any(x[:2] == ["systemctl", "start"] for x in calls)


def test_unexpected_autostart_keeps_every_app_mask(host):
    root, request, calls, command = host
    request["action"] = "prepare"

    def unexpected(argv):
        return "foreign-container" if argv[:3] == ["docker", "ps", "-q"] else command(argv)

    with pytest.raises(ValueError, match="auto-start"):
        agent.Agent(request, root=root, runner=unexpected).execute()
    assert all(
        (root / "etc/systemd/system" / n).is_symlink() for n in set(agent.MASKS) - agent.DAEMONS
    )
    assert not any(x[:2] == ["docker", "create"] for x in calls)


def test_isolated_capsule_accepts_staged_digest_without_production_promotion(host):
    root, request, _, command = host
    request["image"] = (
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:" + "b" * 64
    )
    assert agent.Agent(request, root=root, runner=command).execute()["result"] == "pass"
