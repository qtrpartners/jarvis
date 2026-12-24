"""Shared, stdlib-only Compose selection for controller and baked Linux hosts."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROLES = ("control", "feed", "notebook")


def marimo_enabled(env: dict[str, str]) -> bool:
    value = env.get("RP_NOTEBOOK_MARIMO_ENABLED", "false")
    if value not in {"true", "false"}:
        raise ValueError("RP_NOTEBOOK_MARIMO_ENABLED must be true or false")
    return value == "true"


def compose_files(
    role: str, env: dict[str, str], directory: Path, *, systemd: bool = False
) -> list[Path]:
    if role not in ROLES:
        raise ValueError("unknown Compose role")
    enabled = role == "notebook" and marimo_enabled(env)
    storage = role == "notebook" and bool(env.get("NOTEBOOKS_HOST_PATH"))
    if role == "notebook":
        if env.get("RP_NOTEBOOK_STORAGE_MODE") in {"gcp-pd", "aws-efs"} and not storage:
            raise ValueError("declared notebook storage requires its verified mount path")
        if enabled and env.get("RP_ENV") in {"stage", "prod"} and not storage:
            raise ValueError("staged Marimo requires verified durable notebook storage")
        if enabled and not env.get("RP_MARIMO_TOKEN_SECRET_ID"):
            raise ValueError("enabled Marimo requires RP_MARIMO_TOKEN_SECRET_ID")
    names = [f"{role}.yml"]
    if enabled:
        names.append("notebook.marimo.yml")
    if env.get("RP_CLOUD") == "aws":
        names.append(f"{role}.aws.yml")
        if enabled:
            names.append("notebook.marimo.aws.yml")
    if storage:
        names.append("notebook.storage.yml")
        if enabled:
            names.append("notebook.marimo.storage.yml")
    if systemd:
        names.append(f"{role}.systemd.yml")
        if enabled:
            names.append("notebook.marimo.systemd.yml")
    return [directory / name for name in names]


def read_environment(path: Path) -> dict[str, str]:
    result = {}
    for raw in path.read_text().splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        key, separator, value = raw.partition("=")
        if not separator or not re.fullmatch(r"[A-Z_][A-Z_0-9]*", key) or key in result:
            raise ValueError("invalid or duplicate service environment key")
        result[key] = value
    return result


def verify_storage(env: dict[str, str]) -> None:
    path = env.get("NOTEBOOKS_HOST_PATH")
    if not path:
        return
    if not path.startswith("/") or path in {"/", "/home", "/tmp"}:
        raise ValueError("notebook storage must be a dedicated absolute mount")
    subprocess.run(["mountpoint", "-q", "--", path], check=True, timeout=10)
    mode = env.get("RP_NOTEBOOK_STORAGE_MODE")
    if mode == "gcp-pd":
        subprocess.run(
            ["/usr/local/sbin/jarvis-notebook-storage", "verify", path], check=True, timeout=20
        )
    elif mode == "aws-efs":
        filesystem = env.get("RP_NOTEBOOK_STORAGE_ID", "")
        access_point = env.get("RP_NOTEBOOK_STORAGE_ACCESS_POINT_ID", "")
        if not re.fullmatch(r"fs-[0-9a-f]{8,40}", filesystem) or not re.fullmatch(
            r"fsap-[0-9a-f]{8,40}", access_point
        ):
            raise ValueError("invalid EFS notebook storage identity")
        subprocess.run(
            ["findmnt", "-n", "-t", "nfs4", "--target", path],
            check=True,
            timeout=10,
            stdout=subprocess.DEVNULL,
        )
        for line in Path("/etc/fstab").read_text().splitlines():
            fields = line.split()
            if len(fields) < 4 or line.lstrip().startswith("#"):
                continue
            target = fields[1].replace(r"\040", " ").replace(r"\011", "\t")
            if (
                fields[0] == filesystem + ":/"
                and target == path
                and fields[2] == "efs"
                and {"tls", "iam", "accesspoint=" + access_point} <= set(fields[3].split(","))
            ):
                return
        raise ValueError("EFS mount does not match its accepted TLS/IAM/access-point declaration")
    else:
        raise ValueError("unsupported notebook storage mode")


def health(command: list[str], env: dict[str, str], process_env: dict[str, str]) -> dict:
    output = subprocess.run(
        command + ["config", "--services"],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
        env=process_env,
    ).stdout
    names = [name for name in output.splitlines() if name and name != "migration"]
    services = []
    for name in names:
        ids = subprocess.run(
            command + ["ps", "--all", "-q", name],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
            env=process_env,
        ).stdout.splitlines()
        entry = {"name": name, "healthy": False, "state": "missing", "health": "none"}
        if len(ids) == 1:
            (item,) = json.loads(
                subprocess.run(
                    ["docker", "inspect", ids[0]],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=20,
                    env=process_env,
                ).stdout
            )
            state = item["State"]
            entry["state"] = state["Status"]
            entry["health"] = state.get("Health", {}).get("Status", "none")
            entry["healthy"] = state["Status"] == "running" and (
                entry["health"] == "healthy" or (name != "marimo" and entry["health"] == "none")
            )
            if env.get("IMAGE"):
                expected = (
                    env["IMAGE"]
                    + ":"
                    + env.get("IMAGE_TAG", "")
                    + env.get("IMAGE_DIGEST_SUFFIX", "")
                )
                entry["image"] = item.get("Config", {}).get("Image", "")
                entry["healthy"] = bool(entry["healthy"] and entry["image"] == expected)
        services.append(entry)
    return {
        "schema_version": 1,
        "healthy": bool(services) and all(item["healthy"] for item in services),
        "services": services,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("files", "exec", "health"))
    parser.add_argument("--role", choices=ROLES, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--tag", type=Path)
    parser.add_argument("--systemd", action="store_true")
    parser.add_argument("--project-name")
    arguments = sys.argv[1:]
    split = arguments.index("--") if "--" in arguments else len(arguments)
    args = parser.parse_args(arguments[:split])
    remainder = arguments[split + 1 :]
    try:
        env = read_environment(args.runtime)
        files = compose_files(args.role, env, args.directory, systemd=args.systemd)
        if args.action == "files":
            print("\n".join(str(path) for path in files))
            return
        if args.tag is None or not all(path.is_file() for path in files):
            raise ValueError("missing selected Compose or release file")
        release = read_environment(args.tag)
        process_env = {
            key: value
            for key, value in os.environ.items()
            if key not in env
            and key not in release
            and key not in {"COMPOSE_FILE", "COMPOSE_PROFILES"}
        }
        command = ["docker", "compose"]
        if args.project_name:
            command += ["--project-name", args.project_name]
        command += ["--env-file", str(args.runtime), "--env-file", str(args.tag)]
        for path in files:
            command += ["-f", str(path)]
        if args.action == "health":
            if args.role == "notebook":
                verify_storage(env)
            result = health(command, env | release, process_env)
            result["role"] = args.role
            print(json.dumps(result))
            raise SystemExit(0 if result["healthy"] else 1)
        if not remainder or remainder[0] not in {
            "config",
            "pull",
            "up",
            "down",
            "logs",
            "exec",
            "ps",
            "run",
        }:
            raise ValueError("unsupported Compose operation")
        if args.role == "notebook" and "marimo" in remainder and not marimo_enabled(env):
            raise ValueError("Marimo service is disabled")
        if args.role == "notebook" and remainder[0] in {"up", "exec", "run"}:
            verify_storage(env)
        raise SystemExit(subprocess.run(command + remainder, env=process_env).returncode)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("compose_configuration_or_operation_failed", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
