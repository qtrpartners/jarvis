"""Root-owned run-mode boundary for reviewed, individually isolated app viewers."""

from jobs.common.workspaces.ingress import install

install("dashboard")

c = get_config()  # type: ignore[name-defined]  # noqa: F821
c.ServerApp.ip = "0.0.0.0"
c.ServerApp.port = 8888
c.ServerApp.open_browser = False
c.ServerApp.root_dir = "/home/workspace"
c.ServerApp.allow_remote_access = True
c.ServerApp.identity_provider_class = "jobs.common.dashboard.server.DashboardIdentityProvider"
c.ServerApp.authorizer_class = "jobs.common.dashboard.server.DashboardAuthorizer"
c.ServerApp.terminals_enabled = False
c.ServerApp.disable_check_xsrf = False
c.ServerApp.max_body_size = 32768
c.ServerApp.websocket_max_message_size = 32768
c.ServerApp.default_url = "/dashboard/"
c.HubOAuth.cache_max_age = 0
c.ServerApp.jpserver_extensions = {
    "jupyter_server_ydoc": False,
    "jupyter_server_proxy": False,
    "jupyter_lsp": False,
    "jupyter_server_terminals": False,
    "jobs.common.dashboard.server": True,
}
