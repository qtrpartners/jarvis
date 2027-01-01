import json
from datetime import UTC, datetime, timedelta

import pytest
import yaml

from scripts import maintenance_copy_application as application
from scripts import maintenance_copy_contract as contract
from scripts import maintenance_copy_runtime as runtime
from tests.test_scripts.test_maintenance_copy_contract import layout


@pytest.mark.parametrize("role", application.COMMANDS)
def test_exact_retained_compose_commands_compile_without_retained_credentials(role):
    from pathlib import Path

    path = Path(__file__).parents[1] / "fixtures/maintenance_original_compose" / (role + ".yml")
    retained = yaml.safe_load(path.read_text())
    model = application.compile_application(
        role,
        retained,
        "jarvis-forward-1234abcd",
        "a" * 64,
        "/mnt/jarvis-notebooks/.jarvis-forward-1234abcd" if role == "notebook" else None,
    )
    assert all(model["services"][n]["command"] == c for n, c in application.COMMANDS[role].items())
    assert all("env_file" not in v for v in model["services"].values())
    assert (
        model["services"][next(iter(application.COMMANDS[role]))]["environment"][
            "AIRFLOW_API_PASSWORDS_SECRET_ID"
        ]
        == ""
    )


def guest(tmp_path, role="control"):
    root, identity, hashes, binding = layout(tmp_path, role)
    result = contract.prepare_copy(root, role, identity, hashes, binding, "a" * 32)
    host = {
        "copy_contract_sha256": result["contract_sha256"],
        "retained_commands": application.COMMANDS[role],
    }
    complete = {
        "role": role,
        "contract_sha256": result["contract_sha256"],
        "original_changes_authorized": False,
    }
    (root / "var/lib/jarvis-copy-rehearsal/offline-complete.json").write_text(json.dumps(complete))
    host["offline_receipt_sha256"] = contract.digest(complete)
    request = {
        "role": role,
        "prefix": "jarvis-forward-1234abcd",
        "image": application.APP_IMAGE,
        "instance_id": "321",
        "expires": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        "host": host,
        "action": "inhibited",
    }
    value = runtime.CopyGuest(request, root=root, runner=lambda *a, **k: "inactive")
    return value


def inspected(value, service):
    specification = application.compile_application(
        value.role,
        {"services": {n: {"command": c} for n, c in application.COMMANDS[value.role].items()}},
        value.prefix,
        "a" * 64,
    )["services"][service]
    identifier = "b" * 64
    value.private_write(
        "container-" + service + ".json",
        {"id": identifier, "name": value.name(service), "image": specification["image"]},
    )
    image = {"Id": "sha256:" + "c" * 64, "Config": {"Entrypoint": ["entry"], "User": "app"}}
    ports = {}
    for p in specification.get("ports", []):
        address, source, target = p.split(":")
        ports[target + "/tcp"] = [{"HostIp": address, "HostPort": source}]
    row = {
        "Id": identifier,
        "Name": "/" + value.name(service),
        "Image": image["Id"],
        "Config": {
            "Image": specification["image"],
            "Entrypoint": ["entry"],
            "User": "app",
            "Cmd": specification["command"],
            "Labels": {"io.jarvis.copy": value.prefix},
            "Env": [k + "=" + v for k, v in specification["environment"].items()],
        },
        "HostConfig": {
            "RestartPolicy": {"Name": "no"},
            "NetworkMode": value.network,
            "PortBindings": ports,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges"],
        },
        "NetworkSettings": {"Networks": {value.network: {}}},
        "State": {"Running": True},
        "Mounts": [
            {
                "Source": m["source"],
                "Destination": m["target"],
                "RW": not m.get("read_only", False),
                "Type": "bind",
            }
            for m in specification.get("volumes", [])
        ],
    }
    calls = []

    def docker(*args, **kwargs):
        calls.append(args)
        return json.dumps([image] if args[:2] == ("image", "inspect") else [row])

    value.docker = docker
    return specification, row, calls


def test_actual_container_readback_uses_creation_id_and_exact_mounts(tmp_path):
    value = guest(tmp_path)
    spec, _, calls = inspected(value, "api-server")
    assert value.inspect_service("api-server", spec)
    assert calls[0] == ("inspect", "b" * 64)
    assert value.inhibited()["all10masked"]


@pytest.mark.parametrize(
    "change",
    [
        "id",
        "name",
        "image",
        "entrypoint",
        "command",
        "env",
        "port",
        "network",
        "user",
        "privilege",
        "mount",
        "restart",
    ],
)
def test_actual_readback_rejects_container_drift(tmp_path, change):
    value = guest(tmp_path)
    spec, row, _ = inspected(value, "api-server")
    if change == "id":
        row["Id"] = "d" * 64
    elif change == "name":
        row["Name"] = "/foreign"
    elif change == "image":
        row["Image"] = "sha256:" + "d" * 64
    elif change == "entrypoint":
        row["Config"]["Entrypoint"] = ["unsafe"]
    elif change == "command":
        row["Config"]["Cmd"] = ["unsafe"]
    elif change == "env":
        row["Config"]["Env"] = ["RP_ENV=prod"]
    elif change == "port":
        row["HostConfig"]["PortBindings"]["8080/tcp"][0]["HostIp"] = "0.0.0.0"
    elif change == "network":
        row["NetworkSettings"]["Networks"]["foreign"] = {}
    elif change == "user":
        row["Config"]["User"] = "root"
    elif change == "privilege":
        row["HostConfig"]["Privileged"] = True
    elif change == "mount":
        row["Mounts"][0]["Source"] = "/opt/research/control/runtime.env"
    else:
        row["HostConfig"]["RestartPolicy"]["Name"] = "always"
    with pytest.raises(ValueError):
        value.inspect_service("api-server", spec)


def test_private_daemon_never_reuses_old_docker_root_and_refuses_second_start(tmp_path):
    value = guest(tmp_path)
    (value.root / "var/lib/docker").mkdir()
    old = value.root / "var/lib/docker/old-container"
    old.write_text("never start this")
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if "info" in args:
            return json.dumps(
                {
                    "DockerRootDir": value.data + "/docker",
                    "Driver": "overlay2",
                    "DriverStatus": [["Backing Filesystem", "extfs"]],
                }
            )
        return ""

    value.run = run
    value.wait = lambda read, maximum: True
    value.start_daemons()
    daemon = json.loads((value.state / "daemon.json").read_text())
    assert daemon["features"] == {"containerd-snapshotter": False}
    assert daemon["storage-driver"] == "overlay2"
    assert old.read_text() == "never start this"
    flat = json.dumps(calls)
    assert '"--data-root", "/var/lib/jarvis-copy-runtime/docker"' in flat
    assert '"/var/lib/docker"' not in flat
    assert "--property=Restart=no" in flat
    with pytest.raises(FileExistsError):
        value.start_daemons()


def test_single_use_mutation_marker_rejects_replay(tmp_path):
    value = guest(tmp_path)
    value.marker("activate")
    with pytest.raises(FileExistsError):
        value.marker("activate")


def test_partial_offline_transaction_cannot_enter_native_activation(tmp_path):
    value = guest(tmp_path)
    (value.root / "var/lib/jarvis-copy-rehearsal/offline-complete.json").unlink()
    with pytest.raises(FileNotFoundError):
        runtime.CopyGuest(value.request, root=value.root, runner=value.run)


def test_native_cli_keeps_fixed_private_socket_and_stdin_secret(tmp_path):
    value = guest(tmp_path)
    calls = []
    value.run = lambda args, **kwargs: calls.append((args, kwargs)) or ""
    value.docker("login", "--password-stdin", stdin=b"synthetic-token")
    args, kwargs = calls[0]
    assert args[:3] == [
        "/usr/bin/docker",
        "--host",
        "unix:///run/jarvis-copy-rehearsal/docker.sock",
    ]
    assert "synthetic-token" not in json.dumps(args)
    assert kwargs["stdin"] == b"synthetic-token"


def test_bounded_command_failure_is_private_and_not_retried(tmp_path):
    value = runtime.Commands(tmp_path, datetime.now(UTC).timestamp() + 60)
    with pytest.raises(RuntimeError):
        value(["/bin/sh", "-c", "printf 'synthetic-private-diagnostic' >&2; exit 7"])
    receipt = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert receipt["returncode"] == 7 and not receipt["retry"]
    assert "synthetic-private-diagnostic" not in json.dumps(receipt)
    assert len(list(tmp_path.glob("*.err"))) == 1
