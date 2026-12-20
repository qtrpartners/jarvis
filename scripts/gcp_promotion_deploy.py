"""Operate the reviewed production application release through IAP and ctl."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from ctl.release import parse_release_env
from scripts.gcp_promotion import TARGET_IMAGE, require, validate_manifest

PROJECT = "qtr-jarvis-prod"
REGION = "us-central1"
ZONE = "us-central1-a"
ROLES = ("control", "feed", "notebook")
ROOT = Path.cwd()
RUNTIME = ROOT / ".runtime"


def output(args: list[str]) -> str:
    return subprocess.check_output(args, text=True).strip()


def cloud(*args: str) -> list[str]:
    return ["gcloud", *args, f"--project={PROJECT}"]


def ssh(role: str, command: str) -> str:
    return output([str(RUNTIME / "bin/ssh"), f"research-prod-{role}", command])


def ctl(args: list[str], log: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-c", "from ctl.main import main; main()", *args],
        capture_output=True,
        text=True,
    )
    log.write_text(result.stdout + result.stderr)
    require(result.returncode == 0, f"ctl {args[0]} failed; inspect retained {log.name}")
    return result.stdout


def setup_ssh() -> str:
    # gcloud imports an expiring key into this service account's OS Login profile
    # and records each VM's host key. No private key is sent to a host or artifact.
    key = RUNTIME / "production-ssh-key"
    for role in ROLES:
        ready = False
        for _ in range(12):
            result = subprocess.run(
                cloud(
                    "compute",
                    "ssh",
                    f"research-prod-{role}",
                    f"--zone={ZONE}",
                    "--tunnel-through-iap",
                    f"--ssh-key-file={key}",
                    "--ssh-key-expire-after=1h",
                    "--quiet",
                    "--command=true",
                ),
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                ready = True
                break
            if result.returncode == 2:
                break  # Invalid CLI arguments will not improve with a retry.
            time.sleep(5)
        require(
            ready,
            f"Production {role} SSH did not become ready: {result.stderr[-2000:].strip()}",
        )
    profile = json.loads(output(cloud("compute", "os-login", "describe-profile", "--format=json")))
    accounts = profile.get("posixAccounts", [])
    require(bool(accounts), "OS Login did not return a POSIX account")
    username = accounts[0]["username"]
    require(username.replace("_", "").isalnum(), "Unexpected OS Login username")
    instances = json.loads(output(cloud("compute", "instances", "list", "--format=json")))
    selected = {
        x["name"]: x for x in instances if x["name"] in {f"research-prod-{r}" for r in ROLES}
    }
    require(
        len(selected) == 3 and all(x["deletionProtection"] for x in selected.values()),
        "Three protected application VMs are required",
    )
    text = []
    gcloud = shutil.which("gcloud")
    if gcloud is None:
        raise RuntimeError("gcloud is missing")
    for role in ROLES:
        name = f"research-prod-{role}"
        item = selected[name]
        require(
            not any(i.get("accessConfigs") for i in item["networkInterfaces"]),
            "Application VMs must have private IPs only",
        )
        host = f"compute.{item['id']}"
        proxy = shlex.join(
            [
                gcloud,
                "compute",
                "start-iap-tunnel",
                name,
                "%p",
                "--listen-on-stdin",
                f"--project={PROJECT}",
                f"--zone={ZONE}",
                "--verbosity=error",
            ]
        )
        text.append(
            f"Host {name}\n  HostName {host}\n  HostKeyAlias {host}\n  User {username}\n"
            f"  IdentityFile {key}\n  IdentitiesOnly yes\n  CheckHostIP no\n"
            "  StrictHostKeyChecking yes\n"
            f"  UserKnownHostsFile {Path.home()}/.ssh/google_compute_known_hosts\n"
            f"  ProxyCommand {proxy}\n"
        )
    config = RUNTIME / "production-ssh.config"
    config.write_text("\n".join(text))
    config.chmod(0o600)
    binary = RUNTIME / "bin/ssh"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text("#!/bin/sh\nexec /usr/bin/ssh -F " + shlex.quote(str(config)) + ' "$@"\n')
    binary.chmod(0o700)
    os.environ["PATH"] = str(binary.parent) + os.pathsep + os.environ["PATH"]
    return username


def current_releases(filename: str) -> dict:
    releases = {}
    for role in ROLES:
        value = ssh(
            role,
            f"test ! -f /opt/research/{role}/{filename} || cat /opt/research/{role}/{filename}",
        )
        releases[role] = parse_release_env(value) if value else None
    return releases


def deploy(manifest: Path, evidence: Path) -> None:
    m = json.loads(manifest.read_text())
    validate_manifest(m)
    evidence.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    before = json.loads(
        output(
            cloud(
                "compute",
                "instances",
                "describe",
                "research-prod-notebook",
                f"--zone={ZONE}",
                "--format=json",
            )
        )
    )
    require(
        before["status"] == "TERMINATED",
        "Notebook must begin stopped; coordinate an active research session separately",
    )
    (RUNTIME / "production-notebook-started.json").write_text(
        json.dumps({"project": PROJECT, "zone": ZONE})
    )
    subprocess.run(
        cloud(
            "compute", "instances", "start", "research-prod-notebook", f"--zone={ZONE}", "--quiet"
        ),
        check=True,
    )
    username = setup_ssh()
    env = RUNTIME / "production-readonly.env"
    env.write_text("")
    env.chmod(0o600)
    ctl(
        [
            "config",
            "render",
            "--environment",
            "prod",
            "--group",
            m["group"],
            "--terraform-env-file",
            str(env),
        ],
        evidence / "configuration-render.log",
    )
    local = ROOT / ".env"
    local.write_text(f"RP_CONFIG_FILE=.runtime/prod-{m['group']}.env\nSSH_USER={username}\n")
    local.chmod(0o600)
    active = current_releases(".env.tag")
    expected = m["expected_current_digest"]
    if expected is None:
        require(
            all(v is None for v in active.values()),
            "An existing release requires an explicit expected current digest",
        )
    else:
        require(
            all(v is not None and v.digest == expected for v in active.values()),
            "An active role differs from the reviewed expected current digest",
        )
    started = datetime.now(UTC)
    if m["operation"] == "rollback":
        previous = current_releases(".env.previous-tag")
        require(
            all(
                v is not None and v.digest == m["image"]["digest"] and v.tag == m["image"]["tag"]
                for v in previous.values()
            ),
            "Rollback target differs from a role's previous release",
        )
        ctl(["rollback", "all", "--yes"], evidence / "rollback.log")
    else:
        backup = os.environ.get("GCP_PROD_BACKUP_REFERENCE", "")
        require(backup.isdigit(), "A verified pre-migration Cloud SQL backup reference is required")
        ctl(
            ["migrate", "--tag", m["image"]["tag"], "--backup-reference", backup],
            evidence / "migration.log",
        )
        ctl(["deploy", "all", "--tag", m["image"]["tag"]], evidence / "deployment.log")
    raw = ctl(["status", "all"], evidence / "status.log")
    status = json.loads(raw)
    require(
        all(
            r.get("healthy") is True and r.get("release", {}).get("digest") == m["image"]["digest"]
            for r in status["roles"]
        ),
        "All roles must converge on the reviewed digest",
    )
    ctl(["doctor", "all"], evidence / "doctor.log")
    job = json.loads(
        output(
            cloud("run", "jobs", "describe", "research-job", f"--region={REGION}", "--format=json")
        )
    )
    image = job["spec"]["template"]["spec"]["template"]["spec"]["containers"][0]["image"]
    require(
        image.endswith("@" + m["image"]["digest"]) and image.startswith(TARGET_IMAGE + ":"),
        "Permanent batch image differs from the reviewed digest",
    )
    duration = (datetime.now(UTC) - started).total_seconds()
    if m["operation"] == "rollback":
        require(duration <= 900, "Rollback exceeded the 15 minute objective")
    record = {
        "schema_version": 1,
        "result": "pass",
        "operation": m["operation"],
        "actor": os.environ["GITHUB_ACTOR"],
        "workflow_run_id": os.environ["GITHUB_RUN_ID"],
        "workflow_commit": os.environ["GITHUB_SHA"],
        "source_commit": m["source_commit"],
        "digest": m["image"]["digest"],
        "previous_digest": expected,
        "reason": m["reason"],
        "duration_seconds": duration,
        "roles": status["roles"],
        "batch_image": image,
        "configuration_group": m["group"],
        "market_data": False,
        "completed_at": datetime.now(UTC).isoformat(),
    }
    (evidence / "deployment.json").write_text(json.dumps(record, indent=2) + "\n")


def cleanup(evidence: Path) -> None:
    marker = RUNTIME / "production-notebook-started.json"
    if not marker.exists():
        return
    require(
        json.loads(marker.read_text()) == {"project": PROJECT, "zone": ZONE},
        "Invalid notebook cleanup marker",
    )
    binary = RUNTIME / "bin/ssh"
    if binary.exists():
        subprocess.run(
            [
                str(binary),
                "research-prod-notebook",
                "sudo systemctl stop jarvis-compose@notebook.service; sudo sync",
            ],
            check=False,
        )
    subprocess.run(
        cloud(
            "compute", "instances", "stop", "research-prod-notebook", f"--zone={ZONE}", "--quiet"
        ),
        check=True,
    )
    key = RUNTIME / "production-ssh-key.pub"
    if key.exists():
        subprocess.run(
            cloud("compute", "os-login", "ssh-keys", "remove", f"--key-file={key}"), check=True
        )
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "cleanup.json").write_text(
        json.dumps(
            {"status": "passed", "notebook_status": "TERMINATED", "ephemeral_login_key": "removed"}
        )
        + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("deploy", "cleanup"))
    parser.add_argument("--manifest", type=Path, default=Path("promotion-evidence/release.json"))
    parser.add_argument("--evidence-dir", type=Path, default=Path("promotion-evidence"))
    args = parser.parse_args()
    if args.action == "deploy":
        deploy(args.manifest, args.evidence_dir)
    else:
        cleanup(args.evidence_dir)


if __name__ == "__main__":
    main()
