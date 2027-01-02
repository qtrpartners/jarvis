"""Fresh helper only; prefetch fixtures before copied disks can be attached."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import qualified_bootstrap as base


def main(config_path, *, root_base=Path("/opt/jarvis-forward"), system_root=Path("/")):
    os.umask(0o077)
    c = json.loads(Path(config_path).read_text())
    prefix = c["prefix"]
    if base.metadata("instance/name") != prefix + "-helper":
        raise ValueError("Fresh positively named helper required")
    root = root_base / prefix
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    base.install_code(c, root)
    own = json.loads(base.metadata("instance/disks/?recursive=true"))
    if isinstance(own, dict):
        own = list(own.values())
    if not isinstance(own, list) or len(own) != 1 or own[0].get("index") != 0:
        raise ValueError("Copied disks cannot precede prefetch/inhibition")
    sys.path.insert(0, str(root))
    from scripts.maintenance_copy_application import (
        daemon_image_store_policy,
        require_config_id_store,
    )

    # Install before dpkg: its post-install hook may start the clean helper daemon.
    # Never overwrite an existing policy or change a copied/original daemon root.
    for relative in ("etc", "etc/docker"):
        directory = system_root / relative
        if directory.is_symlink():
            raise ValueError("Real clean-helper daemon configuration directory required")
        directory.mkdir(mode=0o755, parents=True, exist_ok=True)
    with (system_root / "etc/docker/daemon.json").open("x") as stream:
        json.dump(daemon_image_store_policy(), stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    packages = root / "packages"
    packages.mkdir(mode=0o700)
    for p in c["docker_packages"]:
        base.download_package(p, packages / (p["name"] + ".deb"))
    base.command(["apt-get", "update"], timeout=300)
    base.command(
        [
            "apt-get",
            "install",
            "-y",
            "--no-install-recommends",
            "ca-certificates",
            "curl",
            "iptables",
            "nftables",
            "libltdl7",
        ],
        timeout=300,
    )
    base.command(
        [
            "dpkg",
            "-i",
            *[str(packages / (p["name"] + ".deb")) for p in c["docker_packages"]],
        ],
        timeout=180,
    )
    base.command(["systemctl", "start", "docker.service"], timeout=30)
    require_config_id_store(
        json.loads(
            subprocess.check_output(
                ["docker", "info", "--format", "{{json .}}"], text=True, timeout=30
            )
        )
    )
    image = c["postgres_reference"]
    if image != (
        "docker.io/library/postgres@sha256:"
        "73e58c1416f6a41db12def341b6ae0b2da6f279e7a8474c866ea7f81c5634986"
    ):
        raise ValueError("Frozen PostgreSQL16 fixture required")
    base.command(["docker", "pull", "--quiet", image], timeout=180)
    actual = json.loads(
        subprocess.check_output(["docker", "image", "inspect", image], text=True, timeout=30)
    )
    if len(actual) != 1 or actual[0]["Id"] != c["postgres_image_id"]:
        raise ValueError("PostgreSQL config digest differs")
    fixtures = root / "fixtures"
    fixtures.mkdir(mode=0o700)
    archive = fixtures / "postgres.tar"
    base.command(["docker", "save", "--output", str(archive), c["postgres_image_id"]], timeout=120)
    if archive.is_symlink() or not 0 < archive.stat().st_size <= 1024**3:
        raise ValueError("Bounded immutable fixture archive required")
    sha = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024**2), b""):
            sha.update(block)
    receipt = {
        "postgres_tar_sha256": sha.hexdigest(),
        "bytes": archive.stat().st_size,
        "postgres_image_id": actual[0]["Id"],
        "no_copies_attached_at_prefetch": True,
    }
    (root / "postgres-archive.json").write_text(json.dumps(receipt))
    base.command(
        ["systemctl", "stop", "docker.service", "docker.socket", "containerd.service"],
        timeout=60,
    )
    base.command(
        ["systemctl", "mask", "docker.service", "docker.socket", "containerd.service"],
        timeout=30,
    )
    own = json.loads(base.metadata("instance/disks/?recursive=true"))
    if isinstance(own, dict):
        own = list(own.values())
    if not isinstance(own, list) or len(own) != 1 or own[0].get("index") != 0:
        raise ValueError("Copied disks cannot precede prefetch/inhibition")
    base.publish(
        "ready",
        {
            "instance_id": base.metadata("instance/id"),
            "role": "helper",
            "prefetch": receipt,
            "daemons_masked": True,
            "production_changes": False,
        },
    )
    sys.path.insert(0, str(root))
    from scripts.maintenance_copy_boot import observe_auth

    observe_auth(prefix, "helper")


if __name__ == "__main__":
    main(sys.argv[1])
