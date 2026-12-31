"""Real loopback SSH multiplex proof. No cloud, OS Login or host SSH daemon."""

import hashlib
import json
import socket
import subprocess
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import paramiko

import inspection_controls as controls
import native_entry as entry
from bounded_master import Master
from test_inspection_controls import scope
from test_native_entry import entry as entry_fixture
from test_native_entry import write

records = {"authentications": 0, "connections": 0, "commands": []}
stop = threading.Event()
root = Path(tempfile.mkdtemp(prefix="jarvis-native-proof-", dir="/private/tmp"))
root.chmod(0o700)
fixture_generator = None
try:
    scoped = scope.__wrapped__(root)
    fixture_generator = entry_fixture.__wrapped__(scoped)
    _, plan, current, helper, boot, metadata, control = next(fixture_generator)
    (root / "client_key").unlink()
    (root / "client_key.pub").unlink()
    for name in ["host", "client_key"]:
        subprocess.run(
            [
                "/usr/bin/ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-f",
                str(root / name),
                "-N",
                "",
            ],
            check=True,
            capture_output=True,
        )
    (root / "client_key.pub").chmod(0o600)
    host = paramiko.Ed25519Key.from_private_key_file(str(root / "host"))
    client = paramiko.Ed25519Key.from_private_key_file(str(root / "client_key"))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(1)
    port = listener.getsockname()[1]
    plan["code_sha256"]["client_key.pub"] = hashlib.sha256(
        (root / "client_key.pub").read_bytes()
    ).hexdigest()
    write(root, "execution-intent.json", {"plan_sha256": controls.canonical_sha(plan)})
    write(
        root,
        "key-registration-verified.json",
        {
            "public_sha256": plan["code_sha256"]["client_key.pub"],
            "expires_at_epoch": datetime.now(UTC).timestamp() + 3600,
        },
    )
    metadata["response"]["queryValue"]["items"][0] = {
        "namespace": "hostkeys",
        "key": host.get_name(),
        "value": host.get_base64(),
    }
    pinning = entry.pin(root, plan, helper, boot, metadata)
    known = root / "known_hosts"
    checked = subprocess.run(
        ["/usr/bin/ssh-keygen", "-lf", str(known)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert checked.returncode == 0
    write(
        root,
        "known-hosts-native-validation.json",
        {"returncode": 0, "known_hosts_sha256": pinning["known_hosts_sha256"]},
    )
    transports = []

    class Server(paramiko.ServerInterface):
        def get_allowed_auths(self, user):
            return "publickey"

        def check_auth_publickey(self, user, key):
            if user == "fixture" and key.asbytes() == client.asbytes():
                records["authentications"] += 1
                return paramiko.AUTH_SUCCESSFUL
            return paramiko.AUTH_FAILED

        def check_channel_request(self, kind, channelid):
            return (
                paramiko.OPEN_SUCCEEDED
                if kind == "session"
                else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
            )

        def check_channel_exec_request(self, channel, command):
            text = command.decode()
            records["commands"].append(text)

            def answer():
                channel.sendall(
                    json.dumps({"command": text, "fixture": True}).encode() + b"\n"
                )
                channel.send_exit_status(0)
                channel.close()

            threading.Thread(target=answer, daemon=True).start()
            return True

    def serve():
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            records["connections"] += 1
            transport = paramiko.Transport(conn)
            transports.append(transport)
            transport.add_server_key(host)
            transport.start_server(server=Server())
            while transport.is_active() and not stop.is_set():
                channel = transport.accept(1)
                if channel is None:
                    continue

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    planned = entry.authorize_master(root, plan, helper, boot, current, control)
    # Local fixture replaces only the transport/destination. Production has no override.
    args = [v for v in planned if not v.startswith("-oProxyCommand=")]
    args[-1:] = ["-p", str(port), "127.0.0.1"]
    intent = json.loads((root / "initial-master-intent.json").read_text())
    intent["argv_sha256"] = controls.canonical_sha(args)
    write(root, "initial-master-intent.json", intent)
    entry.open_master(root, args)
    master = Master(control, "127.0.0.1", "fixture")
    for command in [
        "user-probe",
        "stock-root-probe",
        "inventory-control",
        "inventory-feed",
        "inventory-notebook",
        "rehearse-control",
        "rehearse-feed",
        "rehearse-notebook",
        "fault-model",
    ]:
        result = master.run(command, timeout=15)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["command"] == command
    authenticated_connections = sum(t.is_authenticated() for t in transports)
    assert records["connections"] == 1 and authenticated_connections == 1
    assert master.close().returncode == 0
    for _ in range(20):
        if not control.exists():
            break
        time.sleep(0.05)
    try:
        master.run("forbidden-fallback", timeout=5)
    except (FileNotFoundError, ValueError, RuntimeError):
        pass
    else:
        raise AssertionError("Missing master allowed fallback")
    assert (
        records["connections"] == 1 and "forbidden-fallback" not in records["commands"]
    )
    print(
        json.dumps(
            {
                "result": "pass",
                "kind": "real-loopback-OpenSSH/Paramiko fixture",
                "authenticated_connections": records["connections"],
                "authenticated_sessions": authenticated_connections,
                "public_key_offer_and_signature_callbacks": records["authentications"],
                "reused_commands": len(records["commands"]),
                "missing_master_fallback": "refused",
                "GCP_calls": 0,
                "host_SSH_settings_changed": False,
                "production_native_builder_used": True,
                "fixture_transport_override": "loopback only; production IAP not qualified by fixture",
                "native_entry_sha256": hashlib.sha256(
                    Path(entry.__file__).read_bytes()
                ).hexdigest(),
                "bounded_master_sha256": hashlib.sha256(
                    (Path(__file__).parent / "bounded_master.py").read_bytes()
                ).hexdigest(),
            }
        )
    )
finally:
    if "master" in locals() and "control" in locals() and control.exists():
        try:
            master.close()
        except (FileNotFoundError, ValueError, RuntimeError):
            pass
    for _ in range(40):
        if "control" not in locals() or not control.exists():
            break
        time.sleep(0.05)
    if fixture_generator is not None:
        try:
            next(fixture_generator)
        except StopIteration:
            pass
    stop.set()
    for transport in locals().get("transports", []):
        transport.close()
    if "listener" in locals():
        listener.close()
    # Only this positively-created temporary fixture directory is removed.
    import shutil

    shutil.rmtree(
        root,
        onexc=lambda function, path, error: (
            None
            if isinstance(error, FileNotFoundError)
            else (_ for _ in ()).throw(error)
        ),
    )
