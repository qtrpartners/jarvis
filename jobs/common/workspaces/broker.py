"""Trusted controller lifecycle: native identity, admission, private mounts and checkpoints."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from contextlib import suppress
from pathlib import Path

from jobs.common.cloud import fetch_secret
from jobs.common.data_access.contracts import canonical_json
from jobs.common.resources import Admission, cost_labels, resource_class
from jobs.common.workspaces import archive
from jobs.common.workspaces.models import HubConfig, WorkspaceError
from jobs.common.workspaces.network import Networks
from jobs.common.workspaces.storage import Homes
from jobs.common.workspaces.store import Registry, policy_hash


class Broker:
    def __init__(self, config: HubConfig, env: dict[str, str], client=None):
        from docker.client import DockerClient

        self.config, self.env = config, env
        self.client = client or DockerClient(base_url="unix:///var/run/docker.sock", timeout=30)
        self.homes = Homes(config.root)
        self.networks = Networks(self.client, config)

    def registry(self):
        return Registry(self.config, self.env)

    def cost_owner(self, user):
        return user.analysis.principal

    def identity(self, username):
        with self.registry() as registry:
            return registry.user(username)

    def allowed(self, username):
        try:
            user, _ = self.identity(username)
            return user.issuer == self.config.auth_issuer
        except Exception:
            return False

    def subject(self, subject):
        with self.registry() as registry:
            row = registry.db.execute(
                "SELECT username FROM workspace_user WHERE hub=%s AND issuer=%s AND subject=%s",
                (self.config.hub, self.config.auth_issuer, subject),
            ).fetchone()
            registry.db.commit()
            if row:
                user, _ = registry.user(row[0])
                if (user.subject, user.issuer) == (subject, self.config.auth_issuer):
                    return row[0]
        raise WorkspaceError("unregistered authentication subject")

    def image(self, policy):
        image = self.client.images.get(policy.image)
        if "@" in policy.image and policy.image not in image.attrs.get("RepoDigests", []):
            raise WorkspaceError("runtime digest is not present on the controller")
        if "@" not in policy.image and image.id != policy.image:
            raise WorkspaceError("runtime image identity mismatch")
        raw = self.client.containers.run(
            policy.image,
            ["/app/runtime-profile.json"],
            entrypoint="cat",
            network_mode="none",
            user="65534",
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit="128m",
            pids_limit=32,
            remove=True,
            labels={"jarvis.workspace.hub": policy.hub, "jarvis.workspace.probe": "profile"},
        )
        if json.loads(raw) != policy.profile.model_dump(mode="json"):
            raise WorkspaceError("runtime differs from the owner-approved profile")

    def prepare(self, username):
        user, policy = self.identity(username)
        with self.registry() as registry:
            session = registry.claim(username)
        attempt = None
        try:
            # A policy assignment and admission share the native project lock.
            # Reload after claiming, so no pre-admission policy can become stale.
            user, policy = self.identity(username)
            self.image(policy)
            endpoints = {(e.hostname, e.port) for e in policy.egress}
            sources = [
                *user.analysis.data.sources.values(),
                user.analysis.audit,
                user.analysis.governance.authority,
            ]
            if any((s.host, s.port) not in endpoints for s in sources):
                raise WorkspaceError("database endpoint is not approved for workspace egress")
            labels = cost_labels(
                policy.resource,
                {
                    "RP_ENV": policy.environment,
                    "RP_COST_PROJECT": policy.project,
                    "RP_COST_OWNER": self.cost_owner(user),
                },
            )
            with_admission = Admission(self.config.admission, self.env)
            try:
                attempt = with_admission.acquire(policy.resource, labels)
            finally:
                with_admission.close()
            with self.registry() as registry:
                registry.update(session["id"], attempt=attempt)
            home, fresh = self.homes.ensure(user, policy.home_bytes)
            with self.registry() as registry:
                latest = registry.latest(username)
                if fresh and latest:
                    body = registry.payload(username, latest["id"])
                    restored = archive.restore(body, username, home, user.uid)
                    registry.event(
                        username,
                        username,
                        "restore",
                        session["id"],
                        hashlib.sha256(body).hexdigest(),
                    )
                    registry.db.commit()
                    if not restored and archive.decode(body, username):
                        raise WorkspaceError("workspace restore mismatch")
            network, hosts = self.networks.ensure(user, policy)
            directory = self.config.root / "sessions" / session["id"]
            directory.mkdir(mode=0o755, parents=True, exist_ok=False)
            directory.chmod(0o755)
            claims = {
                "schema_version": 1,
                "username": username,
                "uid": user.uid,
                "session_id": session["id"],
                "deadline": session["deadline"].isoformat(),
                "ttl_seconds": policy.ttl_seconds,
                "idle_seconds": policy.idle_seconds,
                "profile": policy.profile.model_dump(mode="json"),
            }
            environment = {
                "RP_ENV": policy.environment,
                "RP_CLOUD": policy.profile.cloud,
                "RP_ANALYSIS_MODE": "governed",
                "RP_ANALYSIS_CONFIG": user.analysis.model_dump_json(),
                "RP_RESOURCE_CLASS": policy.resource,
                "RP_COST_PROJECT": policy.project,
                "RP_COST_OWNER": user.analysis.principal,
                "PYTHONHASHSEED": "17",
                "OMP_NUM_THREADS": str(resource_class(policy.resource)["cpu"]),
                "OPENBLAS_NUM_THREADS": str(resource_class(policy.resource)["cpu"]),
            }
            for key, reference in user.secret_refs.items():
                if self.config.secret_provider == "test":
                    environment[key] = json.loads(self.env.get("RP_WORKSPACE_TEST_SECRETS", "{}"))[
                        reference
                    ]
                else:
                    environment[key] = fetch_secret(
                        self.config.secret_provider, reference, self.env
                    )
            for name, value in [("claims.json", claims), ("environment.json", environment)]:
                path = directory / name
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(canonical_json(value))
            projection = {
                "schema_version": 1,
                "uid": user.uid,
                "environment": policy.environment,
                "project": policy.project,
                "principal": user.analysis.principal,
                "provider": self.config.secret_provider,
                "expires_at": session["deadline"].isoformat(),
                "sources": [
                    hashlib.sha256(s.model_dump_json().encode()).hexdigest() for s in sources
                ],
                "credentials": {
                    key: {
                        "reference": reference,
                        "sha256": hashlib.sha256(environment[key].encode()).hexdigest(),
                    }
                    for key, reference in user.secret_refs.items()
                },
            }
            (directory / "projection.json").write_bytes(canonical_json(projection))
            (directory / "projection.json").chmod(0o444)
            ca = self.env.get("RP_WORKSPACE_DATABASE_CA_FILE")
            if ca:
                path = Path(ca)
                if not path.is_absolute() or path.is_symlink():
                    raise WorkspaceError("database CA path is unsafe")
                shutil.copyfile(path, directory / "ca.pem")
                (directory / "ca.pem").chmod(0o644)
            return {
                "user": user,
                "policy": policy,
                "session": session,
                "home": home,
                "bundle": directory,
                "network": network.name,
                "hosts": hosts,
                "attempt": attempt,
                "labels": labels,
                "last_checkpoint": time.monotonic(),
            }
        except Exception:
            # Keep an interrupted preparation live for reconciliation. A
            # terminal marker must also prove admission cleanup completed.
            with self.registry() as registry:
                registry.update(session["id"], status="stopping")
            self.clear_bundle(session["id"])
            self.cleanup_resources(session)
            # No container is admitted from failed preparation. Preserve any network
            # still in use and the protected home, while removing projected secrets.
            with suppress(Exception):
                self.networks.remove(user)
            if attempt:
                ledger = Admission(self.config.admission, self.env)
                try:
                    ledger.finish(attempt, "failed")
                finally:
                    ledger.close()
            with self.registry() as registry:
                registry.update(session["id"], status="failed")
            raise

    def checkpoint(self, username, session_id):
        # A filesystem freeze must finish before stop can pause that container.
        # Freezing a cgroup with tasks waiting on a frozen filesystem can stall
        # the runtime. Share the native lock with finish across controllers.
        from psycopg import errors, sql

        with self.registry() as registry:
            # A periodic checkpoint may already own this lock. Join it within
            # the registry's five-second lock timeout and the caller's original
            # deadline, then recheck the current session before touching files.
            try:
                registry.db.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    ("workspace_finish/" + self.config.hub + "/" + session_id,),
                )
            except errors.LockNotAvailable:
                raise WorkspaceError("workspace checkpoint is busy") from None
            row = registry.db.execute(
                sql.SQL("SELECT username,status FROM {} WHERE id=%s AND hub=%s").format(
                    sql.Identifier(self.session_table)
                ),
                (session_id, self.config.hub),
            ).fetchone()
            if row != (username, "running"):
                raise WorkspaceError("workspace checkpoint session is not running")
            return self._checkpoint_owned(username, session_id)

    def _checkpoint_owned(self, username, session_id):
        user, policy = self.identity(username)
        with self.homes.frozen(user, policy.home_bytes) as path:
            body = archive.capture(path, username, session_id, policy_hash(policy))
        with self.registry() as registry:
            return registry.checkpoint(username, session_id, body)

    def running(self, prepared, container_id):
        container = self.client.containers.get(container_id)
        container.reload()
        cfg = container.attrs
        shape = resource_class(prepared["policy"].resource)
        host = cfg["HostConfig"]
        expected_cpu = int(shape["cpu"] * 100000)
        if (
            cfg["Config"]["User"] != "0:0"
            or not host.get("ReadonlyRootfs")
            or host.get("Privileged")
            or host.get("Memory") != shape["memory_gib"] * 1024**3
            or host.get("MemorySwap") != host.get("Memory")
            or host.get("PidsLimit") != prepared["policy"].pids
            or host.get("CpuQuota") != expected_cpu
            or host.get("CpuPeriod") != 100000
            or "ALL" not in host.get("CapDrop", [])
            or {x.removeprefix("CAP_") for x in host.get("CapAdd", [])}
            != {"SETUID", "SETGID", "KILL"}
            or not any(x.startswith("no-new-privileges") for x in host.get("SecurityOpt", []))
            or host.get("PortBindings")
            or host.get("RestartPolicy", {}).get("Name") not in {"", "no"}
        ):
            container.remove(force=True)
            raise WorkspaceError("native workspace isolation differs from policy")
        mounts = {x["Destination"]: x for x in cfg["Mounts"]}
        expected_mounts = {
            "/home/workspace": (str(prepared["home"]), True),
            "/run/workspace": (str(prepared["bundle"]), False),
        } | self.additional_mounts(prepared)
        if set(mounts).union(host.get("Tmpfs", {})) != set(expected_mounts) | {"/tmp", "/scratch"}:
            container.remove(force=True)
            raise WorkspaceError("unexpected workspace mount")
        if any(
            mounts[target]["Source"] != source or bool(mounts[target]["RW"]) != writable
            for target, (source, writable) in expected_mounts.items()
        ):
            container.remove(force=True)
            raise WorkspaceError("workspace storage boundary differs from policy")
        with self.registry() as registry:
            registry.update(prepared["session"]["id"], status="running", container=container_id)
        return cfg

    def additional_mounts(self, prepared):
        """Only specialized trusted brokers may add exact immutable mounts."""
        return {}

    session_table = "workspace_session"

    def finish(self, session: dict, reason="stopped", *, checkpoint=True):
        from psycopg import sql

        # Nonblocking native lock serializes Hub stop/revocation/reconciliation
        # across threads and controllers without holding row locks during I/O.
        with self.registry() as registry:
            locked = registry.db.execute(
                "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))",
                ("workspace_finish/" + self.config.hub + "/" + session["id"],),
            ).fetchone()[0]
            if not locked:
                return False
            cursor = registry.db.execute(
                sql.SQL("SELECT * FROM {} WHERE id=%s AND hub=%s").format(
                    sql.Identifier(self.session_table)
                ),
                (session["id"], self.config.hub),
            )
            row = cursor.fetchone()
            if row is None:
                raise WorkspaceError("workspace cleanup target is outside the native registry")
            actual = dict(zip((c.name for c in cursor.description), row, strict=True))
            if actual["status"] not in {"starting", "running", "stopping"}:
                # Terminal state proves every owned resource and lease was
                # reconciled. A stale snapshot must not repeat destructive I/O.
                return True
            self._finish_owned(actual, reason, checkpoint=checkpoint)
            # Commit terminal state only after ledger, projected credentials and
            # specialized ephemeral resources are reconciled.
            registry.update(actual["id"], status=reason)
            return True

    def _finish_owned(self, session: dict, reason="stopped", *, checkpoint=True):
        from docker.errors import NotFound

        if checkpoint and session.get("container_id"):
            try:
                container = self.client.containers.get(session["container_id"])
                container.reload()
                if container.attrs["State"]["Running"] and not container.attrs["State"].get(
                    "Paused"
                ):
                    container.pause()
            except NotFound:
                pass
        # Best effort checkpoint failure never erases the persistent home or refunds a charge.
        if checkpoint and self.allowed(session["username"]):
            try:
                self._checkpoint_owned(session["username"], session["id"])
            except Exception:
                with self.registry() as registry:
                    registry.event(
                        session["username"], session["username"], "checkpoint_failed", session["id"]
                    )
                    registry.db.commit()
        with self.registry() as registry:
            registry.update(session["id"], status="stopping")
        if session.get("container_id"):
            self.remove_container(session["container_id"])
        self.cleanup_resources(session)
        with self.registry() as registry:
            registry.event(session["username"], session["username"], reason, session["id"])
            registry.db.commit()
        self.clear_bundle(session["id"])
        if session.get("attempt_id"):
            ledger = Admission(self.config.admission, self.env)
            try:
                ledger.finish(
                    session["attempt_id"],
                    reason if reason in {"idle", "ttl", "failed"} else "cancelled",
                )
            finally:
                ledger.close()

    def cleanup_resources(self, session):
        """Specialized ephemeral resources must disappear before lease release."""

    def remove_container(self, identifier):
        """Confirm absence, including bounded convergence with another remover."""
        from docker.errors import APIError, NotFound

        deadline = time.monotonic() + 5
        while True:
            try:
                container = self.client.containers.get(identifier)
            except NotFound:
                return
            try:
                container.remove(force=True)
            except NotFound:
                return
            except APIError as error:
                explanation = str(error.explanation).lower()
                if error.status_code != 409 or not (
                    "removal" in explanation and "in progress" in explanation
                ):
                    raise WorkspaceError("workspace stop is unresolved") from None
            try:
                self.client.containers.get(identifier)
            except NotFound:
                return
            if time.monotonic() >= deadline:
                raise WorkspaceError("workspace stop is unresolved")
            time.sleep(0.05)

    def clear_bundle(self, session_id):
        directory = self.config.root / "sessions" / session_id
        if directory.exists():
            for name in ("environment.json", "claims.json", "ca.pem", "projection.json"):
                path = directory / name
                if path.is_file() and not path.is_symlink():
                    path.unlink()
            directory.rmdir()

    def owns_running_container(self, container):
        return container.labels.get("jarvis.workspace.kind") == "server" and not (
            self.config.dashboards and container.labels.get("jarvis.workspace.dashboard") == "true"
        )

    def reconcile(self):
        try:
            with self.registry() as registry:
                sessions = registry.sessions()
                now = registry.db.execute("SELECT clock_timestamp()").fetchone()[0]
                registry.db.commit()
            for session in sessions:
                if session["status"] == "stopping":
                    # Interrupted cleanup is retried immediately, including
                    # preparations that never created a container. The native
                    # finish lock skips an already active cleanup safely.
                    self.finish(session, "failed", checkpoint=False)
                    continue
                if not self.allowed(session["username"]):
                    self.finish(session, "revoked", checkpoint=False)
                    continue
                if now >= session["deadline"]:
                    self.finish(session, "ttl")
                    continue
                identifier = session["container_id"]
                if not identifier:
                    if (now - session["created_at"]).total_seconds() > 90:
                        self.finish(session, "failed", checkpoint=False)
                    continue
                from docker.errors import NotFound

                try:
                    container = self.client.containers.get(identifier)
                    container.reload()
                except NotFound:
                    self.finish(session, "failed", checkpoint=False)
                    continue
                if not container.attrs["State"]["Running"]:
                    code = container.attrs["State"]["ExitCode"]
                    self.finish(
                        session, {0: "stopped", 124: "ttl", 125: "idle"}.get(code, "failed")
                    )
                    continue
                try:
                    user, policy = self.identity(session["username"])
                except WorkspaceError:
                    # Revocation can occur after allowed() and the Docker read.
                    # A fresh denial belongs to this session. Authority failure
                    # still reaches the global fail-closed path if finish cannot
                    # open the controller registry.
                    if not self.allowed(session["username"]):
                        self.finish(session, "revoked", checkpoint=False)
                        continue
                    raise
                try:
                    self.homes.inspect(user, policy.home_bytes)
                except WorkspaceError:
                    self.finish(session, "failed", checkpoint=False)
                    continue
                with self.registry() as registry:
                    last = registry.db.execute(
                        (
                            "SELECT created_at FROM workspace_checkpoint WHERE session_"
                            "id=%s ORDER BY created_at DESC LIMIT 1"
                        ),
                        (session["id"],),
                    ).fetchone()
                    registry.db.commit()
                if last is None or (now - last[0]).total_seconds() >= policy.checkpoint_seconds:
                    try:
                        self.checkpoint(user.username, session["id"])
                    except WorkspaceError:
                        with self.registry() as registry:
                            registry.event(
                                user.username, user.username, "checkpoint_failed", session["id"]
                            )
                            registry.db.commit()
        except Exception as error:
            # Independent in-container watchdog also enforces the original absolute deadline.
            for container in self.client.containers.list(
                filters={"label": "jarvis.workspace.hub=" + self.config.hub}
            ):
                if self.owns_running_container(container):
                    # Its list snapshot can already be undergoing removal.
                    # One unresolved stop must not skip the remaining viewers.
                    with suppress(Exception):
                        self.remove_container(container.id)
            raise WorkspaceError(
                "workspace reconciliation failed closed (" + type(error).__name__ + ")"
            ) from None
