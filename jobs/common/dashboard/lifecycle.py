"""Native release transaction: check privately, clean up, then atomically activate."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from datetime import UTC, datetime

from jobs.common.cloud import fetch_secret
from jobs.common.data_access.contracts import canonical_json
from jobs.common.resources import Admission, cost_labels, resource_class
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry as IndividualRegistry


class CandidateFailure(WorkspaceError):
    def __init__(self, stage, kind="Unavailable"):
        self.stage = stage
        self.kind = kind
        super().__init__("dashboard candidate readiness failed")


class Lifecycle:
    def __init__(self, broker):
        self.broker = broker
        self.config, self.env = broker.config, broker.env
        self.stage = "identity"

    def call(self, statement, values=()):
        with self.broker.registry() as registry:
            row = registry.db.execute(statement, values).fetchone()
            registry.db.commit()
            return row[0] if row else None

    def status(self, actor, app):
        return self.call("SELECT dashboard_manage_status(%s,%s,%s)", (self.config.hub, actor, app))

    def name(self, candidate):
        if not re.fullmatch(r"[0-9a-f]{32}", candidate):
            raise WorkspaceError("invalid dashboard candidate")
        return "jarvis-dashboard-check-" + candidate

    def cleanup(self, candidate):
        from docker.errors import NotFound

        name = self.name(candidate["id"])
        try:
            container = self.broker.client.containers.get(name)
            if (
                container.labels.get("jarvis.dashboard.candidate") != candidate["id"]
                or container.labels.get("jarvis.workspace.hub") != self.config.hub
            ):
                raise WorkspaceError("dashboard candidate ownership differs")
            container.remove(force=True)
            try:
                self.broker.client.containers.get(name)
            except NotFound:
                pass
            else:
                raise WorkspaceError("dashboard candidate cleanup unresolved")
        except NotFound:
            pass
        if candidate.get("attempt_id"):
            ledger = Admission(self.config.admission, self.env)
            try:
                ledger.finish(candidate["attempt_id"], "cancelled")
            finally:
                ledger.close()
        directory = self.config.root / "dashboard-candidates" / candidate["id"]
        if directory.is_symlink():
            raise WorkspaceError("unsafe dashboard candidate bundle")
        if directory.exists():
            shutil.rmtree(directory)
        with IndividualRegistry(self.config, self.env) as registry:
            user, _ = registry.user(candidate["account"], require_live=False)
        # A probe uses the same read-only app identity but never its mutable
        # home. Preserve the bridge while an accepted viewer still uses it.
        try:
            network = self.broker.client.networks.get(self.broker.networks.name(user))
            network.reload()
            if network.attrs.get("Labels") != {
                "jarvis.workspace.hub": user.hub,
                "jarvis.workspace.user": user.username,
            }:
                raise WorkspaceError("dashboard candidate network ownership differs")
            if not network.attrs.get("Containers"):
                self.broker.networks.remove(user)
        except NotFound:
            pass
        with self.broker.registry() as registry:
            retained = registry.db.execute(
                "SELECT EXISTS(SELECT 1 FROM dashboard_app WHERE active_release=%s) "
                "OR EXISTS(SELECT 1 FROM dashboard_session d JOIN workspace_session s "
                "ON s.id=d.session_id WHERE d.release_id=%s AND s.status=ANY(%s))",
                (
                    candidate["release_id"],
                    candidate["release_id"],
                    ["starting", "running", "stopping"],
                ),
            ).fetchone()[0]
        if not retained:
            path = self.broker.source_path(candidate["release_id"])
            if path.is_symlink():
                raise WorkspaceError("unsafe dashboard candidate source cache")
            if path.exists():
                shutil.rmtree(path)

    def probe(self, candidate, release):
        """No stable route, mutable home or controller credential is exposed."""
        from docker.types import LogConfig

        self.stage = "identity"
        with IndividualRegistry(self.config, self.env) as registry:
            user, policy = registry.user(candidate["account"])
            owner, _ = registry.user(candidate["actor"])
        if hashlib.sha256(user.model_dump_json().encode()).hexdigest() != release.data_bindings.get(
            user.username
        ):
            raise WorkspaceError("dashboard candidate data identity changed")
        self.stage = "image"
        self.broker.image(policy)
        endpoints = {(endpoint.hostname, endpoint.port) for endpoint in policy.egress}
        if any(
            (source.host, source.port) not in endpoints
            for source in [
                *user.analysis.data.sources.values(),
                user.analysis.audit,
                user.analysis.governance.authority,
            ]
        ):
            raise WorkspaceError("dashboard candidate endpoint denied")
        self.stage = "source"
        source = self.broker.source(candidate["release_id"], release)
        self.stage = "network"
        network, hosts = self.broker.networks.ensure(user, policy)
        labels = cost_labels(
            policy.resource,
            {
                "RP_ENV": policy.environment,
                "RP_COST_PROJECT": policy.project,
                "RP_COST_OWNER": owner.analysis.principal,
            },
        )
        self.stage = "admission"
        ledger = Admission(self.config.admission, self.env)
        attempt = None
        try:
            attempt = ledger.acquire(policy.resource, labels)
            candidate["attempt_id"] = attempt
            self.call("SELECT dashboard_candidate_attempt(%s,%s)", (candidate["id"], attempt))
        except Exception:
            if attempt:
                ledger.finish(attempt, "failed")
            raise
        finally:
            ledger.close()
        self.stage = "bundle"
        directory = self.config.root / "dashboard-candidates" / candidate["id"]
        directory.parent.mkdir(mode=0o700, exist_ok=True)
        if directory.parent.is_symlink():
            raise WorkspaceError("unsafe dashboard candidate root")
        directory.mkdir(mode=0o755)
        directory.chmod(0o755)
        environment = {
            "RP_ENV": policy.environment,
            "RP_CLOUD": policy.profile.cloud,
            "RP_ANALYSIS_MODE": "governed",
            "RP_ANALYSIS_CONFIG": user.analysis.model_dump_json(),
            "RP_DASHBOARD_MANAGED": "1",
            "PYTHONHASHSEED": str(release.manifest.request.seed),
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
        }
        for key, reference in user.secret_refs.items():
            environment[key] = (
                json.loads(self.env.get("RP_WORKSPACE_TEST_SECRETS", "{}"))[reference]
                if self.config.secret_provider == "test"
                else fetch_secret(self.config.secret_provider, reference, self.env)
            )
        credentials = directory / "environment.json"
        fd = os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical_json(environment))
        claims = {
            "uid": user.uid,
            "username": user.username,
            "kind": "dashboard",
            "session_id": candidate["id"],
            "profile": policy.profile.model_dump(mode="json"),
            "deadline": candidate["deadline"],
        }
        descriptor = directory / "dashboard.json"
        descriptor.write_bytes(
            canonical_json(
                {
                    "candidate": candidate["id"],
                    "account": user.username,
                    "claims": claims,
                    "binding": {
                        "app": release.app,
                        "viewer": candidate["actor"],
                        "release": candidate["release_id"],
                        "version": candidate["expected_version"] + 1,
                    },
                    "release": release.model_dump(mode="json"),
                }
            )
        )
        descriptor.chmod(0o444)
        if ca := self.env.get("RP_WORKSPACE_DATABASE_CA_FILE"):
            from pathlib import Path

            if not Path(ca).is_absolute() or Path(ca).is_symlink():
                raise WorkspaceError("dashboard candidate CA path denied")
            shutil.copyfile(ca, directory / "ca.pem")
            (directory / "ca.pem").chmod(0o444)
        shape = resource_class(policy.resource)
        self.stage = "container"
        container = self.broker.client.containers.create(
            policy.image,
            ["-m", "jobs.common.dashboard.probe"],
            entrypoint="python",
            name=self.name(candidate["id"]),
            init=True,
            user="0:0",
            working_dir="/app",
            labels=labels
            | {
                "jarvis.dashboard.candidate": candidate["id"],
                "jarvis.workspace.hub": self.config.hub,
            },
            network=network.name,
            extra_hosts=hosts,
            read_only=True,
            cap_drop=["ALL"],
            cap_add=["SETUID", "SETGID", "KILL"],
            security_opt=["no-new-privileges:true"],
            nano_cpus=shape["cpu"] * 1_000_000_000,
            mem_limit=shape["memory_gib"] * 1024**3,
            memswap_limit=shape["memory_gib"] * 1024**3,
            pids_limit=policy.pids,
            log_config=LogConfig(
                type="local", config={"max-size": "64k", "max-file": "1", "compress": "false"}
            ),
            volumes={
                str(directory): {"bind": "/run/workspace", "mode": "ro"},
                str(source): {"bind": "/run/dashboard-source", "mode": "ro"},
            },
            tmpfs={
                "/tmp": "rw,nosuid,nodev,size=134217728,mode=1777",
                "/scratch": "rw,nosuid,nodev,size="
                + str(policy.scratch_bytes)
                + f",uid={user.uid},gid={user.uid}",
                "/home/workspace": f"rw,nosuid,nodev,size=16777216,uid={user.uid},gid={user.uid}",
            },
        )
        container.start()
        self.stage = "probe"
        while True:
            if self.call("SELECT dashboard_candidate_live(%s)", (candidate["id"],)) is not True:
                raise WorkspaceError("dashboard candidate expired or revoked")
            container.reload()
            if not container.attrs["State"]["Running"]:
                if container.attrs["State"]["ExitCode"] != 0:
                    raw = container.logs(stdout=False, stderr=True, tail=1)
                    try:
                        payload = json.loads(raw) if len(raw) <= 256 else {}
                        stage = payload.get("stage")
                        kind = payload.get("kind", "Unavailable")
                    except (ValueError, KeyError, TypeError):
                        stage, kind = None, "Unavailable"
                    if stage not in {
                        "watchdog",
                        "authority",
                        "authentication",
                        "notebook",
                        "query",
                        "result",
                    }:
                        stage = "candidate_unavailable"
                    if kind not in {
                        "PermissionError",
                        "FileNotFoundError",
                        "ResearchError",
                        "WorkspaceError",
                        "ValueError",
                        "TypeError",
                        "KeyError",
                        "AttributeError",
                        "NameError",
                        "OperationalError",
                        "InsufficientPrivilege",
                        "TimeoutError",
                    }:
                        kind = "Unavailable"
                    raise CandidateFailure(stage, kind)
                raw = container.logs(stdout=True, stderr=False, tail=1)
                if len(raw) > 1024:
                    raise WorkspaceError("dashboard candidate reply exceeds its bound")
                result = json.loads(raw)
                if (
                    set(result) != {"candidate", "authenticated", "metrics_sha256"}
                    or result["candidate"] != candidate["id"]
                ):
                    raise WorkspaceError("dashboard candidate reply differs")
                return result
            time.sleep(0.25)

    def publish(self, actor, app, review, expected_version, request_id):
        candidate = self.call(
            "SELECT dashboard_candidate_start(%s,%s,%s,%s,%s,%s)",
            (self.config.hub, actor, app, review, expected_version, request_id),
        )
        if candidate["state"] in {"committed", "ready"}:
            return {
                "state": "committed",
                "version": self.call(
                    "SELECT dashboard_activate(%s,%s,%s,%s,%s,%s)",
                    (self.config.hub, actor, app, review, expected_version, request_id),
                ),
                "request": request_id,
            }
        if candidate["state"] != "checking" or not candidate["created"]:
            # A repeated in-flight request inspects its durable state; it never
            # starts a second container or refunds/reuses an admission charge.
            return {"state": candidate["state"], "request": request_id}
        try:
            with self.broker.registry() as registry:
                release = registry.release(candidate["release_id"])
            result = self.probe(candidate, release)
            self.stage = "cleanup"
            self.cleanup(candidate)
            self.stage = "attestation"
            self.call(
                "SELECT dashboard_candidate_finish(%s,%s,%s)",
                (request_id, result["metrics_sha256"], result["authenticated"]),
            )
            self.stage = "activation"
            version = self.call(
                "SELECT dashboard_activate(%s,%s,%s,%s,%s,%s)",
                (self.config.hub, actor, app, review, expected_version, request_id),
            )
            return {"state": "committed", "version": version, "request": request_id}
        except Exception as error:
            # Cleanup must succeed before marking a failed operation terminal.
            # Otherwise its inspectable native lease remains for reconciliation.
            self.cleanup(candidate)
            code = error.stage if isinstance(error, CandidateFailure) else self.stage
            kind = error.kind if isinstance(error, CandidateFailure) else type(error).__name__
            if kind not in {
                "ResourceError",
                "WorkspaceError",
                "StateError",
                "APIError",
                "ImageNotFound",
                "PermissionError",
                "FileNotFoundError",
                "ResearchError",
                "ValueError",
                "TypeError",
                "KeyError",
                "AttributeError",
                "NameError",
                "OperationalError",
                "InsufficientPrivilege",
                "TimeoutError",
                "UndefinedFunction",
                "UniqueViolation",
            }:
                kind = "Unavailable"
            self.call("SELECT dashboard_candidate_fail(%s,%s)", (request_id, code))
            raise WorkspaceError(
                f"dashboard candidate failed ({code}/{kind}); previous release retained"
            ) from None

    def unpublish(self, actor, app, expected_version, request_id):
        version = self.call(
            "SELECT dashboard_unpublish(%s,%s,%s,%s,%s)",
            (self.config.hub, actor, app, expected_version, request_id),
        )
        deadline = time.monotonic() + 30
        while True:
            self.broker.reconcile()
            with self.broker.registry() as registry:
                pending = registry.db.execute(
                    "SELECT count(*) FROM workspace_session s "
                    "JOIN dashboard_viewer v ON v.account=s.username "
                    "JOIN dashboard_app a ON a.id=v.app_id "
                    "WHERE a.hub=%s AND a.id=%s AND s.status=ANY(%s)",
                    (self.config.hub, app, ["starting", "running", "stopping"]),
                ).fetchone()[0]
            if not pending:
                return {"state": "unpublished", "version": version, "request": request_id}
            if time.monotonic() >= deadline:
                raise WorkspaceError("dashboard is unpublished; viewer cleanup is pending")
            time.sleep(0.05)

    def reconcile(self):
        with self.broker.registry() as registry:
            rows = registry.db.execute(
                "SELECT to_jsonb(c),dashboard_candidate_live(c.id) FROM dashboard_candidate c "
                "WHERE hub=%s AND state IN ('checking','ready')",
                (self.config.hub,),
            ).fetchall()
        for candidate, live in rows:
            if candidate["state"] == "ready":
                # A crashed controller cannot leave a ready operation valid forever.
                live = datetime.fromisoformat(candidate["ready_until"]) > datetime.now(UTC)
            if not live or candidate["cancel_requested"]:
                self.cleanup(candidate)
                self.call("SELECT dashboard_candidate_fail(%s)", (candidate["id"],))
