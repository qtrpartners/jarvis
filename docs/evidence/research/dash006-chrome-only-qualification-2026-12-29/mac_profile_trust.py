"""Normal Chrome CA trust confined to a new task-owned profile and three origins."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import sqlite3
import ssl
import stat
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

CA_SHA = "907943bfcc7c8c1e82f7618c57643b14ff09ac9ecebebfb8a20c5b290a60185a"


def varint(value):
    output = bytearray()
    while value >= 128:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)
    return bytes(output)


def trust_metadata(hosts):
    if len(hosts) != 3 or len(set(hosts)) != 3:
        raise ValueError("ExpectedThreeApprovedOrigins")
    encoded = b""
    for host in sorted(hosts):
        if not re.fullmatch(r"[a-z0-9.-]+", host) or not (
            host == "dash005.jarvis.internal"
            or host.endswith(".dash005.jarvis.internal")
        ):
            raise ValueError("ForeignCertificateConstraint")
        data = host.encode("ascii")
        encoded += b"\x0a" + varint(len(data)) + data
    # CertificateMetadata.trust.trust_type=TRUSTED(3); DNS constraints only.
    return b"\x0a\x02\x08\x03\x12" + varint(len(encoded)) + encoded


def install_ca(profile, ca, hosts):
    if not profile.is_dir() or profile.is_symlink():
        raise ValueError("UnsafeTaskProfile")
    database = profile / "Default/ServerCertificate"
    if not database.is_file() or database.is_symlink():
        raise ValueError("MissingTaskCertificateDatabase")
    der = ssl.PEM_cert_to_DER_cert(ca.read_text())
    if hashlib.sha256(der).hexdigest() != CA_SHA:
        raise ValueError("WrongTaskCA")
    with sqlite3.connect(database) as db:
        if [row[1] for row in db.execute("PRAGMA table_info(certificates)")] != [
            "sha256hash_hex",
            "der_cert",
            "trust_settings",
        ]:
            raise ValueError("UnexpectedCertificateSchema")
        meta = dict(db.execute("SELECT key,value FROM meta"))
        if int(meta["version"]) != 1 or int(meta["last_compatible_version"]) != 1:
            raise ValueError("UnexpectedCertificateVersion")
        if db.execute("SELECT count(*) FROM certificates").fetchone()[0] != 0:
            raise ValueError("ProfileCertificateStoreNotEmpty")
        db.execute(
            "INSERT INTO certificates(sha256hash_hex,der_cert,trust_settings) VALUES(?,?,?)",
            (CA_SHA, der, trust_metadata(hosts)),
        )
        db.commit()


async def prepare(directory, binary, proxy):
    if (
        directory.is_symlink()
        or directory.parent.parent.resolve()
        != (Path(__file__).parent / "runs").resolve()
        or not re.fullmatch(
            r"candidate-qualification-macos-[0-9a-f]{32}", directory.parent.name
        )
    ):
        raise ValueError("UnsafeNativeDirectory")
    config = json.loads((directory / "client-config.json").read_text())
    from browser_probe import validate

    validate(config, directory / "task-ca.pem")
    if config["case"] != "macos-arm64-chrome" or directory.name != config["case"]:
        raise ValueError("WrongNativeChromeCase")
    profile = directory / "chrome-profile"
    if profile.exists() or profile.is_symlink():
        raise ValueError("TaskProfileAlreadyExists")
    home = directory / "home"
    try:
        home.mkdir(mode=0o700)
    except FileExistsError:
        pass
    home_state = home.lstat()
    if (
        not stat.S_ISDIR(home_state.st_mode)
        or home_state.st_uid != os.getuid()
        or stat.S_IMODE(home_state.st_mode) != 0o700
    ):
        raise ValueError("UnsafeTaskHome")
    options = {
        "executable_path": str(binary),
        "headless": True,
        "chromium_sandbox": True,
        "ignore_https_errors": False,
        "proxy": {"server": proxy},
        "env": {**os.environ, "HOME": str(home)},
    }
    async with async_playwright() as runtime:
        context = await runtime.chromium.launch_persistent_context(
            str(profile), **options
        )
        try:
            page = await context.new_page()
            await page.goto("chrome://certificate-manager/", timeout=15000)
            await page.wait_for_timeout(1500)
        finally:
            await context.close()
    hosts = {
        urlsplit(origin).hostname
        for origin in [config["base_url"], *config["origins"].values()]
    }
    install_ca(profile, directory / "task-ca.pem", hosts)
    return {
        "profile_only_task_CA_installed": True,
        "normal_certificate_validation": True,
        "approved_DNS_constraints": len(hosts),
        "global_trust_changed": False,
        "chromium_sandbox": True,
    }


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--proxy", required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(prepare(args.directory, args.binary, args.proxy))))


if __name__ == "__main__":
    main()
