"""Review and stage a disposable copied root before first boot; never originals."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path
from urllib.request import Request, urlopen

from scripts import maintenance_copy_contract as contract
from scripts import maintenance_copy_network as network

PACKAGES = frozenset(
    {
        "apt",
        "dpkg",
        "cron",
        "anacron",
        "e2fsprogs",
        "util-linux",
        "man-db",
        "logrotate",
        "sysstat",
        "ucf",
        "openssh-server",
        "systemd",
        "udev",
        "rsyslog",
        "procps",
        "kmod",
        "dbus",
        "docker-ce",
        "containerd.io",
        "google-compute-engine",
        "init-system-helpers",
        "initscripts",
        "sysvinit-utils",
        "ifupdown",
        "acpid",
        "unattended-upgrades",
        "needrestart",
        "uuid-runtime",
        "rsync",
        "chrony",
        "ntpsec",
        "google-guest-agent",
        "google-osconfig-agent",
        "google-cloud-ops-agent",
    }
)
BOOT_DIRS = (
    "etc/cron.d",
    "etc/cron.daily",
    "etc/cron.hourly",
    "etc/cron.weekly",
    "etc/cron.monthly",
    "etc/init.d",
)
HOST_KEYS = ("ssh_host_ed25519_key", "ssh_host_ecdsa_key", "ssh_host_rsa_key")
SOURCE_MODULES = frozenset(
    {
        "__init__",
        "cold_host_inventory",
        "cold_host_masks",
        "maintenance_copy_contract",
        "maintenance_copy_application",
        "maintenance_copy_runtime",
        "maintenance_copy_boot",
        "maintenance_copy_network",
        "maintenance_auth_observer",
    }
)


def metadata_value(name):
    if name not in {"name", "id"}:
        raise ValueError("Only own instance identity metadata is readable here")
    with urlopen(
        Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/" + name,
            headers={"Metadata-Flavor": "Google"},
        ),
        timeout=5,
    ) as response:
        return response.read(256).decode()


def publish_value(namespace, key, value):
    if not (
        (namespace == "jarvis-copy" and key == "ready")
        or (namespace == "hostkeys" and key in {"ssh-rsa", "ssh-ed25519", "ecdsa-sha2-nistp256"})
    ):
        raise ValueError("Only own copy readiness/public host keys may be published")
    raw = value.encode()
    if len(raw) > 16384:
        raise ValueError("Guest metadata value exceeds bound")
    request = Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/guest-attributes/"
        + namespace
        + "/"
        + key,
        data=raw,
        method="PUT",
        headers={"Metadata-Flavor": "Google"},
    )
    with urlopen(request, timeout=5) as response:
        response.read(256)


def regular(root: Path, relative: str, maximum=2 * 1024**2) -> bytes:
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("A boot preparation path is a link")
    info = current.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
        raise ValueError("Bounded regular boot file required")
    fd = os.open(current, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) != info.st_size:
        raise ValueError("Boot file changed during review")
    return data


def package_checksums(root: Path) -> dict:
    """Installed-package consistency, not authentication or malware attestation."""
    result = {}
    directory = root / "var/lib/dpkg/info"
    if directory.is_dir() and not directory.is_symlink():
        for package in PACKAGES:
            files = [directory / (package + ".md5sums"), directory / (package + ":amd64.md5sums")]
            for path in files:
                if not path.exists():
                    continue
                for line in regular(root, path.relative_to(root).as_posix()).decode().splitlines():
                    fields = line.split(maxsplit=1)
                    if len(fields) == 2 and re.fullmatch(r"[0-9a-f]{32}", fields[0]):
                        result[fields[1].lstrip("/")] = fields[0]
    status = root / "var/lib/dpkg/status"
    if status.exists():
        for paragraph in regular(root, "var/lib/dpkg/status", 16 * 1024**2).decode().split("\n\n"):
            package = next(
                (
                    s.partition(":")[2].strip()
                    for s in paragraph.splitlines()
                    if s.startswith("Package:")
                ),
                "",
            )
            if package not in PACKAGES:
                continue
            for line in paragraph.splitlines():
                match = re.fullmatch(r" (/[A-Za-z0-9_./+-]+) ([0-9a-f]{32})(?: obsolete)?", line)
                if match:
                    result[match[1].lstrip("/")] = match[2]
    return result


def boot_surface(root: Path) -> dict:
    root = root.resolve(strict=True)
    if root == Path("/"):
        raise ValueError("Boot review requires an inert disposable root")
    for relative in ("etc/rc.local",):
        if (root / relative).exists() or (root / relative).is_symlink():
            raise ValueError("Custom rc.local needs a separate exact review")
    for relative in (
        "etc/systemd/system-generators",
        "usr/local/lib/systemd/system-generators",
        "var/spool/cron/crontabs",
    ):
        path = root / relative
        if path.is_symlink() or path.exists() and (not path.is_dir() or any(path.iterdir())):
            raise ValueError("Unreviewed generator/user-crontab route prevents copy boot")
    expected = package_checksums(root)
    files = []
    if (root / "etc/crontab").exists():
        files.append("etc/crontab")
    for relative in BOOT_DIRS:
        directory = root / relative
        if directory.is_symlink():
            raise ValueError("Boot schedule directory is a link")
        if directory.exists():
            entries = list(directory.iterdir())
            if len(entries) > 128:
                raise ValueError("Boot-surface inventory exceeds budget")
            files += [p.relative_to(root).as_posix() for p in entries if p.name != ".placeholder"]
    checked = {}
    for relative in files:
        raw = regular(root, relative)
        checksum = hashlib.md5(raw, usedforsecurity=False).hexdigest()
        if expected.get(relative) != checksum:
            raise ValueError("An unreviewed or modified scheduled/SysV startup file prevents boot")
        checked[relative] = hashlib.sha256(raw).hexdigest()
    ssh = [root / "etc/ssh/sshd_config"]
    directory = root / "etc/ssh/sshd_config.d"
    if directory.exists():
        if directory.is_symlink() or len(list(directory.iterdir())) > 64:
            raise ValueError("Unsupported SSH configuration directory")
        ssh += list(directory.glob("*.conf"))
    for path in ssh:
        if not path.exists():
            continue
        raw = regular(root, path.relative_to(root).as_posix())
        for line in raw.decode().splitlines():
            fields = line.strip().split()
            if fields and fields[0].lower() == "hostcertificate":
                raise ValueError("Copied SSH host certificate needs separate identity review")
            if (
                fields
                and fields[0].lower() == "hostkey"
                and (
                    len(fields) != 2 or fields[1] not in {"/etc/ssh/" + name for name in HOST_KEYS}
                )
            ):
                raise ValueError(
                    "Custom SSH host-key location prevents safe copy identity rotation"
                )
        checked[path.relative_to(root).as_posix()] = hashlib.sha256(raw).hexdigest()
    return {
        "schema_version": 1,
        "checked_files": checked,
        "custom_boot_routes": 0,
        "installed_package_consistency_only": True,
        "original_changes_authorized": False,
    }


def write_owned(root: Path, relative: str, raw: bytes, mode=0o600) -> dict:
    path = root / relative
    current = root
    for part in Path(relative).parts[:-1]:
        current = current / part
        if current.is_symlink() or current.exists() and not current.is_dir():
            raise ValueError("Copy preparation parent is not a real directory")
        current.mkdir(mode=0o700, exist_ok=True)
    before = {"kind": "absent"}
    if path.exists() or path.is_symlink():
        before = {"kind": "file", "sha256": hashlib.sha256(regular(root, relative)).hexdigest()}
    temporary = path.with_name("." + path.name + ".copy-new")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    return {
        "path_sha256": hashlib.sha256(relative.encode()).hexdigest(),
        "before": before,
        "after_sha256": hashlib.sha256(raw).hexdigest(),
    }


def stage_copy(
    root: Path,
    role: str,
    identity: dict,
    compose_hashes: dict,
    inventory_sha256: str,
    token: str,
    source_files: dict[str, bytes],
    source_hashes: dict[str, str],
) -> dict:
    """Single-use native preparation after the caller proves owned clone/mount IDs."""
    root = root.resolve(strict=True)
    if root == Path("/"):
        raise ValueError("Only an inert positively owned copy may be staged")
    profile = boot_surface(root)
    required = {"scripts/" + name + ".py" for name in SOURCE_MODULES}
    if set(source_files) != set(source_hashes) or set(source_files) != required:
        raise ValueError("Exact bounded source inventory required")
    for path, raw in source_files.items():
        if (
            not re.fullmatch(r"scripts/[a-z_][a-z0-9_]*\.py", path)
            or len(raw) > 512 * 1024
            or hashlib.sha256(raw).hexdigest() != source_hashes[path]
        ):
            raise ValueError("Trusted source inventory/hash mismatch before copy writes")
    prepared = contract.prepare_copy(root, role, identity, compose_hashes, inventory_sha256, token)
    changes = []
    base = root / "opt/jarvis-copy-rehearsal"
    if base.exists() or base.is_symlink():
        raise FileExistsError("Trusted copy payload cannot overwrite an existing directory")
    for path, raw in source_files.items():
        changes.append(write_owned(root, "opt/jarvis-copy-rehearsal/" + path, raw))
    config = {
        "prefix": identity["copy_name"].removesuffix("-" + role),
        "role": role,
        "copy_contract_sha256": prepared["contract_sha256"],
    }
    changes.append(
        write_owned(root, "opt/jarvis-copy-rehearsal/bootstrap.json", json.dumps(config).encode())
    )
    changes.append(
        write_owned(
            root,
            "etc/cloud/cloud-init.disabled",
            b"Disposable rehearsal copy; legacy cloud-init is disabled.\n",
        )
    )
    changes.append(write_owned(root, "etc/hostname", (identity["copy_name"] + "\n").encode()))
    hosts = (
        "127.0.0.1 localhost\n127.0.1.1 "
        + identity["copy_name"]
        + "\n169.254.169.254 metadata.google.internal metadata\n"
        + network.hosts_block()
    )
    changes.append(write_owned(root, "etc/hosts", hosts.encode()))
    changes.append(write_owned(root, "etc/machine-id", b""))
    dbus = root / "var/lib/dbus/machine-id"
    if dbus.is_symlink():
        dbus.unlink()
    elif dbus.exists():
        changes.append(write_owned(root, "var/lib/dbus/machine-id", b""))
    removed = 0
    directory = root / "etc/ssh"
    if directory.is_symlink():
        raise ValueError("SSH identity directory is a link")
    keys = list(directory.glob("ssh_host_*_key*"))
    if len(keys) > 16:
        raise ValueError("Unexpected SSH host-key inventory")
    for path in keys:
        if not re.fullmatch(r"ssh_host_[a-z0-9]+_key(?:\.pub)?", path.name):
            raise ValueError("Unknown SSH host-key path")
        info = path.lstat()
        if (
            path.is_symlink()
            or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > 32768
        ):
            raise ValueError("Unexpected copied SSH host-key file kind")
        path.unlink()
        removed += 1
    result = {
        "offline_contract": prepared,
        "boot_profile_sha256": contract.digest(profile),
        "source_sha256": source_hashes,
        "allowed_file_changes": changes,
        "copied_host_key_files_removed": removed,
        "legacy_cloud_init_disabled": True,
        "configuration_preservation": contract.verify_preservation(
            root, json.loads((root / contract.CONTRACT).read_text())
        ),
        "original_changes_authorized": False,
        "copy_boot_performed": False,
    }
    write_owned(
        root,
        "var/lib/jarvis-copy-rehearsal/staging.json",
        json.dumps(result, sort_keys=True).encode(),
    )
    return result


def observe_auth(prefix, role):
    """Readiness only: no assertion that a copied filesystem is absent."""
    import subprocess

    from scripts import maintenance_auth_observer as observer
    from scripts.maintenance_copy_application import prefix_valid

    prefix_valid(prefix)
    if (
        role not in {"helper", "control", "feed", "notebook"}
        or metadata_value("name") != prefix + "-" + role
    ):
        raise ValueError("Authentication observer is restricted to the new task's named VMs")

    user = observer.get("jarvis-authdiag-username")
    public = observer.get("jarvis-authdiag-publickey").split()
    if (
        not re.fullmatch(r"[a-z_][a-z0-9_.-]{0,100}", user)
        or len(public) < 2
        or public[0] != "ssh-ed25519"
    ):
        raise ValueError("Exact task public identity required")
    config = Path("/etc/ssh/sshd_config.d/99-jarvis-copy-authdiag.conf")
    if config.is_symlink() or config.exists() and config.read_text() != "LogLevel DEBUG3\n":
        raise ValueError("Unexpected existing diagnostic configuration")
    if not config.exists():
        with config.open("x") as stream:
            stream.write("LogLevel DEBUG3\n")
        config.chmod(0o600)
    subprocess.run(["/usr/bin/ssh-keygen", "-A"], check=True, capture_output=True, timeout=15)
    subprocess.run(["/usr/sbin/sshd", "-t"], check=True, capture_output=True, timeout=15)
    subprocess.run(
        ["/usr/bin/systemctl", "restart", "ssh.service"],
        check=True,
        capture_output=True,
        timeout=30,
    )
    for path in Path("/etc/ssh").glob("ssh_host_*_key.pub"):
        fields = path.read_text().split()
        if len(fields) >= 2 and fields[0] in {"ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256"}:
            publish_value("hostkeys", fields[0], fields[1])
    deadline = time.monotonic() + 5400
    while time.monotonic() < deadline:
        settings = observer.config(observer.run(["/usr/sbin/sshd", "-T"]).stdout)
        result = observer.observe(settings, user, public[0], public[1])
        result.update(
            schema_version=1,
            observer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            scope="disposable-copy-task-auth-readiness",
            auth_policy_changed=False,
        )
        observer.publish(result)
        time.sleep(20)


def ready_copy(config: dict):
    """Run only on a new name/ID after a complete inert staging receipt."""
    import subprocess

    prefix, role = config["prefix"], config["role"]
    from scripts.maintenance_copy_application import prefix_valid

    prefix_valid(prefix)
    name = metadata_value("name")
    identity = metadata_value("id")
    if role not in {"control", "feed", "notebook"} or name != prefix + "-" + role:
        raise ValueError("Only a positively named disposable copy can boot this capsule")
    root = Path("/")
    staged = json.loads((root / "var/lib/jarvis-copy-rehearsal/staging.json").read_text())
    complete = json.loads(
        (root / "var/lib/jarvis-copy-rehearsal/offline-complete.json").read_text()
    )
    document = json.loads((root / contract.CONTRACT).read_text())
    if (
        contract.digest(document) != config["copy_contract_sha256"]
        or staged["offline_contract"]["contract_sha256"] != config["copy_contract_sha256"]
        or not Path("/etc/cloud/cloud-init.disabled").is_file()
        or complete.get("contract_sha256") != config["copy_contract_sha256"]
        or complete.get("role") != role
        or complete.get("source_sha256") != staged["source_sha256"]
        or complete.get("original_changes_authorized") is not False
        or role == "control"
        and not re.fullmatch(r"[0-9a-f]{64}", complete.get("postgres_tar_sha256") or "")
    ):
        raise ValueError(
            "Complete owner-bound offline preparation is required before boot readiness"
        )
    for relative, expected in staged["source_sha256"].items():
        path = Path("/opt/jarvis-copy-rehearsal") / relative
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Installed trusted source differs")
    preserved = contract.verify_preservation(root, document)
    for name in (
        "docker.service",
        "docker.socket",
        "containerd.service",
        "jarvis-compose@" + role + ".service",
    ):
        value = subprocess.check_output(
            ["systemctl", "show", name, "--property=ActiveState", "--value"], text=True, timeout=10
        ).strip()
        if value not in {"inactive", "failed"}:
            raise ValueError("A retained application or daemon started during inhibited boot")
    publish_value(
        "jarvis-copy",
        "ready",
        json.dumps(
            {
                "instance_id": identity,
                "role": role,
                "contract_sha256": config["copy_contract_sha256"],
                "offline_receipt_sha256": contract.digest(complete),
                "preservation": preserved,
                "original_changes_authorized": False,
            }
        ),
    )
    observe_auth(prefix, role)


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if os.geteuid() != 0:
        raise ValueError("Root is required only inside the owner-bound disposable task")
    ready_copy(json.loads(args.config.read_text()))


if __name__ == "__main__":
    main()
