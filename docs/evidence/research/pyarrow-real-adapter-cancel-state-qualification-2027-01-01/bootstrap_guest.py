"""Bootstrap only fresh named qualification guests; never an original host."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

MDS = "http://metadata.google.internal/computeMetadata/v1/"
MASKS = (
    "docker.service",
    "docker.socket",
    "containerd.service",
    "jarvis-compose@.service",
    "jarvis-compose@control.service",
    "jarvis-compose@feed.service",
    "jarvis-compose@notebook.service",
    "jarvis-platform-metrics.service",
    "jarvis-platform-metrics.timer",
    "jarvis-notebook-storage.service",
)


def metadata(path):
    with urlopen(
        Request(MDS + path, headers={"Metadata-Flavor": "Google"}), timeout=5
    ) as r:
        return r.read(256 * 1024).decode()


def publish(key, value):
    raw = json.dumps(value, sort_keys=True).encode()
    if len(raw) > 14000:
        raise ValueError("Bounded bootstrap metadata required")
    with urlopen(
        Request(
            MDS + "instance/guest-attributes/jarvis-forward/" + key,
            data=raw,
            headers={"Metadata-Flavor": "Google", "Content-Type": "application/json"},
            method="PUT",
        ),
        timeout=5,
    ) as r:
        r.read(256)


def command(args, timeout=600):
    subprocess.run(
        args,
        check=True,
        timeout=timeout,
        env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"},
    )


def download_package(package, target, *, runner=command, clock=time.monotonic):
    """At most two identical unauthenticated GETs inside one download budget."""
    if target.exists() or target.is_symlink():
        raise ValueError("Package target must be new")
    started = clock()
    for attempt in [1, 2]:
        remaining = 180 - (clock() - started)
        if remaining <= 0:
            raise TimeoutError("Package download acceptance budget exhausted")
        args = [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--connect-timeout",
            f"{min(10, remaining):.3f}",
            "--max-time",
            f"{remaining:.3f}",
            "--max-filesize",
            str(package["size"]),
            "-o",
            str(target),
            package["url"],
        ]
        try:
            runner(args, timeout=remaining + 10)
        except subprocess.CalledProcessError as error:
            if error.returncode != 28 or attempt != 1 or clock() - started >= 180:
                raise
            if target.exists() or target.is_symlink():
                info = target.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                    raise ValueError("Unexpected partial package target") from None
                target.unlink()
            continue
        elapsed = clock() - started
        if elapsed > 180:
            raise TimeoutError("Package returned beyond download acceptance budget")
        if (
            target.is_symlink()
            or hashlib.sha256(target.read_bytes()).hexdigest() != package["sha256"]
        ):
            raise ValueError("Docker package checksum differs")
        return {
            "name": package["name"],
            "sha256": package["sha256"],
            "attempts": attempt,
            "elapsed_seconds": elapsed,
            "checksum_verified": True,
        }
    raise AssertionError("Package attempt bound exhausted")


def install_code(config, root):
    import io

    data = base64.b64decode(config["bundle_base64"], validate=True)
    if hashlib.sha256(data).hexdigest() != config["bundle_sha256"]:
        raise ValueError("Frozen source differs")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if len(z.infolist()) != len(config["bundle_members"]) or set(
            z.namelist()
        ) != set(config["bundle_members"]):
            raise ValueError("Bundle inventory differs")
        for name in z.namelist():
            path = Path(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or not re.fullmatch(r"scripts/[a-z_]+\.py", name)
            ):
                raise ValueError("Unsafe source member")
            value = z.read(name)
            if hashlib.sha256(value).hexdigest() != config["bundle_members"][name]:
                raise ValueError("Module bytes differ")
            destination = root / path
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            destination.write_bytes(value)
            destination.chmod(0o600)


def role_guest(config, root, role, identity):
    marker = root / "initialized.json"
    if not marker.exists():
        if role not in ("control", "feed", "notebook"):
            raise ValueError("Fresh role required")
        package_root = root / "packages"
        package_root.mkdir(mode=0o700)
        downloads = []
        for package in config["docker_packages"]:
            target = package_root / (package["name"] + ".deb")
            downloads.append(download_package(package, target))
        proof = root / "package-downloads.json"
        with proof.open("x") as stream:
            json.dump(downloads, stream, sort_keys=True)
        proof.chmod(0o600)
        command(["apt-get", "update"], timeout=300)
        command(
            [
                "apt-get",
                "install",
                "-y",
                "--no-install-recommends",
                "-o",
                "Dpkg::Lock::Timeout=120",
                *[
                    str(package_root / (p["name"] + ".deb"))
                    for p in config["docker_packages"]
                ],
            ],
            timeout=600,
        )
        command(
            ["systemctl", "start", "containerd.service", "docker.service"], timeout=60
        )
        # Warm the immutable image before stopping the role. This keeps the actual
        # guarded preparation windows intact and never runs an application container.
        request = Request(
            MDS + "instance/service-accounts/default/token",
            headers={"Metadata-Flavor": "Google"},
        )
        with urlopen(request, timeout=5) as r:
            token = json.load(r)["access_token"]
        auth = root / "docker"
        auth.mkdir(mode=0o700)
        subprocess.run(
            [
                "docker",
                "--config",
                str(auth),
                "login",
                "--username",
                "oauth2accesstoken",
                "--password-stdin",
                "us-central1-docker.pkg.dev",
            ],
            input=token.encode(),
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
        )
        command(
            ["docker", "--config", str(auth), "pull", "--quiet", config["image"]],
            timeout=600,
        )
        if subprocess.check_output(
            ["docker", "ps", "-aq"], text=True, timeout=15
        ).strip():
            raise ValueError("Fresh guest unexpectedly contains containers")
        command(
            [
                "systemctl",
                "stop",
                "docker.service",
                "docker.socket",
                "containerd.service",
            ],
            timeout=60,
        )
        units = Path("/etc/systemd/system")
        if any((units / n).exists() or (units / n).is_symlink() for n in MASKS):
            raise ValueError("Unexpected existing local unit; no overwrite")
        journal = Path("/var/lib/jarvis-cold-repair") / config["inhibition_token"]
        journal.mkdir(parents=True, mode=0o700)
        before = {
            "schema_version": 1,
            "production_authorized": False,
            "units": {n: {"kind": "absent"} for n in MASKS},
        }
        for name in MASKS:
            (units / name).symlink_to("/dev/null")
        value = {
            "schema_version": 1,
            "token": config["inhibition_token"],
            "preimages": before,
            "applied": list(MASKS),
            "result": "masked",
            "original_host_boot_authorized": False,
        }
        p = journal / "journal.json"
        p.write_text(json.dumps(value, sort_keys=True))
        p.chmod(0o600)
        command(["systemctl", "daemon-reload"], timeout=30)
        source = root / "scripts/maintenance_auth_observer.py"
        source.chmod(0o700)
        service = Path("/etc/systemd/system/jarvis-forward-auth.service")
        service.write_text(
            "[Unit]\nAfter=ssh.service\n[Service]\nType=simple\nExecStart=/usr/bin/python3 "
            + str(source)
            + "\n[Install]\nWantedBy=multi-user.target\n"
        )
        command(["systemctl", "daemon-reload"], timeout=30)
        command(
            ["systemctl", "enable", "--now", "jarvis-forward-auth.service"], timeout=30
        )
        marker.write_text(
            json.dumps({"instance_id": identity, "image": config["image"]})
        )
        marker.chmod(0o600)
        command(["sync"], timeout=30)
    raw = (
        Path("/var/lib/jarvis-cold-repair")
        / config["inhibition_token"]
        / "journal.json"
    ).read_bytes()
    if any(
        not (Path("/etc/systemd/system") / name).is_symlink()
        or os.readlink(Path("/etc/systemd/system") / name) != "/dev/null"
        for name in MASKS
    ):
        raise ValueError("Bootstrap masks missing")
    publish(
        "ready",
        {
            "instance_id": identity,
            "role": role,
            "all10masked": True,
            "image": config["image"],
            "inhibition_token": config["inhibition_token"],
            "inhibition_journal_sha256": hashlib.sha256(raw).hexdigest(),
            "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "runtime_containers_started": 0,
            "package_downloads": json.loads(
                (root / "package-downloads.json").read_text()
            ),
        },
    )


def watcher(config, root, identity):
    sys.path.insert(0, str(root))
    from scripts.maintenance_cloud_io import GCSState, GoogleJSON

    api = GoogleJSON(metadata=True)
    state = GCSState(api, config["state_bucket"], config["prefix"])
    publish(
        "ready",
        {
            "instance_id": identity,
            "role": "watch",
            "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "production_changes": False,
        },
    )
    deadline = time.monotonic() + config["await_scope_seconds"]
    while time.monotonic() < deadline:
        scope = state.get("scope.json")
        approval = state.get("scope-approval.json")
        if scope is not None and approval is not None:
            if (
                scope["supervisor_id"] != identity
                or scope["prefix"] != config["prefix"]
            ):
                raise ValueError("Foreign scope supplied to watcher")
            for name, value in [
                ("scope.json", scope),
                ("scope-approval.json", approval),
            ]:
                p = root / name
                with p.open("x") as f:
                    json.dump(value, f)
                p.chmod(0o600)
            command(
                [
                    "/usr/bin/python3",
                    "-m",
                    "scripts.maintenance_supervisor",
                    "--scope",
                    str(root / "scope.json"),
                    "--approval",
                    str(root / "scope-approval.json"),
                ],
                # The independent observer must outlive the whole remaining
                # containment window, including startup waiting and cleanup.
                timeout=max(
                    1,
                    min(
                        5400,
                        int(
                            datetime.fromisoformat(
                                scope["cleanup_expires"].replace("Z", "+00:00")
                            ).timestamp()
                            - time.time()
                            - 5
                        ),
                    ),
                ),
            )
            return
        time.sleep(15)
    raise TimeoutError(
        "No approved derived scope arrived; no resource mutation attempted"
    )


def main():
    os.umask(0o077)
    config = json.loads(Path(sys.argv[1]).read_text())
    if not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", config["prefix"]):
        raise ValueError("New qualification prefix required")
    name = metadata("instance/name")
    identity = metadata("instance/id")
    role = config["role"]
    if name != config["prefix"] + "-" + role:
        raise ValueError("Original/non-task host rejected before changes")
    root = Path("/opt/jarvis-forward") / config["prefix"]
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.resolve() != root:
        raise ValueError("Linked installation root forbidden")
    install_code(config, root)
    os.chdir(root)
    if role == "watch":
        watcher(config, root, identity)
    else:
        role_guest(config, root, role, identity)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 -- publish bounded stage/type, then re-raise
        # Fixed metadata export carries only the stage/type, never a token/config body.
        try:
            publish(
                "failure",
                {
                    "error_type": type(error).__name__,
                    "at": time.time(),
                    "no_retry": True,
                },
            )
        finally:
            raise
