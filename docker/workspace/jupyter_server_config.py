"""Root-owned Hub-only configuration; independent of the single-user SSH pilot."""

import os

from jobs.common.workspaces.ingress import install

install("workspace")

c = get_config()  # type: ignore[name-defined]  # noqa: F821
c.ServerApp.ip = "0.0.0.0"
c.ServerApp.port = 8888
c.ServerApp.open_browser = False
c.ServerApp.root_dir = "/home/workspace"
c.ServerApp.allow_remote_access = True
c.ServerApp.identity_provider_class = "jupyterhub.singleuser.extension.JupyterHubIdentityProvider"
c.ServerApp.authorizer_class = "jupyterhub.singleuser.extension.JupyterHubAuthorizer"
c.HubOAuth.cache_max_age = 0
c.ServerApp.disable_check_xsrf = False
c.ServerApp.max_body_size = 64 * 1024**2
c.ServerApp.websocket_max_message_size = 16 * 1024**2
c.MappingKernelManager.cull_idle_timeout = 0
c.YDocExtension.disable_rtc = True
c.ServerApp.jpserver_extensions = {"jupyter_server_ydoc": False}
c.ServerApp.tornado_settings = {"page_config_data": {"disableRTC": True}}


c.ServerProxy.host_allowlist = ["127.0.0.1", "localhost"]
c.ServerProxy.servers = {
    "marimo": {
        "command": [
            "marimo",
            "edit",
            "/home/workspace",
            "--host",
            "127.0.0.1",
            "--port",
            "{port}",
            "--headless",
            "--no-token",
            "--no-sandbox",
            "--skip-update-check",
            "--base-url",
            os.environ["JUPYTERHUB_SERVICE_PREFIX"].rstrip("/") + "/marimo",
        ],
        "absolute_url": True,
        "timeout": 30,
        "launcher_entry": {"title": "Marimo"},
    }
}
