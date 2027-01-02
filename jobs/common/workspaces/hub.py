"""Maintained Hub authentication/OAuth with owner-scoped native workspace lifecycle."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from contextlib import contextmanager
from pathlib import Path

import psycopg
from aiohttp.payload import JsonPayload, StringPayload
from dockerspawner import DockerSpawner
from jupyterhub.apihandlers.base import APIHandler
from jupyterhub.app import JupyterHub
from jupyterhub.auth import PAMAuthenticator
from jupyterhub.handlers.base import PrefixRedirectHandler
from jupyterhub.proxy import ConfigurableHTTPProxy
from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from oauthenticator.generic import GenericOAuthenticator
from tornado import web
from tornado.ioloop import PeriodicCallback
from traitlets import default

from jobs.common.workspaces import execution, operations
from jobs.common.workspaces.broker import Broker
from jobs.common.workspaces.execution import run
from jobs.common.workspaces.ingress import account_scope, json_body, request_scope
from jobs.common.workspaces.models import HubConfig, WorkspaceError
from jobs.common.workspaces.store import policy_hash

BROKER: Broker | None = None


class JSONHTTPProxy(ConfigurableHTTPProxy):
    """Declare the maintained client's JSON before strict proxy receipt checks."""

    async def api_request(self, path, method="GET", body=None):
        if isinstance(body, dict):
            body = JsonPayload(body)
        elif isinstance(body, str):
            body = StringPayload(body, content_type="application/json")
        return await super().api_request(path, method=method, body=body)


def broker() -> Broker:
    if BROKER is None:
        raise WorkspaceError("workspace broker is not configured")
    return BROKER


class IndividualPAM(PAMAuthenticator):
    @default("executor")
    def _default_executor(self):
        from jobs.common.workspaces.authentication import PAMExecutor

        return PAMExecutor()

    async def authenticate(self, handler, data):
        principal = data.get("username", "")
        if not isinstance(principal, str) or len(principal) > 128:
            raise web.HTTPError(403)
        with execution.scope(principal, "authentication"):
            parent_authenticate = super().authenticate
            return await execution.authenticate(lambda: parent_authenticate(handler, data))

    async def check_allowed(self, username, authentication=None):
        return await allowed(username)

    async def refresh_user(self, user, handler=None):
        return await allowed(user.name)


async def allowed(username):
    if len(username) > 128:
        return False
    with execution.scope(username, "authentication", lane="revalidate"):
        return await run(broker().allowed, username)


class IndividualOAuth(GenericOAuthenticator):
    async def authenticate(self, handler, data=None, **kwargs):
        with execution.scope("@oauth", "authentication"):
            parent_authenticate = super().authenticate
            return await execution.authenticate(
                lambda: parent_authenticate(handler, data, **kwargs)
            )

    def user_info_to_username(self, user_info):
        subject = user_info.get("sub")
        if not isinstance(subject, str) or not subject:
            raise web.HTTPError(403)
        return subject

    async def update_auth_model(self, auth_model):
        info = auth_model["auth_state"][self.user_auth_state_key]
        with execution.scope("@oauth", "authentication", lane="revalidate"):
            username = await run(broker().subject, info["sub"])
        auth_model["name"] = self.normalize_username(username)
        auth_model["admin"] = None
        return auth_model

    async def check_allowed(self, username, authentication=None):
        return await allowed(username)

    async def refresh_user(self, user, handler=None):
        return await allowed(user.name)


class WorkspaceSpawner(DockerSpawner):
    prepared = None
    workspace_session = None
    collaboration_account = False
    dashboard_account = False

    def backend(self):
        if self.dashboard_account:
            from jobs.common.dashboard.hub import dashboards

            return dashboards()
        if self.collaboration_account:
            from jobs.common.collaboration.hub import collaboration

            return collaboration()
        return broker()

    @property
    def will_resume(self):
        # A running server survives Hub restart, but a stopped session never
        # reuses its API/OAuth credentials or container on the next spawn.
        return False

    def clear_state(self):
        super().clear_state()
        self.prepared = None
        self.workspace_session = None
        self.collaboration_account = False
        self.dashboard_account = False

    def get_env(self):
        # Never inherit controller, admission, OAuth-provider or another user's secrets.
        return {k: v for k, v in super().get_env().items() if k.startswith("JUPYTERHUB_")}

    def get_state(self):
        state = super().get_state()
        if self.workspace_session:
            state["workspace_session"] = self.workspace_session
        if self.collaboration_account:
            state["collaboration_account"] = True
        if self.dashboard_account:
            state["dashboard_account"] = True
        return state

    def load_state(self, state):
        super().load_state(state)
        self.workspace_session = state.get("workspace_session")
        self.dashboard_account = state.get("dashboard_account", False)
        self.collaboration_account = state.get("collaboration_account", False)

    @account_scope
    async def start(self):
        if self.user_options or self.name:
            raise web.HTTPError(400, "Workspace options and named servers are not permitted")
        self.collaboration_account, self.dashboard_account = await run(
            operations.account_kinds, broker(), self.user.name
        )
        service = self.backend()
        value = await run(service.prepare, self.user.name, lane="lifecycle")
        self.prepared = value
        self.workspace_session = value["session"]["id"]
        self.name_template = "jarvis-ws-" + value["session"]["id"]
        p = value["policy"]
        shape = __import__("jobs.common.resources", fromlist=["resource_class"]).resource_class(
            p.resource
        )
        self.image = p.image
        self.pull_policy = "never"
        self.network_name = value["network"]
        self.use_internal_ip = True
        self.cpu_limit = shape["cpu"]
        self.mem_limit = shape["memory_gib"] * 1024**3
        self.cmd = ["python", "-m", "jobs.common.workspaces.worker"]
        self.port = 8888
        self.volumes = {
            str(value["home"]): {"bind": "/home/workspace", "mode": "rw"},
            str(value["bundle"]): {"bind": "/run/workspace", "mode": "ro"},
        }
        self.volumes.update(
            {
                source: {"bind": target, "mode": "rw" if writable else "ro"}
                for target, (source, writable) in service.additional_mounts(value).items()
            }
        )
        self.extra_create_kwargs = {
            "user": "0:0",
            "working_dir": "/app",
            "labels": {
                "jarvis.workspace.kind": "server",
                "jarvis.workspace.hub": p.hub,
                "jarvis.workspace.user": self.user.name,
                "jarvis.workspace.session": self.workspace_session,
                "jarvis.workspace.policy": policy_hash(p),
            }
            | ({"jarvis.workspace.collaboration": "true"} if self.collaboration_account else {})
            | ({"jarvis.workspace.dashboard": "true"} if self.dashboard_account else {})
            | value["labels"],
        }
        self.extra_host_config = {
            "read_only": True,
            "cap_drop": ["ALL"],
            "cap_add": ["SETUID", "SETGID", "KILL"],
            "security_opt": ["no-new-privileges:true"],
            "pids_limit": p.pids,
            "memswap_limit": self.mem_limit,
            "dns": ["127.0.0.1"],
            "extra_hosts": value["hosts"],
            "restart_policy": {"Name": "no"},
            "sysctls": {"net.ipv6.conf.all.disable_ipv6": "1"},
            "tmpfs": {
                "/tmp": "rw,nosuid,nodev,size=134217728,mode=1777",
                "/scratch": (
                    f"rw,nosuid,nodev,size={p.scratch_bytes},mode=0700,"
                    f"uid={value['user'].uid},gid={value['user'].uid}"
                ),
            },
        }
        # Keep native exit status until the broker reconciles idle/TTL/failure.
        # The broker explicitly removes every stopped session container.
        self.remove = False
        try:
            result = await super().start()
            await run(service.running, value, self.object_id, lane="lifecycle")
            await run(operations.require_allowed, service, self.user.name)
            return result
        except BaseException:
            session = value["session"] | {
                "attempt_id": value["attempt"],
                "container_id": self.object_id or None,
            }
            await run(service.finish, session, "failed", checkpoint=False, lane="control")
            raise

    @account_scope
    async def stop(self, now=False):
        service = self.backend()
        sid = self.workspace_session
        sessions, clock = await run(operations.session_facts, service, lane="control")
        if self.workspace_session != sid:
            raise WorkspaceError("workspace generation changed during stop")
        session = next((x for x in sessions if x["id"] == sid), None)
        if session:
            reason = (
                "stopped"
                if await run(service.allowed, self.user.name, lane="control")
                else "revoked"
            )
            if reason == "stopped":
                container = await self.get_object()
                if clock >= session["deadline"]:
                    reason = "ttl"
                elif container is None:
                    reason = "failed"
                elif not container["State"]["Running"]:
                    status = container["State"]["ExitCode"]
                    reason = {0: "stopped", 124: "ttl", 125: "idle"}.get(status, "failed")
            end = asyncio.get_running_loop().time() + 40
            while (
                await run(
                    service.finish,
                    session,
                    reason,
                    lane="control",
                    timeout=max(0.001, end - asyncio.get_running_loop().time()),
                )
                is False
            ):
                if asyncio.get_running_loop().time() >= end:
                    raise WorkspaceError("workspace cleanup remains in progress")
                await asyncio.sleep(0.1)
        if self.workspace_session != sid:
            raise WorkspaceError("workspace generation changed during stop")
        try:
            await super().stop(now=now)
        except Exception:
            if self.object_id:
                from docker.errors import NotFound

                try:
                    await run(service.client.containers.get, self.object_id, lane="control")
                except NotFound:
                    self.clear_state()
                    return
            raise


class WorkspaceHandler(APIHandler):
    def actor(self):
        """Hub identity/scope only; each native operation rechecks live authority."""
        user = self.current_user
        if not isinstance(user, User):
            raise web.HTTPError(403)
        scope = "read:users" if self.request.method == "GET" else "servers"
        if not has_scope(f"{scope}!user={user.name}", self.parsed_scopes, db=self.db):
            raise web.HTTPError(403)
        return user.name

    @needs_scope("read:users", post_filter=True)
    @request_scope("workspaces")
    async def get(self):
        actor = self.actor()
        try:
            user, p, sessions, latest = await run(operations.workspace_details, broker(), actor)
        except (WorkspaceError, psycopg.Error):
            raise web.HTTPError(403) from None
        if self.actor() != actor:
            raise web.HTTPError(403)
        result = {
            "username": actor,
            "uid": user.uid,
            "profile": p.profile.profile,
            "sessions": sessions,
            "checkpoint": latest,
        }
        if self.get_argument("startup", "0") == "1":
            # Keep the legacy workspace status JSON contract unchanged.
            result.update(
                {
                    "context": {
                        "schema_version": 1,
                        "hub": p.hub,
                        "project": p.project,
                        "environment": p.environment,
                        "provider": p.profile.cloud,
                        "profile": p.profile.profile,
                        "image": p.image,
                        "policy_fingerprint": policy_hash(p),
                    },
                    "server": {
                        "ready": self.users[actor].spawner.ready,
                        "pending": bool(self.users[actor].spawner.pending),
                        "url": self.users[actor].url,
                    },
                }
            )
        self.finish(result)

    @needs_scope("servers", post_filter=True)
    @request_scope("workspaces")
    async def post(self):
        actor = self.actor()
        body = json_body(self, 8192)
        if not isinstance(body, dict) or len(self.request.body) > 8192:
            raise web.HTTPError(400)
        action = body.get("action")
        service = broker()
        try:
            if action == "revoke":
                if set(body) != {"action", "target"} or not isinstance(body["target"], str):
                    raise web.HTTPError(403)
                await run(operations.revoke, service, actor, body["target"], lane="control")
                # Hub objects and token mutations stay on the Hub ORM thread.
                if self.actor() != actor:
                    raise web.HTTPError(403)
                target = self.users.get(body["target"])
                if target is not None:
                    import uuid

                    target.orm_user.cookie_id = uuid.uuid4().hex
                    for token in list(target.orm_user.api_tokens):
                        self.db.delete(token)
                    for code in list(target.orm_user.oauth_codes):
                        self.db.delete(code)
                    self.db.commit()
                await run(service.reconcile, lane="control")
                if target is not None and "" in target.spawners and not target.spawner.pending:
                    await self.stop_single_user(target)
                self.finish({"state": "revoked"})
                return
            if set(body) != {"action"}:
                raise web.HTTPError(400)
            if action == "stop":
                initial, _ = await run(operations.session_facts, service, actor, lane="control")
                identifiers = {row["id"] for row in initial if row["username"] == actor}
                own = self.users[actor]
                if "" in own.spawners and own.spawner.pending:
                    raise web.HTTPError(409)
                if "" in own.spawners:
                    sid = getattr(own.spawner, "workspace_session", None)
                    if sid is not None and sid not in identifiers:
                        raise web.HTTPError(409, "Workspace changed during stop")
                    future = await self.stop_single_user(own)
                    if future is not None:
                        await asyncio.shield(future)
                sessions, _ = await run(operations.session_facts, service, actor, lane="control")
                for session in sessions:
                    if session["username"] == actor:
                        if session["id"] not in identifiers:
                            raise web.HTTPError(409, "Workspace changed during stop")
                        if await run(service.finish, session, "stopped", lane="control") is False:
                            raise web.HTTPError(409, "Workspace cleanup remains in progress")
                if self.actor() != actor:
                    raise web.HTTPError(403)
                self.finish({"state": "stopped"})
                return
            if action == "checkpoint":
                identifier = await run(operations.checkpoint, service, actor, lane="lifecycle")
                await run(operations.require_allowed, service, actor)
                self.finish({"checkpoint_id": identifier})
                return
            if action == "recover":
                result = await run(operations.recover, service, actor, lane="lifecycle")
                await run(operations.require_allowed, service, actor)
                self.finish(result)
                return
            raise web.HTTPError(400)
        except (WorkspaceError, psycopg.Error):
            raise web.HTTPError(409, "Workspace operation denied or unresolved") from None


class ShareHandler(APIHandler):
    @needs_scope("read:users", post_filter=True)
    @request_scope("workspaces")
    async def get(self, identifier):
        actor = WorkspaceHandler.actor(self)
        with share_errors(403):
            body = await run(operations.share_get, broker(), actor, identifier)
        # Explicitly granted immutable source bytes; no foreign home or credentials.
        self.set_header("Content-Type", "application/json")
        self.finish(body)

    @needs_scope("servers", post_filter=True)
    @request_scope("workspaces")
    async def post(self, identifier):
        actor = WorkspaceHandler.actor(self)
        body = json_body(self, 8192)
        if (
            not isinstance(body, dict)
            or set(body) != {"checkpoint", "expected_version", "files"}
            or len(self.request.body) > 8192
            or type(body.get("expected_version")) is not int
            or body["expected_version"] < 0
            or not isinstance(body.get("checkpoint"), str)
        ):
            raise web.HTTPError(400)
        with share_errors(409):
            version = await run(
                operations.share_put, broker(), actor, identifier, body, lane="lifecycle"
            )
        self.finish({"version": version})


@contextmanager
def share_errors(status):
    try:
        yield
    except (psycopg.Error, WorkspaceError, KeyError, ValueError, TypeError):
        raise web.HTTPError(status, "Shared source operation denied or unresolved") from None


def configure(c, config: HubConfig, env=None):
    global BROKER
    values = dict(os.environ if env is None else env)
    execution.configure(config)
    BROKER = Broker(config, values)
    c.JupyterHub.bind_url = f"http://127.0.0.1:{config.port}"
    address = BROKER.networks.hub_address()
    c.JupyterHub.hub_bind_url = f"http://{address}:{config.api_port}"
    c.JupyterHub.hub_connect_url = c.JupyterHub.hub_bind_url
    c.JupyterHub.subdomain_host = config.subdomain_host
    c.JupyterHub.public_url = config.public_url
    from jupyterhub.utils import subdomain_hook_idna

    c.JupyterHub.subdomain_hook = subdomain_hook_idna
    c.JupyterHub.admin_access = False
    c.JupyterHub.cookie_host_prefix_enabled = config.environment != "dev"
    c.JupyterHub.allow_named_servers = False
    c.JupyterHub.cleanup_servers = False
    c.JupyterHub.cookie_secret_file = str(config.root / "hub-cookie-secret")
    c.JupyterHub.proxy_class = JSONHTTPProxy
    c.ConfigurableHTTPProxy.pid_file = str(config.root / "proxy.pid")
    c.ConfigurableHTTPProxy.command = [
        "node",
        str(Path(__file__).with_name("proxy.cjs")),
        shutil.which("configurable-http-proxy") or "configurable-http-proxy",
        "--timeout",
        "150000",
        "--proxy-timeout",
        "150000",
    ]
    database = values.get("RP_WORKSPACE_HUB_DATABASE_URL")
    if not database:
        reference = values.get("RP_WORKSPACE_HUB_DATABASE_SECRET_ID")
        if reference:
            from jobs.common.cloud import fetch_secret

            database = fetch_secret(config.secret_provider, reference, values)
        elif config.environment == "dev":
            database = "sqlite:///" + str(config.root / "hub.sqlite")
        else:
            raise WorkspaceError("deployed Hub needs its separately provisioned metadata database")
    if config.environment != "dev" and not database.startswith(
        ("postgresql://", "postgresql+psycopg://")
    ):
        raise WorkspaceError("deployed Hub metadata requires PostgreSQL")
    c.JupyterHub.db_url = database
    c.Authenticator.admin_users = set()
    c.Authenticator.allow_all = False
    c.Authenticator.allow_existing_users = False
    c.Authenticator.auth_refresh_age = 1
    c.Authenticator.refresh_pre_spawn = True
    if config.auth == "pam":
        c.JupyterHub.authenticator_class = IndividualPAM
    else:
        c.JupyterHub.authenticator_class = IndividualOAuth
        c.GenericOAuthenticator.authorize_url = config.oauth_authorize_url
        c.GenericOAuthenticator.token_url = config.oauth_token_url
        c.GenericOAuthenticator.userdata_url = config.oauth_userdata_url
        c.GenericOAuthenticator.client_id = config.oauth_client_id
        c.GenericOAuthenticator.client_secret = values.get("RP_WORKSPACE_OAUTH_CLIENT_SECRET", "")
        c.GenericOAuthenticator.oauth_callback_url = (
            config.public_url.rstrip("/") + "/hub/oauth_callback"
        )
        c.GenericOAuthenticator.validate_server_cert = True
        c.GenericOAuthenticator.http_request_kwargs = {"request_timeout": 15, "connect_timeout": 5}
        c.GenericOAuthenticator.scope = ["openid"]
    c.JupyterHub.spawner_class = WorkspaceSpawner
    c.Spawner.default_url = "/lab"
    c.Spawner.start_timeout = 120
    c.Spawner.http_timeout = 60
    c.Spawner.server_token_scopes = ["users:activity!user", "access:servers!server"]
    c.Spawner.oauth_client_allowed_scopes = []
    c.JupyterHub.extra_handlers = [
        (r"/api/workspaces", WorkspaceHandler),
        (r"/api/workspaces/shares/([a-z][a-z0-9_]{0,62})", ShareHandler),
    ]
    if config.collaboration:
        from jobs.common.collaboration import hub as rtc
        from jobs.common.collaboration.broker import CollaborationBroker

        rtc.COLLABORATION = CollaborationBroker(config, values, BROKER.client)
        c.JupyterHub.extra_handlers += [
            (r"/api/collaboration/([a-z][a-z0-9_]{0,47})/authorize", rtc.AuthorizationHandler),
            (r"/api/collaboration/([a-z][a-z0-9_]{0,47})", rtc.CollaborationHandler),
        ]
    if config.dashboards:
        from jobs.common.dashboard import hub as apps
        from jobs.common.dashboard.broker import DashboardBroker

        apps.DASHBOARDS = DashboardBroker(config, values, BROKER.client)
        c.JupyterHub.extra_handlers += [
            (r"/api/dashboards/([a-z][a-z0-9_]{0,31})/releases", apps.ReleaseHandler),
            (r"/api/dashboards/([a-z][a-z0-9_]{0,31})/authorize", apps.AuthorizationHandler),
            (r"/api/dashboards/([a-z][a-z0-9_]{0,31})", apps.DashboardHandler),
            (r"/dashboards/([a-z][a-z0-9_]{0,31})", apps.DashboardPage),
        ]
    if config.project_hub:
        from jobs.common.projects import hub as project_hub
        from jobs.common.projects.service import Service

        project_hub.configure(Service(config, values))
        c.JupyterHub.extra_handlers += project_hub.routes()
        if config.research_records:
            from jobs.common.studies import hub as studies_hub
            from jobs.common.studies.service import Service as Studies

            studies_hub.configure(Studies(project_hub.PROJECTS))
            c.JupyterHub.extra_handlers += studies_hub.routes()
    c.JupyterHub.tornado_settings = {"cookie_options": {"secure": config.environment != "dev"}}


async def stop_reconciled_user(proxy, user, spawner):
    # Claim the stop before proxy deletion yields. Authorized dashboard opens
    # then wait for this cleanup instead of racing a second stop or spawn.
    spawner._stop_pending = True
    try:
        await proxy.delete_user(user)
        await user.stop()
    finally:
        spawner._stop_pending = False


class WorkspaceHub(JupyterHub):
    async def cleanup(self):
        try:
            callback = self._periodic_callbacks.get("workspace")
            if callback is not None:
                callback.stop()
            await execution.drain()
            await super().cleanup()
        finally:
            execution.close()
            if BROKER is not None and getattr(BROKER.config, "project_hub", None):
                from jobs.common.projects import hub as projects

                projects.close()
            if isinstance(getattr(self, "authenticator", None), IndividualPAM):
                self.authenticator.executor.shutdown(wait=False)

    def init_handlers(self):
        super().init_handlers()
        if broker().config.dashboards:
            from jobs.common.dashboard.hub import UnavailableViewerHandler

            # extra_handlers are mounted under /hub, after the first redirect.
            # Intercept only dashboard paths at the outside-prefix fallback;
            # requests served by a live user proxy never reach this handler.
            for index, (_, handler, *_) in enumerate(self.handlers):
                if handler is PrefixRedirectHandler:
                    self.handlers.insert(
                        index,
                        (
                            re.escape(self.base_url) + r"user/([^/]+)/dashboard(?:/.*)?",
                            UnavailableViewerHandler,
                        ),
                    )
                    break
            else:
                raise WorkspaceError("dashboard fallback handler unavailable")

    async def start(self):
        from jobs.common.workspaces.ingress import install

        install("hub")
        await super().start()

        async def reconcile_work():
            try:
                services = [broker()]
                await run(broker().reconcile, lane="maintenance")
                if broker().config.collaboration:
                    from jobs.common.collaboration.hub import collaboration, synchronize

                    services.append(collaboration())
                    await run(collaboration().reconcile, lane="maintenance")
                    await synchronize(self.db, self.users)
                if broker().config.dashboards:
                    from jobs.common.dashboard.hub import dashboards
                    from jobs.common.dashboard.hub import synchronize as sync_apps

                    services.append(dashboards())
                    await run(dashboards().reconcile, lane="maintenance")
                    await sync_apps(self.db, self.users)
                live = await run(operations.live_sessions, services)
                # Keep each spawner/session generation paired with this native
                # snapshot. Cleanup of another user yields; a newly admitted
                # viewer must be evaluated against the next fresh snapshot.
                candidates = [
                    (user, spawner, spawner.workspace_session)
                    for user in list(self.users.values())
                    if isinstance(spawner := user.spawners.get(""), WorkspaceSpawner)
                ]
                for user, spawner, sid in candidates:
                    if (
                        user.spawners.get("") is spawner
                        and spawner.workspace_session == sid
                        and spawner.ready
                        and not spawner.pending
                        and sid not in live
                    ):
                        await stop_reconciled_user(self.proxy, user, spawner)
            except (WorkspaceError, psycopg.Error, web.HTTPError):
                self.log.error("workspace reconciliation failed closed")

        async def reconcile():
            with execution.scope("@system", "maintenance", lane="maintenance"):
                await reconcile_work()

        callback = PeriodicCallback(reconcile, broker().config.reconcile_seconds * 1000)
        callback.start()
        self._periodic_callbacks["workspace"] = callback


def main():
    import argparse

    from traitlets.config import Config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    if args.config.is_symlink() or args.config.stat().st_mode & 0o077:
        raise WorkspaceError("Hub config must be private")
    raw = args.config.read_bytes()
    if len(raw) > 200000:
        raise WorkspaceError("Hub config byte ceiling")
    config = HubConfig.model_validate_json(raw)
    c = Config()
    configure(c, config)
    WorkspaceHub.instance(config=c)
    WorkspaceHub.launch_instance([])


if __name__ == "__main__":
    main()
