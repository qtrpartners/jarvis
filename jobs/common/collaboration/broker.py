"""Dedicated edit-only servers reuse the qualified private Linux boundaries."""

from __future__ import annotations

import os
from contextlib import nullcontext, suppress

import httpx

from jobs.common.collaboration.models import notebook
from jobs.common.collaboration.store import CollaborationRegistry
from jobs.common.data_access.contracts import canonical_json
from jobs.common.resources import Admission, cost_labels
from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry as RegistryForOwner


class CollaborationBroker(Broker):
    def registry(self):
        return CollaborationRegistry(self.config, self.env)

    def individual_allowed(self, username, *, registry=None):
        try:
            context = (
                RegistryForOwner(self.config, self.env)
                if registry is None
                else nullcontext(registry)
            )
            with context as current:
                user, _ = RegistryForOwner.user(current, username)
                return user.issuer == self.config.auth_issuer
        except Exception:
            return False

    def prepare(self, username):
        with self.registry() as registry:
            session = registry.claim(username)
        attempt = None
        doc = None
        try:
            doc, policy = self.identity(username)
            self.image(policy)
            # Bill the approved real owner, never a document-supplied label.
            with RegistryForOwner(self.config, self.env) as registry:
                owner, _ = registry.user(doc.owner)
            labels = cost_labels(
                policy.resource,
                {
                    "RP_ENV": policy.environment,
                    "RP_COST_PROJECT": policy.project,
                    "RP_COST_OWNER": owner.analysis.principal,
                },
            )
            ledger = Admission(self.config.admission, self.env)
            try:
                attempt = ledger.acquire(policy.resource, labels)
            finally:
                ledger.close()
            with self.registry() as registry:
                registry.update(session["id"], attempt=attempt)
            home, _ = self.homes.ensure(doc, policy.home_bytes)
            self.initialize_generation(doc, home)
            network, hosts = self.networks.ensure(doc, policy.model_copy(update={"egress": ()}))
            directory = self.config.root / "sessions" / session["id"]
            directory.mkdir(mode=0o755, parents=True, exist_ok=False)
            directory.chmod(0o755)
            claims = {
                "schema_version": 1,
                "kind": "collaboration",
                "username": username,
                "uid": doc.uid,
                "session_id": session["id"],
                "deadline": session["deadline"].isoformat(),
                "ttl_seconds": policy.ttl_seconds,
                "idle_seconds": policy.idle_seconds,
                "profile": policy.profile.model_dump(mode="json"),
            }
            environment = {
                "RP_COLLABORATION_ID": doc.id,
                "RP_COLLABORATION_EPOCH": str(doc.epoch),
                "RP_COLLABORATION_FILENAME": doc.filename,
                "PYTHONHASHSEED": "17",
                "RP_ANALYSIS_MODE": "governed",
            }
            for name, value in (("claims.json", claims), ("environment.json", environment)):
                with os.fdopen(
                    os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as stream:
                    stream.write(canonical_json(value))
            return {
                "user": doc,
                "policy": policy,
                "session": session,
                "home": home,
                "bundle": directory,
                "network": network.name,
                "hosts": hosts,
                "attempt": attempt,
                "labels": labels,
            }
        except Exception:
            self.clear_bundle(session["id"])
            if doc is not None:
                with suppress(Exception):
                    self.networks.remove(doc)
            with self.registry() as registry:
                registry.update(session["id"], status="failed")
            if attempt:
                ledger = Admission(self.config.admission, self.env)
                try:
                    ledger.finish(attempt, "failed")
                finally:
                    ledger.close()
            raise

    def allowed(self, username):
        try:
            self.identity(username)
            return True
        except Exception:
            return False

    def initialize_generation(self, doc, home, body=None):
        generation = home / "generations" / str(doc.epoch)
        source = generation / "source" / doc.filename
        if any(
            path.is_symlink()
            for path in (
                home,
                home / "generations",
                generation,
                generation / "source",
                generation / "state",
                source,
            )
        ):
            raise WorkspaceError("unsafe collaboration generation")
        if source.exists():
            if body is not None:
                if notebook(source.read_bytes()) != notebook(body):
                    raise WorkspaceError("restore generation differs from retained source")
                return
            notebook(source.read_bytes())
            return
        if body is None:
            with self.registry() as registry:
                latest = registry.latest(doc.id)
                if not latest:
                    raise WorkspaceError("collaboration needs an approved initial snapshot")
                body = registry.snapshot_body(doc.owner, doc.id, latest)
        body = notebook(body)
        for path in (home / "generations", generation, generation / "source", generation / "state"):
            path.mkdir(mode=0o700, exist_ok=True)
            if path.is_symlink() or not path.is_dir():
                raise WorkspaceError("unsafe collaboration storage")
            os.chown(path, doc.uid, doc.uid)
        import tempfile

        fd, temporary = tempfile.mkstemp(dir=source.parent, prefix=".source-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
                os.fchown(stream.fileno(), doc.uid, doc.uid)
            os.replace(temporary, source)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary)

    def live_body(self, session):
        container = self.client.containers.get(session["container_id"])
        container.reload()
        cfg = container.attrs
        variables = dict(x.split("=", 1) for x in cfg["Config"]["Env"] if "=" in x)
        networks = cfg["NetworkSettings"]["Networks"]
        if len(networks) != 1:
            raise WorkspaceError("ambiguous collaboration network")
        address = next(iter(networks.values()))["IPAddress"]
        prefix = variables["JUPYTERHUB_SERVICE_PREFIX"]
        try:
            response = httpx.get(
                "http://" + address + ":8888" + prefix + "api/jarvis/snapshot",
                headers={"Authorization": "token " + variables["JUPYTERHUB_API_TOKEN"]},
                timeout=20,
                trust_env=False,
                follow_redirects=False,
            )
            if response.status_code != 200 or len(response.content) > 4_000_000:
                raise ValueError
            return notebook(response.content)
        except Exception:
            raise WorkspaceError("authoritative collaboration snapshot unavailable") from None

    def snapshot(self, actor, identifier, *, platform=False):
        with self.registry() as registry:
            doc, _ = registry.document(identifier)
            if not registry.allowed(actor, doc.id, doc.epoch, editing=True):
                raise WorkspaceError("collaboration snapshot denied")
            sessions = [s for s in registry.sessions() if s["document_id"] == identifier]
        if len(sessions) != 1 or sessions[0]["status"] != "running":
            raise WorkspaceError("collaboration room is not running")
        body = self.live_body(sessions[0])
        with self.registry() as registry:
            return registry.snapshot(actor, doc, sessions[0]["id"], body, platform=platform)

    session_table = "collaboration_session"

    def _finish_owned(self, session, reason="stopped", *, checkpoint=True):
        from docker.errors import NotFound

        if checkpoint and self.allowed(session["username"]):
            try:
                with self.registry() as registry:
                    doc, _ = registry.document(session["document_id"])
                self.snapshot(doc.owner, doc.id, platform=True)
            except Exception:
                with self.registry() as registry:
                    registry.event(
                        "platform",
                        session["document_id"],
                        "collaboration_checkpoint_failed",
                        session["id"],
                    )
                    registry.db.commit()
        with self.registry() as registry:
            registry.update(session["id"], status="stopping")
        if session.get("container_id"):
            with suppress(NotFound):
                self.client.containers.get(session["container_id"]).remove(force=True)
        if session.get("attempt_id"):
            ledger = Admission(self.config.admission, self.env)
            try:
                ledger.finish(
                    session["attempt_id"],
                    reason if reason in {"idle", "ttl", "failed"} else "cancelled",
                )
            finally:
                ledger.close()
        self.clear_bundle(session["id"])
        with self.registry() as registry:
            registry.event(
                "platform", session["document_id"], "collaboration_" + reason, session["id"]
            )
            registry.db.commit()

    def reconcile(self):
        try:
            with self.registry() as registry:
                sessions = registry.sessions()
                now = registry.db.execute("SELECT clock_timestamp()").fetchone()[0]
                registry.db.commit()
            from docker.errors import NotFound

            for session in sessions:
                if not self.allowed(session["username"]):
                    self.finish(session, "revoked", checkpoint=False)
                elif now >= session["deadline"]:
                    self.finish(session, "ttl")
                elif not session["container_id"]:
                    if (now - session["created_at"]).total_seconds() > 120:
                        self.finish(session, "failed", checkpoint=False)
                else:
                    try:
                        container = self.client.containers.get(session["container_id"])
                        container.reload()
                    except NotFound:
                        self.finish(session, "failed", checkpoint=False)
                        continue
                    if not container.attrs["State"]["Running"]:
                        self.finish(
                            session,
                            {0: "stopped", 124: "ttl", 125: "idle"}.get(
                                container.attrs["State"]["ExitCode"], "failed"
                            ),
                            checkpoint=False,
                        )
                        continue
                    doc, policy = self.identity(session["username"])
                    try:
                        self.homes.inspect(doc, policy.home_bytes)
                    except WorkspaceError:
                        self.finish(session, "failed", checkpoint=False)
                        continue
                    with self.registry() as registry:
                        last = registry.db.execute(
                            "SELECT created_at FROM collaboration_snapshot WHERE session_id=%s "
                            "ORDER BY created_at DESC LIMIT 1",
                            (session["id"],),
                        ).fetchone()
                        registry.db.commit()
                    if last is None or (now - last[0]).total_seconds() >= policy.checkpoint_seconds:
                        with suppress(WorkspaceError):
                            self.snapshot(doc.owner, doc.id, platform=True)
        except Exception:
            for container in self.client.containers.list(
                filters={"label": "jarvis.workspace.hub=" + self.config.hub}
            ):
                if container.labels.get("jarvis.workspace.collaboration") == "true":
                    container.remove(force=True)
            raise WorkspaceError("collaboration reconciliation failed closed") from None
