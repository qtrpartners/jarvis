"""Reuse native workspace isolation with immutable app source and ephemeral viewer homes."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from contextlib import nullcontext, suppress

from jobs.common.dashboard.store import Registry
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.project import verify_source
from jobs.common.research.source_archive import restore
from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry as IndividualRegistry


class DashboardBroker(Broker):
    def cost_owner(self, user):
        with self.registry() as registry:
            viewer = registry.account(user.username)["viewer"]
            human, _ = IndividualRegistry.user(registry, viewer)
            return human.analysis.principal

    def reconcile(self):
        checked = False
        try:

            def viewers():
                nonlocal checked
                checked = True
                return super(DashboardBroker, self).reconcile()

            return self._reconcile_coordinated(viewers)
        except Exception:
            if not checked:
                # Loss of the coordinating authority must still stop viewers.
                super().reconcile()
            raise

    def _reconcile_coordinated(self, viewers):
        from jobs.common.dashboard.lifecycle import Lifecycle

        # Keep this connection separate: nested registry methods commit.
        # A native lock coordinates periodic and owner-triggered snapshots
        # across threads and controller processes without blocking Hub I/O.
        with self.registry() as coordinator:
            key = "dashboard_reconcile/" + self.config.hub
            locked = coordinator.db.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone()[0]
            coordinator.db.commit()
            if not locked:
                return False
            try:
                try:
                    Lifecycle(self).reconcile()
                finally:
                    # Candidate faults cannot skip viewer fail-closed checks.
                    viewers()
                return True
            finally:
                coordinator.db.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))
                coordinator.db.commit()

    def registry(self):
        return Registry(self.config, self.env)

    def individual_allowed(self, username, *, registry=None):
        try:
            context = (
                IndividualRegistry(self.config, self.env)
                if registry is None
                else nullcontext(registry)
            )
            with context as current:
                user, _ = IndividualRegistry.user(current, username)
                return user.issuer == self.config.auth_issuer
        except Exception:
            return False

    def allowed(self, account):
        try:
            with self.registry() as registry:
                record = registry.account(account)
                sessions = registry.sessions()
                for session in sessions:
                    if session["username"] == account:
                        try:
                            binding = registry.session_binding(session["id"])
                        except WorkspaceError:
                            if session["status"] == "starting":
                                continue
                            raise
                        if (binding["release"], binding["version"]) != (
                            record["release"],
                            record["version"],
                        ):
                            return False
                return self.individual_allowed(record["viewer"], registry=registry)
        except Exception:
            return False

    def source_path(self, release_id):
        import re

        if not re.fullmatch(r"[0-9a-f]{32}", release_id):
            raise WorkspaceError("invalid dashboard source identity")
        return self.config.root / "dashboard-source" / release_id

    def source(self, release_id, release):
        if os.geteuid() != 0:
            raise WorkspaceError("managed dashboard source needs the trusted root controller")
        path = self.source_path(release_id)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        if path.is_symlink() or path.parent.is_symlink():
            raise WorkspaceError("unsafe dashboard source storage")
        if not path.exists():
            restore(release.source, release.manifest.code, path)
            for item in path.rglob("*"):
                os.chown(item, 0, 0)
                item.chmod(0o555 if item.is_dir() else 0o444)
            path.chmod(0o555)
        verify_source(path, release.manifest.code)
        if any(
            p.is_symlink() or p.stat().st_uid != 0 or p.stat().st_mode & 0o022
            for p in [path, *path.rglob("*")]
        ):
            raise WorkspaceError("dashboard source ownership or permissions drift")
        return path

    def prepare(self, username):
        prepared = super().prepare(username)
        try:
            with self.registry() as registry:
                record = registry.account(username)
                release = registry.release(record["release"])
                exact = prepared["user"].model_dump_json().encode()
                if hashlib.sha256(exact).hexdigest() != release.data_bindings.get(username):
                    raise WorkspaceError("dashboard viewer data binding changed")
                registry.bind_session(prepared["session"]["id"], username, record)
            source = self.source(record["release"], release)
            directory = prepared["bundle"]
            claims = json.loads((directory / "claims.json").read_bytes())
            claims.update(kind="dashboard")
            (directory / "claims.json").write_bytes(canonical_json(claims))
            environment = json.loads((directory / "environment.json").read_bytes())
            environment["RP_DASHBOARD_MANAGED"] = "1"
            (directory / "environment.json").write_bytes(canonical_json(environment))
            descriptor = {
                "binding": record,
                "claims": claims,
                "account": username,
                "release": release.model_dump(mode="json"),
            }
            (directory / "dashboard.json").write_bytes(canonical_json(descriptor))
            (directory / "dashboard.json").chmod(0o444)
            (directory / "activity").touch(mode=0o444)
            prepared["dashboard_source"] = source
            return prepared
        except Exception:
            self.finish(
                prepared["session"] | {"attempt_id": prepared["attempt"]},
                "failed",
                checkpoint=False,
            )
            raise

    def additional_mounts(self, prepared):
        return {"/run/dashboard-source": (str(prepared["dashboard_source"]), False)}

    def _checkpoint_owned(self, username, session_id):
        # Viewer widget state is ephemeral. Native reviewed release source, rather
        # than a mutable viewer home, remains the independent recovery authority.
        return None

    def clear_bundle(self, session_id):
        directory = self.config.root / "sessions" / session_id
        for name in ("dashboard.json", "activity"):
            with suppress(FileNotFoundError):
                (directory / name).unlink()
        super().clear_bundle(session_id)

    def _finish_owned(self, session, reason="stopped", *, checkpoint=True):
        with self.registry() as registry:
            user, _ = registry.user(session["username"], require_live=False)
        if not user.issuer.startswith("jarvis-dashboard/"):
            raise WorkspaceError("dashboard cleanup refused a personal workspace")
        super()._finish_owned(session, reason, checkpoint=False)

    def cleanup_resources(self, session):
        with self.registry() as registry:
            user, policy = registry.user(session["username"], require_live=False)
            binding = None
            with suppress(WorkspaceError):
                binding = registry.session_binding(session["id"])
        if not user.issuer.startswith("jarvis-dashboard/"):
            raise WorkspaceError("dashboard cleanup refused a personal workspace")
        self.networks.remove(user)
        if self.homes.path(user).parent.exists():
            self.homes.destroy_fixture(user, policy.home_bytes)
        if binding:
            with self.registry() as registry:
                retained = []
                for active in registry.sessions():
                    if active["id"] == session["id"]:
                        continue
                    try:
                        live_binding = registry.session_binding(active["id"])
                    except WorkspaceError:
                        retained.append(active)  # Conservatively protect pending preparation.
                        continue
                    if live_binding["release"] == binding["release"]:
                        retained.append(active)
            if not retained:
                path = self.source_path(binding["release"])
                if path.exists() and not path.is_symlink():
                    shutil.rmtree(path)

    def owns_running_container(self, container):
        return container.labels.get("jarvis.workspace.dashboard") == "true"
