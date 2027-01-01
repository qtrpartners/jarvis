"""Single-user development lifecycle using the local Docker runtime boundary."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import time
from contextlib import contextmanager

from ctl.host_platform import container_path, container_user
from ctl.startup.context import Settings, StartupError, Target, home, private_directory
from jobs.common.private_files import secure_file
from jobs.common.resources import resource_class


class Local:
    def __init__(self, settings: Settings, target: Target):
        self.settings, self.target = settings, target
        identity = hashlib.sha256((settings.owner + target.key).encode()).hexdigest()[:24]
        self.name = "jarvis-work-" + identity
        self.workspace = home() / "workspaces" / target.project / target.environment
        try:
            container_path(self.workspace)
        except ValueError:
            raise StartupError(
                "unsafe_mount",
                "The local saved-work path cannot be mounted safely.",
                "Choose a dedicated JARVIS_HOME without commas or newlines.",
            ) from None

    @contextmanager
    def lifecycle_lock(self):
        # Serialize starts/stops across projects for this local user. This is
        # local development admission, not a shared/cloud governance authority.
        root = home()
        private_directory(root)
        path = root / "local-lifecycle.sqlite3"
        if path.is_symlink():
            raise ValueError("linked lifecycle lock")
        path.touch(mode=0o600, exist_ok=True)
        secure_file(path)
        connection = sqlite3.connect(path, timeout=20)
        try:
            try:
                connection.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                raise StartupError(
                    "workspace_busy",
                    "Another local lifecycle operation is in progress.",
                    "Retry ctl start; the same owned workspace will be reconciled.",
                ) from None
            yield
        finally:
            connection.rollback()
            connection.close()

    def run(self, args: list[str], *, missing: bool = False, timeout: int = 45):
        try:
            result = subprocess.run(
                ["docker", *args], capture_output=True, text=True, timeout=timeout, check=False
            )
        except FileNotFoundError:
            raise StartupError(
                "docker_missing",
                "Docker is not installed.",
                "Install the supported Docker runtime, then run ctl start --doctor.",
            ) from None
        except (OSError, subprocess.TimeoutExpired):
            raise StartupError(
                "docker_unavailable",
                "The local Docker request did not complete.",
                "Start Docker and run ctl start --doctor; saved files are retained.",
            ) from None
        if result.returncode and not missing:
            raise StartupError(
                "docker_failed",
                "The local Docker operation failed.",
                "Run ctl start --doctor; check Docker access and capacity.",
            )
        return result

    def object(self, kind: str, name: str):
        result = self.run([kind, "inspect", "--format", "{{json .}}", name], missing=True)
        if result.returncode:
            return None
        try:
            value = json.loads(result.stdout)
            if not isinstance(value, dict):
                raise ValueError
            return value
        except (ValueError, TypeError):
            raise StartupError(
                "invalid_runtime",
                "Docker returned invalid runtime metadata.",
                "Check the supported Docker installation.",
            ) from None

    def prerequisites(self):
        endpoint = os.environ.get("DOCKER_HOST")
        if not endpoint or os.environ.get("DOCKER_CONTEXT"):
            result = self.run(["context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"])
            try:
                endpoint = json.loads(result.stdout)
            except ValueError:
                endpoint = None
        if not isinstance(endpoint, str) or not endpoint.startswith(("unix://", "npipe://")):
            raise StartupError(
                "remote_docker_denied",
                "Local mode requires a local Docker daemon.",
                "Select a local Docker context, or use a configured --remote target.",
            )
        result = self.run(["info", "--format", "{{json .}}"], missing=True)
        if result.returncode:
            raise StartupError(
                "docker_stopped",
                "Cannot connect to the local Docker daemon.",
                "Start Docker and check your local Docker context/access.",
            )
        try:
            info = json.loads(result.stdout)
        except ValueError:
            info = {}
        if info.get("OSType") != "linux":
            raise StartupError(
                "wrong_runtime",
                "Jarvis needs Linux containers.",
                "Switch Docker to Linux-container mode.",
            )
        architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(
            info.get("Architecture"), info.get("Architecture")
        )
        assert self.target.identity is not None
        if architecture != self.target.identity.architecture:
            raise StartupError(
                "wrong_architecture",
                "The approved image targets another architecture.",
                "Import the approved target bundle for this Docker architecture.",
            )
        if container_user().split(":")[0] == "0":
            raise StartupError(
                "root_terminal_denied",
                "Local startup requires an ordinary user.",
                "Run Jarvis from your normal user account.",
            )

    def image(self, *, pull: bool):
        value = self.object("image", self.target.image)
        if value is None and pull and "@" in self.target.image:
            self.run(["pull", self.target.image], timeout=300)
            value = self.object("image", self.target.image)
        if value is None:
            raise StartupError(
                "image_missing",
                "The configured immutable image is unavailable.",
                "Run ctl start --no-attach to pull the registry digest; check registry access."
                if "@" in self.target.image
                else "Restore the approved image ID or import its reviewed registry-digest target.",
            )
        assert self.target.identity is not None
        digest_matches = (
            self.target.image in value.get("RepoDigests", [])
            if "@" in self.target.image
            else self.target.image == value.get("Id")
        )
        if not digest_matches or value.get("Architecture") != self.target.identity.architecture:
            raise StartupError(
                "image_mismatch",
                "The cached image does not match the selected target.",
                "Restore the approved immutable image; do not substitute a tag.",
            )
        return value

    def owned(self, *, compatible: bool = True):
        value = self.object("container", self.name)
        if value is None:
            return None
        labels = value.get("Config", {}).get("Labels", {})
        expected = {
            "jarvis.start.owner": self.settings.owner,
            "jarvis.start.context": self.target.key,
        }
        if any(labels.get(k) != v for k, v in expected.items()):
            raise StartupError(
                "workspace_not_owned",
                "The workspace name belongs to another context.",
                "Ask the local runtime owner to resolve the name conflict.",
            )
        if not compatible:
            return value
        if labels.get("jarvis.start.target") != self.target.fingerprint:
            raise StartupError(
                "workspace_incompatible",
                "The retained container uses another target configuration.",
                "Run ctl stop for this context, then start again; saved files remain.",
            )
        if value.get("Config", {}).get("Image") != self.target.image:
            raise StartupError(
                "workspace_incompatible",
                "The retained container has another image.",
                "Run ctl stop for this context, then restore the reviewed target.",
            )
        try:
            float(labels["jarvis.start.deadline"])
        except (KeyError, TypeError, ValueError):
            raise StartupError(
                "workspace_incompatible",
                "The retained workspace lease is invalid.",
                "Run ctl stop for this context before starting again.",
            ) from None
        return value

    def ensure(self):
        with self.lifecycle_lock():
            return self.ensure_locked()

    def ensure_locked(self):
        self.prerequisites()
        image = self.image(pull=True)
        value = self.owned()
        reused = value is not None
        if value is not None:
            deadline = float(value["Config"]["Labels"]["jarvis.start.deadline"])
            if deadline <= time.time() or value.get("State", {}).get("Status") in {
                "exited",
                "dead",
            }:
                if value.get("State", {}).get("Running"):
                    self.run(["stop", "--time", "10", value["Id"]])
                self.run(["rm", value["Id"]])
                value, reused = None, False
        if value is None:
            active = self.run(
                [
                    "ps",
                    "--all",
                    "--filter",
                    "label=jarvis.start.owner=" + self.settings.owner,
                    "--format",
                    "{{.ID}}",
                ]
            )
            if len(active.stdout.splitlines()) >= resource_class("small")["concurrency"]:
                raise StartupError(
                    "capacity_unavailable",
                    "The local workspace count limit is reached.",
                    "Use ctl stop for a previous project before starting another workspace.",
                )
            # Verify the actual baked profile before allowing the image to own work.
            result = self.run(
                [
                    "run",
                    "--rm",
                    "--pull",
                    "never",
                    "--network",
                    "none",
                    "--read-only",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--pids-limit",
                    "32",
                    "--memory",
                    "128m",
                    "--user",
                    "65534",
                    "--entrypoint",
                    "cat",
                    self.target.image,
                    "/app/runtime-profile.json",
                ],
                timeout=120,
            )
            try:
                assert self.target.identity is not None
                if json.loads(result.stdout) != self.target.identity.model_dump(mode="json"):
                    raise ValueError
            except (ValueError, TypeError):
                raise StartupError(
                    "profile_mismatch",
                    "The image differs from the reviewed runtime profile.",
                    "Import the matching image/profile bundle.",
                ) from None
            private_directory(self.workspace)
            uid, gid = container_user().split(":")
            shape = resource_class("small")
            deadline = time.time() + self.target.ttl_seconds
            args = [
                "create",
                "--name",
                self.name,
                "--pull",
                "never",
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--pids-limit",
                "128",
                "--cpus",
                str(shape["cpu"]),
                "--memory",
                f"{shape['memory_gib']}g",
                "--memory-swap",
                f"{shape['memory_gib']}g",
                "--user",
                container_user(),
                "--workdir",
                "/data/notebooks",
                "--tmpfs",
                "/tmp:rw,nosuid,nodev,size=134217728",
                "--tmpfs",
                f"/home/app:rw,uid={uid},gid={gid},size=134217728",
                "--mount",
                f"type=bind,source={self.workspace},target=/data/notebooks",
                "--env",
                "HOME=/home/app",
                "--env",
                "USER=jarvis_local",
                "--env",
                "LOGNAME=jarvis_local",
                "--env",
                f"PS1=jarvis {self.target.project}/dev $ ",
                "--env",
                "RP_ENV=dev",
                "--env",
                "RP_CLOUD=local",
                "--env",
                "RP_LOCAL_ROOT=/data/notebooks/.artifacts",
            ]
            # Validate the host mount syntax even on Windows before mutation.
            container_path(self.workspace)
            labels = {
                "jarvis.start.owner": self.settings.owner,
                "jarvis.start.context": self.target.key,
                "jarvis.start.target": self.target.fingerprint,
                "jarvis.start.deadline": str(deadline),
            }
            for key, item in labels.items():
                args += ["--label", f"{key}={item}"]
            args += [
                "--entrypoint",
                "python",
                self.target.image,
                "-c",
                "import time; time.sleep(min("
                + str(self.target.ttl_seconds)
                + ", max(0, "
                + repr(deadline)
                + " - time.time())))",
            ]
            created = self.run(args, missing=True)
            value = (
                self.owned()
            )  # A concurrent creator must have exactly the same ownership/context.
            if value is None:
                raise StartupError(
                    "creation_unresolved",
                    "Workspace creation did not resolve.",
                    "Retry ctl start; it reconciles the same owned container name.",
                )
            reused = created.returncode != 0
        if not value.get("State", {}).get("Running"):
            self.run(["start", value["Id"]])
        observed = self.owned()
        if observed is None or not observed.get("State", {}).get("Running"):
            raise StartupError(
                "workspace_not_ready",
                "The workspace is not running.",
                "Run ctl start --doctor and retry; saved files remain.",
            )
        if observed.get("Image") != image.get("Id"):
            raise StartupError(
                "image_mismatch",
                "The workspace image bytes changed unexpectedly.",
                "Run ctl stop and restore the approved image.",
            )
        return {
            "actor": "local-user-mapping:" + container_user(),
            "workspace": self.name,
            "state": "ready",
            "reused": reused,
            "saved_files": str(self.workspace),
        }

    def stop(self):
        with self.lifecycle_lock():
            return self.stop_locked()

    def stop_locked(self):
        self.prerequisites()
        value = self.owned(compatible=False)
        if value is not None:
            if value.get("State", {}).get("Running"):
                self.run(["stop", "--time", "10", value["Id"]])
            self.run(["rm", value["Id"]])
        return {"workspace": self.name, "state": "stopped", "saved_files": str(self.workspace)}

    def attach(self) -> int:
        value = self.owned()
        if value is None or not value.get("State", {}).get("Running"):
            raise StartupError(
                "workspace_not_ready",
                "The workspace is no longer running.",
                "Retry ctl start to reconcile this context.",
            )
        try:
            result = subprocess.run(
                [
                    "docker",
                    "exec",
                    "-it",
                    "--workdir",
                    "/data/notebooks",
                    value["Id"],
                    "bash",
                    "--noprofile",
                    "--norc",
                ],
                check=False,
            )
            return result.returncode if result.returncode >= 0 else 128 - result.returncode
        except KeyboardInterrupt:
            return 130
        except OSError:
            raise StartupError(
                "attach_unavailable",
                "The terminal could not attach.",
                "Retry ctl start; the workspace and saved files are retained.",
            ) from None
