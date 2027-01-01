"""Offline native Docker29 check of the rehearsal's strict config-ID contract.

Requires two already cached, immutable public images. Creates one bounded local
Docker-in-Docker container with no network, host mounts or published ports. It
never calls a cloud API, pulls an image, or changes another daemon's policy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import time
import uuid
from pathlib import Path

from scripts.maintenance_copy_application import (
    PG_IMAGE,
    daemon_image_store_policy,
    require_config_id_store,
)

DAEMON = (
    "docker.io/library/docker@sha256:"
    "2e5afaf0dca61bfd7da2939d4d446772b9fdcd2f9da0d18a4613d4a454dfb30c"
)
FIXTURE = (
    "docker.io/library/postgres@sha256:"
    "73e58c1416f6a41db12def341b6ae0b2da6f279e7a8474c866ea7f81c5634986"
)


def run(args, *, timeout=30):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError("Native command failed: " + result.stderr[-3000:])
    if len(result.stdout) > 2 * 1024**2:
        raise ValueError("Bounded native response required")
    return result.stdout


def qualify(root: Path):
    os.umask(0o077)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)

    def save(name, value):
        with (root / name).open("x") as stream:
            json.dump(value, stream, indent=2)
            stream.write("\n")

    # No implicit image pull is permitted, including during create.
    daemon = json.loads(run(["docker", "image", "inspect", "--platform", "linux/amd64", DAEMON]))[0]
    fixture = json.loads(run(["docker", "image", "inspect", "--platform", "linux/amd64", FIXTURE]))[
        0
    ]
    if daemon.get("Architecture") != "amd64" or fixture.get("Architecture") != "amd64":
        raise ValueError("Exact amd64 native fixture required")
    name = "jarvis-local-image-store-" + uuid.uuid4().hex[:8]
    policy = root / "daemon.json"
    policy.write_text(json.dumps(daemon_image_store_policy(), sort_keys=True))
    save(
        "intent.json",
        {
            "name": name,
            "daemon": DAEMON,
            "fixture": FIXTURE,
            "network": "none",
            "host_mounts": 0,
            "published_ports": 0,
            "cloud_calls": 0,
            "policy_sha256": hashlib.sha256(policy.read_bytes()).hexdigest(),
        },
    )
    cid = run(
        [
            "docker",
            "create",
            "--pull=never",
            "--platform=linux/amd64",
            "--name",
            name,
            "--label",
            "jarvis.qualification=image-store",
            "--privileged",
            "--network=none",
            "--cpus=2",
            "--memory=2g",
            "--pids-limit=512",
            "--restart=no",
            "-e",
            "DOCKER_TLS_CERTDIR=",
            DAEMON,
            "--config-file=/run/jarvis-daemon.json",
        ]
    ).strip()
    if not re.fullmatch(r"[0-9a-f]{64}", cid):
        raise ValueError("Exact owned local container ID required")
    initial = json.loads(run(["docker", "inspect", cid]))[0]
    if (
        initial["Id"] != cid
        or initial["Name"] != "/" + name
        or initial["Config"]["Image"] not in {DAEMON, DAEMON.replace("docker.io/library/", "")}
    ):
        raise ValueError("Exact immutable daemon creation binding required")
    actual_image = initial["Image"]
    save("container.json", {"id": cid, "name": name, "image": actual_image, "reference": DAEMON})
    try:
        run(["docker", "cp", str(policy), cid + ":/run/jarvis-daemon.json"])
        run(["docker", "start", cid])
        end = time.monotonic() + 90
        while True:
            result = subprocess.run(
                ["docker", "exec", cid, "docker", "info", "--format", "{{json .}}"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if not result.returncode:
                info = json.loads(result.stdout)
                break
            if time.monotonic() >= end:
                raise TimeoutError("Owned nested daemon readiness exhausted")
            time.sleep(2)
        require_config_id_store(info)
        version = json.loads(
            run(["docker", "exec", cid, "docker", "version", "--format", "{{json .Server}}"])
        )["Version"]
        if version != "29.10.2":
            raise ValueError("Pinned helper-equivalent Docker version required")
        save(
            "daemon-readback.json",
            {
                key: info[key]
                for key in ["Driver", "DriverStatus", "DockerRootDir", "ServerVersion"]
            },
        )
        with (
            (root / "save.err").open("x") as save_err,
            (root / "load.out").open("x") as load_out,
            (root / "load.err").open("x") as load_err,
        ):
            producer = subprocess.Popen(
                ["docker", "image", "save", "--platform", "linux/amd64", FIXTURE],
                stdout=subprocess.PIPE,
                stderr=save_err,
                start_new_session=True,
            )
            consumer = subprocess.Popen(
                ["docker", "exec", "-i", cid, "docker", "image", "load"],
                stdin=producer.stdout,
                stdout=load_out,
                stderr=load_err,
                start_new_session=True,
            )
            producer.stdout.close()
            try:
                code = consumer.wait(timeout=180)
                source_code = producer.wait(timeout=15)
                if code or source_code:
                    raise RuntimeError("Exact public fixture transfer failed")
            finally:
                for process in [producer, consumer]:
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=10)
        measured = json.loads(run(["docker", "exec", cid, "docker", "image", "inspect", PG_IMAGE]))[
            0
        ]
        if measured["Id"] != PG_IMAGE or measured["RootFS"] != fixture["RootFS"]:
            raise ValueError("Exact config-ID/layer closure required")
        run(
            [
                "docker",
                "exec",
                cid,
                "docker",
                "image",
                "save",
                "--output",
                "/run/postgres.tar",
                PG_IMAGE,
            ],
            timeout=120,
        )
        size = int(run(["docker", "exec", cid, "stat", "-c", "%s", "/run/postgres.tar"]).strip())
        if not 0 < size <= 1024**3:
            raise ValueError("Bounded helper-equivalent archive required")
        archive_sha = run(["docker", "exec", cid, "sha256sum", "/run/postgres.tar"]).split()[0]
        result = {
            "docker_version": version,
            "outer_containerd_fixture_Id": fixture["Id"],
            "strict_expected_config_Id": PG_IMAGE,
            "classic_fixture_Id": measured["Id"],
            "rootfs_layers_match": True,
            "archive_bytes": size,
            "archive_sha256": archive_sha,
            "cloud_calls": 0,
            "application_containers_started": 0,
            "original_resources_changed": False,
            "host_mounts": 0,
            "network": "none",
            "whole_cloud_rehearsal_qualified": False,
        }
        save("NATIVE-RESULT.json", result)
        return result
    finally:
        value = json.loads(run(["docker", "inspect", cid]))[0]
        if (
            value["Id"] != cid
            or value["Name"] != "/" + name
            or value["Image"] != actual_image
            or value["Config"]["Labels"].get("jarvis.qualification") != "image-store"
        ):
            raise ValueError("Local cleanup ownership drift; no broad cleanup allowed")
        run(["docker", "rm", "--force", "--volumes", cid])
        probe = subprocess.run(
            ["docker", "inspect", "--type", "container", cid],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if not probe.returncode or ("no such container: " + cid) not in probe.stderr.lower():
            raise RuntimeError("Owned local container absence not confirmed")
        save(
            "CLEANUP.json",
            {
                "owned_container_absent": True,
                "anonymous_volumes_removed_with_owned_container": True,
                "other_containers_untouched": True,
            },
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    root = parser.parse_args().evidence
    result = qualify(root)
    with (root / "QUALIFIED.json").open("x") as stream:
        json.dump(
            {
                "native_image_store_qualified": True,
                "cloud_rehearsal_qualified": False,
                "native_result_sha256": hashlib.sha256(
                    (root / "NATIVE-RESULT.json").read_bytes()
                ).hexdigest(),
                "cleanup_sha256": hashlib.sha256((root / "CLEANUP.json").read_bytes()).hexdigest(),
            },
            stream,
            indent=2,
        )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
